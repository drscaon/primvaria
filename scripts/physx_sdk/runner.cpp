// Runs one scene written by scene.py in the open-source PhysX SDK, on one CPU core, and prints what
// became of it as one line of JSON. It sets the SDK up as NVIDIA's own OpenUSD importer does (ovphysx,
// in the same repository, Apache-2.0): TGS solver, gyroscopic forces, a contact distance that the file
// does not give sized from the shape and the step.
//
//   runner scene.txt HZ SECONDS LIFT_M [poses.txt]
//
// LIFT_M raises everything that moves before the start. poses.txt gets one line per step: the time, then
// the centre of mass of every body. scene.txt is described in scene.py.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#include "PxPhysicsAPI.h"

using namespace physx;

static PxDefaultAllocator gAllocator;
static PxDefaultErrorCallback gErrors;
static PxPhysics* gPhysics = nullptr;
static float gStep = 0;
static bool gForGpu = false;  // cook hulls with the limits PhysX has on a GPU: 64 vertices, 64 faces
static float gHullOut = 0, gHullIn = 0;  // how far a hull lies outside and inside the points it is cooked from
static int gHullsNotGpu = 0;

struct Body {
    PxTransform pose;
    float mass;
    PxVec3 com, inertia;  // an inertia of 0: both come from the colliders
    PxQuat axes;
    float depenetration;
    int positionIterations, velocityIterations;
    int articulation;  // -1: a free rigid body
};
struct Axis { float stiffness, damping, armature, position, limited, lower, upper, target; };
struct Joint {
    int articulation;  // -1: between two free bodies
    int parent, child;
    std::string type;
    PxTransform parentFrame, childFrame;
    std::vector<Axis> axes;
};
// moves a body about an axis of the world (turn: the body free otherwise) or along it (push), at a speed,
// with at most `effort`; from the time `back` on, the other way, with at most `pull`.
// What pushes is a robot's hand, closed on the body and carried by an arm that yields: HAND_MASS and
// HAND_INERTIA are added to the body, springs hold it on its line and at its angle, and the force along
// the line goes from `effort` on a body that does not move to none at that speed. Without the hand, a
// speed imposed on a plug of 1 g leaves the solver a few tenths of a newton to push it with; without the
// springs, a plug held to the last micrometre goes in or not according to the rounding of the machine.
static const float HAND_MASS = 0.5f, HAND_INERTIA = 1e-3f;  // kg, kg m^2
static const float HAND_SPRING = 2000.0f, HAND_TURN = 10.0f;  // N/m, N m/rad: an arm under impedance control
struct Motor { std::string kind; PxVec3 axis; float speed, effort, back = PX_MAX_F32, pull = 0; };
struct Articulation { int root, positionIterations, velocityIterations, held; };

static PxD6JointDrive drive(const Motor& m, float effort) {
    return PxD6JointDrive(0, m.kind == "turn" ? 1e6f : effort / std::fabs(m.speed), effort);
}

static PxTransform readPose(std::istream& in) {
    float v[7];
    for (float& x : v) in >> x;
    return PxTransform(PxVec3(v[0], v[1], v[2]), PxQuat(v[3], v[4], v[5], v[6]).getNormalized());
}

