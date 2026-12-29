"""The nightly release train of the Primvaria repositories (docs/releases.md).

Every night each repository asks this script what to do, from its own pyproject.toml, its
CHANGELOG.md and its git history:

    python release_train.py plan              # writes action=..., version=..., reason=...
    python release_train.py prepare 0.9.0b1   # pyproject.toml and CHANGELOG.md for that release
    python release_train.py dev-version       # sets a .dev version in pyproject.toml, prints it
    python release_train.py follow            # primvaria: raise the generators' minimum versions
    python release_train.py relaunch 12345    # a failed night or release: again, if it lacked a machine

The rules, in order:

* nothing new on main since the last night (the `nightly` tag), and no beta due to become
  stable: nothing to do;
* the [Unreleased] section of CHANGELOG.md has Changed values or Removed entries, from 1.0 on:
  no release, they need a new major version, which a person releases (docs/stability.md);
* it has Added, Changed or Deprecated entries: a new minor beta (1.1.0b1 -> 1.2.0b1), once the
  current minor is 7 days old;
* it has only Fixed, Security or Documentation entries: the last number (1.1.0b1 -> 1.1.0b2,
  1.1.0 -> 1.1.1), once the last release is 1 day old;
* it is empty and the version is a beta that has stood 7 days: the stable release of that
  version (1.1.0b2 -> 1.1.0), unless an open issue carries the label `blocker`, or primvaria
  still requires a beta of a generator;
* anything else with new commits: a development build (1.1.0b1.post0.dev20270105) on the
  rolling `nightly` GitHub release.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

from packaging.specifiers import SpecifierSet
from packaging.version import Version

MINOR_DAYS = 7  # between two minor releases, and before a beta becomes stable
PATCH_DAYS = 1  # between two releases of the last number
ATTEMPTS = 10  # of a night or a release that lacks a machine: about 15 minutes each
FEATURES = ("Added", "Changed", "Removed", "Deprecated")
FIXES = ("Fixed", "Security", "Documentation")
BREAKING = ("Changed values", "Removed")  # from 1.0 on, only in a new major version, made by hand
RELEASE_SUBJECT = "Release "  # the subject of the commits the train itself makes
MARKER = "nightly"  # the tag on the last commit a night has seen
MEMBERS = ("granulaire", "maillage", "filaire", "quincaillerie")
EXTRAS = {"maillage": "[sim]", "filaire": "[sim]"}  # what primvaria's tests need of them, as in ci.yml
TZ = ZoneInfo("Europe/Paris")


def today() -> dt.date:
    return dt.datetime.now(TZ).date()


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def tag_exists(tag: str) -> bool:
    found = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"], capture_output=True)
    return found.returncode == 0


def tag_date(tag: str) -> dt.date:
    stamp = git("log", "-1", "--format=%cI", tag)
    return dt.datetime.fromisoformat(stamp).astimezone(TZ).date()


def project_version(root: Path = Path(".")) -> Version:
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    return Version(re.search(r'(?m)^version\s*=\s*"([^"]+)"', text).group(1))


def set_project_version(version: str, root: Path = Path(".")) -> None:
    path = root / "pyproject.toml"
    text = path.read_text(encoding="utf-8")
    text = re.sub(r'(?m)^(version\s*=\s*)"[^"]+"', rf'\g<1>"{version}"', text, count=1)
    path.write_text(text, encoding="utf-8")


def unreleased(changelog: str) -> dict[str, list[str]]:
    """The entries of the [Unreleased] section, by heading ({} when there is none)."""
    m = re.search(r"(?ms)^## \[Unreleased\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog)
    if not m:
        return {}
    out, heading = {}, None
    for line in m.group(1).splitlines():
        h = re.match(r"^### (.+?)\s*$", line)
        if h:
            heading = h.group(1)
        elif heading and re.match(r"^\s*[-*] \S", line):
            out.setdefault(heading, []).append(line)
    return out


def new_commits() -> list[str]:
    """Subjects of the commits on HEAD since the last night, without the train's own."""
    span = f"{MARKER}..HEAD" if tag_exists(MARKER) else "HEAD"
    subjects = [s for s in git("log", "--format=%s", span).splitlines() if s]
    return [s for s in subjects if not s.startswith(RELEASE_SUBJECT)]


def minor_start(v: Version) -> dt.date:
    """The day the current minor was first released (its earliest tag)."""
    tags = [t for t in git("tag", "--list", f"v{v.major}.{v.minor}.*").splitlines() if t]
    return min(tag_date(t) for t in tags) if tags else today()


def next_minor(v: Version) -> str:
    return f"{v.major}.{v.minor + 1}.0b1"


def next_fix(v: Version) -> str:
    base = f"{v.major}.{v.minor}.{v.micro}"
    if v.pre:  # 0.9.0b1 -> 0.9.0b2
        return f"{base}{v.pre[0]}{v.pre[1] + 1}"
    return f"{v.major}.{v.minor}.{v.micro + 1}"


def dev_version(v: Version, day: dt.date) -> str:
    return f"{v}.post0.dev{day:%Y%m%d}"


def decide(
    v: Version,
    entries: dict[str, list[str]],
    commits: list[str],
    *,
    released: bool,
    last_release: dt.date,
    started: dt.date,
    day: dt.date,
    blockers: int = 0,
    release_pr: bool = False,
    betas: str = "",
) -> tuple[str, str, str]:
    """(action, version, reason): action is none, dev or release."""
    if not released:
        return "none", str(v), f"v{v} is not tagged yet: the release of the last night is not finished"
    if release_pr:
        return "none", str(v), "a release pull request is still open"
    breaking = ", ".join(h for h in BREAKING if entries.get(h)) if v.major else ""
    features = ", ".join(h for h in FEATURES if entries.get(h))
    fixes = ", ".join(h for h in FIXES if entries.get(h))
    minor = f"{v.major}.{v.minor}"
    if breaking:  # a beta of a major version may still change what that major version changes
        major = v.major if v.pre and not (v.minor or v.micro) else v.major + 1
        reason = f"{breaking} entries need version {major}.0.0, which a person releases"
    elif features:
        age = (day - started).days
        if age >= MINOR_DAYS:
            return "release", next_minor(v), f"{features} entries; {minor} is {age} days old"
        reason = f"{features} entries wait for {minor} to be {MINOR_DAYS} days old ({age} now)"
    elif fixes:
        age = (day - last_release).days
        if age >= PATCH_DAYS:
            return "release", next_fix(v), f"only {fixes} entries; v{v} is {age} days old"
        reason = f"{fixes} entries wait for v{v} to be {PATCH_DAYS} day old"
    elif v.pre and (age := (day - last_release).days) >= MINOR_DAYS:
        if blockers:
            reason = f"v{v} would become stable, but {blockers} open issue(s) carry the label blocker"
        elif betas:
            reason = f"v{v} would become stable, but it requires {betas}"
        else:
            return "release", v.base_version, f"v{v} has stood {age} days with nothing new"
    else:
        reason = "nothing unreleased in CHANGELOG.md"
    if commits:
        return "dev", dev_version(v, day), f"{reason}; {len(commits)} new commit(s): development build"
    return "none", str(v), f"{reason}; no new commit since the last night"


def open_blockers() -> int:
    out = subprocess.run(
        ["gh", "issue", "list", "--label", "blocker", "--state", "open", "--json", "number"],
        capture_output=True,
        text=True,
    )
    return len(json.loads(out.stdout or "[]")) if out.returncode == 0 else 0


def open_release_pr() -> bool:
    out = subprocess.run(
        ["gh", "pr", "list", "--state", "open", "--search", "head:release/", "--json", "headRefName"],
        capture_output=True,
        text=True,
    )
    prs = json.loads(out.stdout or "[]") if out.returncode == 0 else []
    return any(p["headRefName"].startswith("release/") for p in prs)