// one collider on an actor
static void addShape(PxRigidActor& actor, std::istream& in) {
    PxTransform local = readPose(in);
    float contact, rest, statics, dynamics, restitution;
    std::string kind;
    in >> contact >> rest >> statics >> dynamics >> restitution >> kind;
    PxMaterial* material = gPhysics->createMaterial(statics, dynamics, restitution);
    PxShape* shape = nullptr;
    PxVec3 size(1.0f);
    if (kind == "plane") {
        shape = PxRigidActorExt::createExclusiveShape(actor, PxPlaneGeometry(), *material);
        if (contact < 0) contact = 0.02f;
    } else if (kind == "capsule") {
        float radius, half;
        in >> radius >> half;
        shape = PxRigidActorExt::createExclusiveShape(actor, PxCapsuleGeometry(radius, half), *material);
        size = PxVec3(2 * (half + radius), 2 * radius, 2 * radius);
    } else if (kind == "cylinder") {
        float radius, half;
        in >> radius >> half;
        shape = PxRigidActorExt::createExclusiveShape(
            actor, PxConvexCoreGeometry(PxConvexCore::Cylinder(2 * half, radius), 0.0f), *material);
        size = PxVec3(2 * half, 2 * radius, 2 * radius);
    } else if (kind == "sphere") {
        float radius;
        in >> radius;
        shape = PxRigidActorExt::createExclusiveShape(actor, PxSphereGeometry(radius), *material);
        size = PxVec3(2 * radius);
    } else if (kind == "box") {
        PxVec3 half;
        in >> half.x >> half.y >> half.z;
        shape = PxRigidActorExt::createExclusiveShape(actor, PxBoxGeometry(half), *material);
        size = half * 2.0f;
    } else if (kind == "hull") {
        PxVec3 scale;
        int limit, n;
        in >> scale.x >> scale.y >> scale.z >> limit >> n;
        std::vector<PxVec3> points(n);
        for (PxVec3& p : points) in >> p.x >> p.y >> p.z;
        PxConvexMeshDesc desc;
        desc.points.count = n;
        desc.points.stride = sizeof(PxVec3);
        desc.points.data = points.data();
        desc.vertexLimit = PxU16(limit);
        desc.flags = PxConvexFlag::eCOMPUTE_CONVEX;
        PxCookingParams params(gPhysics->getTolerancesScale());
        params.buildGPUData = gForGpu;
        PxConvexMesh* mesh = PxCreateConvexMesh(params, desc);
        if (!mesh) {
            fprintf(stderr, "a hull of %d points was not cooked\n", n);
            exit(3);
        }
        gHullsNotGpu += !mesh->isGpuCompatible();
        for (PxU32 k = 0; k < mesh->getNbPolygons(); k++) {
            PxHullPolygon face;
            mesh->getPolygonData(k, face);
            const float* f = face.mPlane;
            float farthest = -PX_MAX_F32;
            for (const PxVec3& p : points) farthest = std::max(farthest, f[0] * p.x + f[1] * p.y + f[2] * p.z + f[3]);
            gHullIn = std::max(gHullIn, scale.x * farthest);
            gHullOut = std::max(gHullOut, -scale.x * farthest);
        }
        const PxConvexMeshGeometry hull(mesh, PxMeshScale(scale));
        shape = PxRigidActorExt::createExclusiveShape(actor, hull, *material);
        size = mesh->getLocalBounds().getDimensions().multiply(scale);
    } else {
        fprintf(stderr, "unknown collider: %s\n", kind.c_str());
        exit(3);
    }
    shape->setLocalPose(local);
    if (contact < 0)  // not given: the importer's rule
        contact = std::max(2 * gStep * gStep * 9.81f, 0.02f * size.minElement()) + std::max(rest, 0.0f);
    shape->setContactOffset(contact);
    shape->setRestOffset(rest);
}

static void setUp(PxRigidBody& rigid, const Body& b) {
    rigid.setMass(b.mass);
    rigid.setCMassLocalPose(PxTransform(b.com, b.axes));
    rigid.setMassSpaceInertiaTensor(b.inertia);
    rigid.setLinearDamping(0.0f);
    rigid.setAngularDamping(0.05f);
    rigid.setMaxAngularVelocity(100.0f);
    rigid.setRigidBodyFlag(PxRigidBodyFlag::eENABLE_GYROSCOPIC_FORCES, true);
    if (b.depenetration > 0) rigid.setMaxDepenetrationVelocity(b.depenetration);
}