def cmd_plan() -> int:
    v = project_version()
    changelog = Path("CHANGELOG.md").read_text(encoding="utf-8")
    released = tag_exists(f"v{v}")
    action, version, reason = decide(
        v,
        unreleased(changelog),
        new_commits(),
        released=released,
        last_release=tag_date(f"v{v}") if released else today(),
        started=minor_start(v),
        day=today(),
        blockers=open_blockers(),
        release_pr=open_release_pr(),
        betas=required_betas(Path("pyproject.toml").read_text(encoding="utf-8")),
    )
    lines = [f"action={action}", f"version={version}", f"reason={reason}"]
    print("\n".join(lines))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"**{action}** {version}: {reason}\n")
    return 0


def release_changelog(changelog: str, old: Version, new: str, day: dt.date) -> str:
    """CHANGELOG.md with the [Unreleased] entries under the new version's heading, and an
    empty [Unreleased] above it. A stable release of a beta notes that it is that beta."""
    label = " (beta)" if Version(new).is_prerelease else ""
    heading = f"## [{new}] - {day:%Y-%m-%d}{label}"
    m = re.search(r"(?ms)^## \[Unreleased\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog)
    body = m.group(1).strip() if m else ""
    if not body:
        body = f"Stable release of {old}, unchanged since its beta."
    block = f"## [Unreleased]\n\n{heading}\n\n{body}\n\n"
    if m:
        return changelog[: m.start()] + block + changelog[m.end() :]
    first = re.search(r"(?m)^## \[", changelog)
    at = first.start() if first else len(changelog)
    return changelog[:at] + block + changelog[at:]


def cmd_prepare(new: str) -> int:
    old = project_version()
    path = Path("CHANGELOG.md")
    path.write_text(release_changelog(path.read_text(encoding="utf-8"), old, new, today()), encoding="utf-8")
    set_project_version(new)
    print(new)
    return 0


def cmd_dev_version() -> int:
    version = dev_version(project_version(), today())
    set_project_version(version)
    print(version)
    return 0


def requirement(pyproject: str, name: str) -> tuple[str, str] | None:
    """(minimum, bound) of a member in primvaria's dependencies: ("1.0.0", "<2"), the bound empty
    when there is none; None when the member is not required, as in the generators themselves."""
    m = re.search(rf'"{name}>=([^",]+)(?:,([^"]+))?"', pyproject)
    return (m.group(1), m.group(2) or "") if m else None


def required_betas(pyproject: str) -> str:
    """The members whose minimum is a pre-release: pip would then take their betas too."""
    found = {n: r[0] for n in MEMBERS if (r := requirement(pyproject, n))}
    return ", ".join(f"{n} {v}" for n, v in found.items() if Version(v).is_prerelease)


def latest_allowed(versions: list[str], bound: str) -> Version:
    """The latest of these versions within the bound: a new major version of a generator changes its
    values, so primvaria moves to it with a major version of its own, by hand."""
    allowed = [Version(v) for v in versions if SpecifierSet(bound).contains(v, prereleases=True)]
    return max(v for v in allowed if not v.is_devrelease)


def latest_on_pypi(name: str, bound: str = "") -> Version:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=30) as r:
        releases = json.load(r)["releases"]
    return latest_allowed([v for v, files in releases.items() if files], bound)


def follow(pyproject: str, latest: dict[str, Version]) -> tuple[str, dict[str, str]]:
    """pyproject.toml with each member's minimum raised to its latest release; {name: version}
    of the members raised."""
    raised = {}
    for name, version in latest.items():
        required = requirement(pyproject, name)
        if required and Version(required[0]) < version:
            pyproject = pyproject.replace(f'"{name}>={required[0]}', f'"{name}>={version}')
            raised[name] = str(version)
    return pyproject, raised


def pins(latest: dict[str, Version]) -> str:
    """The pip requirements of exactly these versions, with the extras primvaria's tests need."""
    return " ".join(f"{n}{EXTRAS.get(n, '')}=={v}" for n, v in latest.items())


def cmd_follow() -> int:
    path = Path("pyproject.toml")
    text = path.read_text(encoding="utf-8")
    latest = {n: latest_on_pypi(n, (requirement(text, n) or ("", ""))[1]) for n in MEMBERS}
    text, raised = follow(text, latest)
    path.write_text(text, encoding="utf-8")
    summary = ", ".join(f"{n} {v}" for n, v in raised.items())
    print(f"raised={summary}\ninstall={pins(latest)}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"raised={summary}\ninstall={pins(latest)}\n")
    if raised:
        changelog = Path("CHANGELOG.md")
        line = f"- Generators released: {summary}; primvaria requires them."
        text = add_entry(changelog.read_text(encoding="utf-8"), "Changed", line)
        changelog.write_text(text, encoding="utf-8")
    return 0


def add_entry(changelog: str, heading: str, line: str) -> str:
    """CHANGELOG.md with one entry added under ### heading of [Unreleased] (both made if needed)."""
    m = re.search(r"(?ms)^## \[Unreleased\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog)
    if not m:
        first = re.search(r"(?m)^## \[", changelog)
        at = first.start() if first else len(changelog)
        return changelog[:at] + f"## [Unreleased]\n\n### {heading}\n\n{line}\n\n" + changelog[at:]
    body = m.group(1)
    h = re.search(rf"(?m)^### {re.escape(heading)}\s*\n", body)
    if h:
        end = re.search(r"(?m)^### ", body[h.end() :])
        at = h.end() + (end.start() if end else len(body) - h.end())
        part = body[:at].rstrip("\n") + f"\n{line}\n\n" + body[at:].lstrip("\n")
    else:
        part = f"\n### {heading}\n\n{line}\n\n" + body.lstrip("\n")
    return changelog[: m.start(1)] + part + changelog[m.end(1) :]


def relaunch(attempt: int, jobs: list[dict]) -> tuple[bool, str]:
    """(again, reason) for a failed night or release, from the jobs of its last attempt.

    GitHub cancels a job that no machine has taken after about 15 minutes, which happens with macOS:
    the job has no runner and no step, and the release stops there with nothing wrong in it. The run
    goes again if that is all that stopped it."""
    stopped = [j for j in jobs if j["conclusion"] not in ("success", "skipped")]
    waited = [j for j in stopped if j["conclusion"] == "cancelled" and not j["runner_id"] and not j["steps"]]
    others = [j["name"] for j in stopped if j not in waited]
    names = ", ".join(j["name"] for j in waited)
    if others:
        return False, f"stopped by {', '.join(others)}"
    if not waited:
        return False, "no job lacked a machine"
    if attempt >= ATTEMPTS:
        return False, f"no machine for {names} in {attempt} attempts: left as it is"
    return True, f"no machine for {names}: attempt {attempt + 1} of {ATTEMPTS}"


def gh_api(*args: str) -> dict:
    out = subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True).stdout
    return json.loads(out or "{}")


def cmd_relaunch(run: str) -> int:
    url = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{run}"
    now = gh_api(url)
    if now["conclusion"] != "failure":  # none yet: someone has already started it again
        again, reason = False, f"{now['status']}, {now['conclusion'] or 'no conclusion yet'}"
    else:
        again, reason = relaunch(now["run_attempt"], gh_api(f"{url}/jobs?per_page=100")["jobs"])
    if again:
        for left in (2, 1, 0):  # GitHub may refuse for a moment, while it closes the last attempt
            try:
                gh_api("-X", "POST", f"{url}/rerun-failed-jobs")
                break
            except subprocess.CalledProcessError as e:
                print(e.stderr, file=sys.stderr)
                if not left:
                    raise
                time.sleep(30)
    said = "started again" if again else "not started again"
    line = f"{now['name']} {now['head_branch']}: {said}, {reason}"
    print(line)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(line + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["plan"]:
        return cmd_plan()
    if argv[:1] == ["prepare"] and len(argv) == 2:
        return cmd_prepare(argv[1])
    if argv[:1] == ["dev-version"]:
        return cmd_dev_version()
    if argv[:1] == ["follow"]:
        return cmd_follow()
    if argv[:1] == ["relaunch"] and len(argv) == 2:
        return cmd_relaunch(argv[1])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