int main(int argc, char** argv) {
    if (argc < 5) {
        fprintf(stderr, "usage: runner scene.txt HZ SECONDS LIFT_M [poses.txt]\n");
        return 2;
    }
    std::ifstream file(argv[1]);
    const float hz = atof(argv[2]), seconds = atof(argv[3]);
    const PxVec3 lift(0, 0, atof(argv[4]));
    gStep = 1.0f / hz;

    std::map<int, Body> bodies;
    std::map<int, Articulation> articulations;
    std::vector<Joint> joints;
    std::vector<std::pair<int, std::string>> shapes;
    std::map<int, Motor> motors;
    for (std::string line, word; std::getline(file, line);) {
        std::istringstream in(line);
        in >> word;
        if (word == "body") {
            int i;
            float q[4];
            Body b;
            in >> i >> b.articulation;
            b.pose = readPose(in);
            in >> b.mass >> b.com.x >> b.com.y >> b.com.z >> b.inertia.x >> b.inertia.y >> b.inertia.z;
            in >> q[0] >> q[1] >> q[2] >> q[3] >> b.depenetration >> b.positionIterations >> b.velocityIterations;
            b.axes = PxQuat(q[0], q[1], q[2], q[3]).getNormalized();
            bodies[i] = b;
        } else if (word == "articulation") {
            int i;
            Articulation a;
            in >> i >> a.root >> a.positionIterations >> a.velocityIterations >> a.held;
            articulations[i] = a;
        } else if (word == "joint") {
            Joint j;
            in >> j.articulation >> j.parent >> j.child >> j.type;
            j.parentFrame = readPose(in);
            j.childFrame = readPose(in);
            Axis a;
            while (in >> a.stiffness >> a.damping >> a.armature >> a.position >> a.limited >> a.lower >> a.upper >> a.target)
                j.axes.push_back(a);
            joints.push_back(j);
        } else if (word == "gpu") {
            gForGpu = true;
        } else if (word == "turn" || word == "push") {
            int i;
            Motor m;
            m.kind = word;
            in >> i >> m.axis.x >> m.axis.y >> m.axis.z >> m.speed >> m.effort;
            if (!(in >> m.back >> m.pull)) m.back = PX_MAX_F32;
            motors[i] = m;
        } else if (word == "shape") {
            int body;
            std::string rest;
            in >> body;
            std::getline(in, rest);
            shapes.push_back({body, rest});
        }
    }

    PxFoundation* foundation = PxCreateFoundation(PX_PHYSICS_VERSION, gAllocator, gErrors);
    PxTolerancesScale scale;  // metres: the importer's length 1 and speed 10
    scale.length = 1.0f;
    scale.speed = 10.0f;
    gPhysics = PxCreatePhysics(PX_PHYSICS_VERSION, *foundation, scale);
    PxSceneDesc desc(scale);
    desc.gravity = PxVec3(0, 0, -9.81f);
    desc.cpuDispatcher = PxDefaultCpuDispatcherCreate(1);
    desc.filterShader = PxDefaultSimulationFilterShader;
    desc.solverType = PxSolverType::eTGS;
    desc.bounceThresholdVelocity = 1e-6f;
    PxScene* scene = gPhysics->createScene(desc);

    std::map<int, PxRigidBody*> actors;
    std::map<int, PxArticulationReducedCoordinate*> chains;
    for (auto& [i, a] : articulations) {
        PxArticulationReducedCoordinate* chain = gPhysics->createArticulationReducedCoordinate();
        chain->setSolverIterationCounts(a.positionIterations, a.velocityIterations);
        chain->setArticulationFlag(PxArticulationFlag::eFIX_BASE, a.held != 0);
        chain->setSleepThreshold(5e-5f);
        chain->setStabilizationThreshold(1e-5f);
        chains[i] = chain;
        const Body& root = bodies[a.root];
        PxArticulationLink* link = chain->createLink(nullptr, PxTransform(root.pose.p + lift, root.pose.q));
        setUp(*link, root);
        actors[a.root] = link;
    }
    for (const Joint& j : joints) {  // parents first
        if (j.articulation < 0) continue;
        const Body& b = bodies[j.child];
        auto* parent = static_cast<PxArticulationLink*>(actors[j.parent]);
        PxArticulationLink* link =
            chains[j.articulation]->createLink(parent, PxTransform(b.pose.p + lift, b.pose.q));
        setUp(*link, b);
        actors[j.child] = link;
        PxArticulationJointReducedCoordinate* joint = link->getInboundJoint();
        joint->setParentPose(j.parentFrame);
        joint->setChildPose(j.childFrame);
        if (j.type == "fixed") {
            joint->setJointType(PxArticulationJointType::eFIX);
            continue;
        }
        const bool slides = j.type == "prismatic";
        joint->setJointType(slides ? PxArticulationJointType::ePRISMATIC
                            : j.type == "revolute" ? PxArticulationJointType::eREVOLUTE
                                                   : PxArticulationJointType::eSPHERICAL);
        const PxArticulationAxis::Enum turning[3] = {PxArticulationAxis::eTWIST, PxArticulationAxis::eSWING1,
                                                     PxArticulationAxis::eSWING2};
        for (size_t k = 0; k < j.axes.size(); k++) {
            const Axis& a = j.axes[k];
            const PxArticulationAxis::Enum axis = slides ? PxArticulationAxis::eX : turning[k];
            joint->setMotion(axis, a.limited > 0.5f ? PxArticulationMotion::eLIMITED : PxArticulationMotion::eFREE);
            if (a.limited > 0.5f) joint->setLimitParams(axis, PxArticulationLimit(a.lower, a.upper));
            PxArticulationDrive drive;
            drive.stiffness = a.stiffness;
            drive.damping = a.damping;
            drive.envelope.maxEffort = PX_MAX_F32;
            drive.driveType = PxArticulationDriveType::eFORCE;
            joint->setDriveParams(axis, drive);
            joint->setDriveTarget(axis, a.target);
            joint->setArmature(axis, a.armature);
            joint->setMaxJointVelocity(axis, PX_MAX_F32);
            joint->setJointPosition(axis, a.position);
        }
    }
    for (auto& [i, b] : bodies) {
        if (b.articulation >= 0) continue;
        PxRigidDynamic* actor = gPhysics->createRigidDynamic(PxTransform(b.pose.p + lift, b.pose.q));
        setUp(*actor, b);
        actor->setRigidBodyFlag(PxRigidBodyFlag::eKINEMATIC, b.mass == 0);
        actor->setSolverIterationCounts(b.positionIterations, b.velocityIterations);
        actors[i] = actor;
    }
    std::vector<PxRigidStatic*> statics;
    for (auto& [body, text] : shapes) {
        std::istringstream in(text);
        if (body >= 0) {
            addShape(*actors[body], in);
        } else {
            statics.push_back(gPhysics->createRigidStatic(PxTransform(PxIdentity)));
            addShape(*statics.back(), in);
        }
    }
    for (auto& [i, b] : bodies)
        if (b.inertia.isZero()) PxRigidBodyExt::setMassAndUpdateInertia(*actors[i], b.mass);
    for (PxRigidStatic* actor : statics) scene->addActor(*actor);
    for (auto& [i, chain] : chains) {
        scene->addArticulation(*chain);
        chain->updateKinematic(PxArticulationKinematicFlag::ePOSITION | PxArticulationKinematicFlag::eVELOCITY);
    }
    for (auto& [i, b] : bodies)
        if (b.articulation < 0) scene->addActor(*actors[i]);
    for (const Joint& j : joints) {  // of two free bodies: the general joint, on the one axis it leaves
        if (j.articulation >= 0) continue;
        PxD6Joint* joint = PxD6JointCreate(*gPhysics, actors[j.parent], j.parentFrame, actors[j.child], j.childFrame);
        if (j.type == "fixed") continue;
        const bool slides = j.type == "prismatic";
        const Axis& a = j.axes.at(0);
        const PxD6Axis::Enum axis = slides ? PxD6Axis::eX : PxD6Axis::eTWIST;
        joint->setMotion(axis, a.limited > 0.5f ? PxD6Motion::eLIMITED : PxD6Motion::eFREE);
        if (a.limited > 0.5f && slides) joint->setLinearLimit(axis, PxJointLinearLimitPair(scale, a.lower, a.upper));
        if (a.limited > 0.5f && !slides) joint->setTwistLimit(PxJointAngularLimitPair(a.lower, a.upper));
        joint->setDrive(slides ? PxD6Drive::eX : PxD6Drive::eTWIST, PxD6JointDrive(a.stiffness, a.damping, PX_MAX_F32));
        const PxQuat turned(slides ? 0.0f : a.target, PxVec3(1, 0, 0));
        joint->setDrivePosition(PxTransform(PxVec3(slides ? a.target : 0.0f, 0, 0), turned));
    }
    std::map<int, PxD6Joint*> drives;
    for (auto& [i, m] : motors) {
        const PxTransform pose = actors[i]->getGlobalPose();
        const PxTransform at(pose.p, PxShortestRotation(PxVec3(1, 0, 0), m.axis.getNormalized()));
        PxD6Joint* joint = PxD6JointCreate(*gPhysics, nullptr, at, actors[i], pose.getInverse() * at);
        const bool turn = m.kind == "turn";
        for (int k = 0; k < PxD6Axis::eCOUNT; k++) joint->setMotion(PxD6Axis::Enum(k), PxD6Motion::eFREE);
        // PhysX puts a body that moves by 2 cm/s to sleep after 0.4 s, and a plug would stop half way in
        if (PxRigidDynamic* body = actors[i]->is<PxRigidDynamic>()) body->setSleepThreshold(0);
        if (PxArticulationLink* link = actors[i]->is<PxArticulationLink>()) link->getArticulation().setSleepThreshold(0);
        if (!turn) {
            PxRigidBody& held = *actors[i];
            held.setMass(held.getMass() + HAND_MASS);
            held.setMassSpaceInertiaTensor(held.getMassSpaceInertiaTensor() + PxVec3(HAND_INERTIA));
            held.setActorFlag(PxActorFlag::eDISABLE_GRAVITY, true);
            const float across = 2 * std::sqrt(HAND_SPRING * HAND_MASS), about = 2 * std::sqrt(HAND_TURN * HAND_INERTIA);
            joint->setDrive(PxD6Drive::eY, PxD6JointDrive(HAND_SPRING, across, PX_MAX_F32));
            joint->setDrive(PxD6Drive::eZ, PxD6JointDrive(HAND_SPRING, across, PX_MAX_F32));
            joint->setAngularDriveConfig(PxD6AngularDriveConfig::eSLERP);
            joint->setDrive(PxD6Drive::eSLERP, PxD6JointDrive(HAND_TURN, about, PX_MAX_F32));
        }
        joint->setDrive(turn ? PxD6Drive::eTWIST : PxD6Drive::eX, drive(m, m.effort));
        joint->setDriveVelocity(PxVec3(turn ? 0 : m.speed, 0, 0), PxVec3(turn ? -m.speed : 0, 0, 0));
        drives[i] = joint;
    }

    float startError = 0;  // how far the chains start from the poses the file gives
    for (auto& [i, b] : bodies)
        startError = std::max(startError, (actors[i]->getGlobalPose().p - b.pose.p - lift).magnitude());

    std::ofstream poses;
    if (argc > 5) poses.open(argv[5]);
    const int steps = int(seconds * hz + 0.5f);
    int lost = -1;
    float lowest = 0, fastest = 0;
    float moved = 0, climbed = 0;  // the longest way of a body in the last half second, and the longest up or down
    int lowestBody = -1, fastestBody = -1, movedBody = -1, climbedBody = -1;
    std::map<int, PxVec3> before;
    const auto begin = std::chrono::steady_clock::now();
    for (int s = 0; s < steps && lost < 0; s++) {
        for (auto& [i, m] : motors) {
            if (s * gStep < m.back) continue;
            const bool turn = m.kind == "turn";
            drives[i]->setDrive(turn ? PxD6Drive::eTWIST : PxD6Drive::eX, drive(m, m.pull));
            drives[i]->setDriveVelocity(PxVec3(turn ? 0 : -m.speed, 0, 0), PxVec3(turn ? m.speed : 0, 0, 0));
            m.back = PX_MAX_F32;
        }
        scene->simulate(gStep);
        scene->fetchResults(true);
        lowest = PX_MAX_F32;
        fastest = 0;
        if (poses) poses << (s + 1) * gStep;
        for (auto& [i, actor] : actors) {
            const PxVec3 centre = actor->getGlobalPose().transform(actor->getCMassLocalPose().p);
            const float speed = actor->getLinearVelocity().magnitude();
            if (!centre.isFinite() || !PxIsFinite(speed) || centre.magnitude() > 1e3f) lost = s;
            if (centre.z < lowest) lowest = centre.z, lowestBody = i;
            if (speed > fastest) fastest = speed, fastestBody = i;
            if (s == std::max(0, steps - 1 - int(hz / 2))) before[i] = centre;
            if (s == steps - 1) {
                const PxVec3 way = centre - before[i];
                if (way.magnitude() > moved) moved = way.magnitude(), movedBody = i;
                if (std::fabs(way.z) > climbed) climbed = std::fabs(way.z), climbedBody = i;
            }
            if (poses) poses << ' ' << centre.x << ' ' << centre.y << ' ' << centre.z;
            if (poses && motors.count(i) && motors[i].kind == "turn")
                poses << ' ' << actor->getAngularVelocity().dot(motors[i].axis);
        }
        if (poses) poses << '\n';
    }
    const double wall = std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count();
    printf("{\"physx\": \"%d.%d.%d\", \"bodies\": %zu, \"articulations\": %zu, \"start_error_mm\": %.5f, "
           "\"hull_inside_mm\": %.5f, \"hull_outside_mm\": %.5f, \"hulls_not_for_gpu\": %d, ",
           PX_PHYSICS_VERSION_MAJOR, PX_PHYSICS_VERSION_MINOR, PX_PHYSICS_VERSION_BUGFIX, bodies.size(),
           articulations.size(), 1e3f * startError, 1e3f * gHullIn, 1e3f * gHullOut, gHullsNotGpu);
    if (lost >= 0)
        printf("\"finite\": false, \"lost_at_s\": %.4f, ", (lost + 1) * gStep);
    else
        printf("\"finite\": true, \"lowest_mm\": %.4f, \"lowest_body\": %d, \"fastest_m_s\": %.6f, "
               "\"fastest_body\": %d, \"moved_mm\": %.4f, \"moved_body\": %d, \"climbed_mm\": %.4f, "
               "\"climbed_body\": %d, ", 1e3f * lowest, lowestBody, fastest, fastestBody, 1e3f * moved,
               movedBody, 1e3f * climbed, climbedBody);
    printf("\"times_real_time\": %.2f, \"final\": [", (lost < 0 ? steps : lost + 1) * gStep / wall);
    const char* comma = "";
    for (auto& [i, actor] : actors) {  // of each body: x y z, qx qy qz qw, vx vy vz
        if (lost >= 0) break;
        const PxTransform t = actor->getGlobalPose();
        const PxVec3 v = actor->getLinearVelocity();
        printf("%s[%.9g, %.9g, %.9g, %.9g, %.9g, %.9g, %.9g, %.9g, %.9g, %.9g]", comma, t.p.x, t.p.y, t.p.z,
               t.q.x, t.q.y, t.q.z, t.q.w, v.x, v.y, v.z);
        comma = ", ";
    }
    printf("]}\n");
    return 0;
}
