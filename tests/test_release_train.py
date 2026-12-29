"""The nightly release train (scripts/release_train.py): what each night does, and the files it writes."""

import datetime as dt
import importlib.util
import subprocess
from pathlib import Path

from packaging.version import Version

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("release_train", ROOT / "scripts" / "release_train.py")
train = importlib.util.module_from_spec(spec)
spec.loader.exec_module(train)

DAY = dt.date(2026, 12, 10)
CHANGELOG = """# Changelog

Intro.

## [Unreleased]

### Added

- NIST pegs.

### Fixed

- A washer's bore.

## [0.8.0b1] - 2026-12-03 (beta)

### Added

- Dowel pins.
"""


def plan(version="0.8.0b1", entries=None, commits=("a commit",), released=True, last=3, started=7, **kw):
    return train.decide(
        Version(version),
        entries if entries is not None else {},
        list(commits),
        released=released,
        last_release=DAY - dt.timedelta(days=last),
        started=DAY - dt.timedelta(days=started),
        day=DAY,
        **kw,
    )


def test_new_features_make_a_minor_beta_once_the_minor_is_7_days_old():
    entries = {"Added": ["- x"]}
    assert plan(entries=entries, started=7)[:2] == ("release", "0.9.0b1")
    action, version, reason = plan(entries=entries, started=6)
    assert (action, version) == ("dev", "0.8.0b1.post0.dev20261210") and "wait" in reason
    assert plan(entries=entries, started=6, commits=())[0] == "none"


def test_fixes_alone_raise_the_last_number_once_a_day():
    entries = {"Fixed": ["- y"]}
    assert plan(entries=entries, last=1)[:2] == ("release", "0.8.0b2")
    assert plan("0.9.0", entries=entries, last=1)[:2] == ("release", "0.9.1")
    assert plan(entries=entries, last=0)[0] == "dev"
    assert plan(entries={"Documentation": ["- z"]}, last=2)[:2] == ("release", "0.8.0b2")


def test_a_quiet_beta_becomes_stable_after_7_days_unless_blocked():
    # no new commit is needed: the night still checks whether a beta is due
    assert plan(commits=(), last=7)[:2] == ("release", "0.8.0")
    assert plan(commits=(), last=6)[0] == "none"
    assert plan(commits=(), last=9, blockers=1)[0] == "none"
    assert plan("0.8.0", commits=(), last=30)[0] == "none"  # a stable version stays


def test_what_breaks_a_promise_waits_for_a_major_version_made_by_hand():
    """docs/stability.md: from 1.0 on, changed values and removals only come in a new major."""
    for heading in ("Changed values", "Removed"):
        entries = {heading: ["- x"], "Added": ["- y"], "Fixed": ["- z"]}
        for version in ("1.0.0", "1.1.0b1"):
            action, _, reason = plan(version, entries=entries, started=30, last=30)
            assert action == "dev" and "need version 2.0.0" in reason, (heading, version)
        assert plan("1.0.0", entries=entries, started=30, commits=())[0] == "none"
        assert "need version 2.0.0" in plan("2.0.0b1", entries=entries, started=30)[2]
        # before 1.0, as it was: with the entries beside them
        assert plan("0.9.0b1", entries=entries)[:2] == ("release", "0.10.0b1")
    # the section as it is written in a changelog
    text = "## [Unreleased]\n\n### Changed values\n\n- A mass.\n\n### Fixed\n\n- y\n"
    assert plan("1.0.0", entries=train.unreleased(text), last=5)[0] == "dev"


def test_after_1_0_features_and_fixes_go_on_as_before():
    assert plan("1.0.0", entries={"Added": ["- x"]})[:2] == ("release", "1.1.0b1")
    assert plan("1.0.0", entries={"Fixed": ["- y"]})[:2] == ("release", "1.0.1")
    assert plan("1.1.0b1", commits=(), last=7)[:2] == ("release", "1.1.0")


def test_a_stable_primvaria_requires_no_beta():
    """With a beta as the minimum, pip would give the generators' betas to who asks for a stable suite."""
    pyproject = '"granulaire>=1.1.0b1,<2",\n"maillage>=1.0.0,<2",\n"filaire>=1.0.0",\n'
    betas = train.required_betas(pyproject)
    assert betas == "granulaire 1.1.0b1"
    action, _, reason = plan("1.1.0b1", commits=(), last=9, betas=betas)
    assert action == "none" and "requires granulaire 1.1.0b1" in reason
    assert train.required_betas(pyproject.replace("1.1.0b1", "1.1.0")) == ""
    assert train.required_betas('"primvaria-contract>=1.0.0,<2"') == ""  # a generator's own file


def test_nothing_while_a_release_is_unfinished():
    assert plan(entries={"Added": ["- x"]}, released=False)[0] == "none"
    assert plan(entries={"Added": ["- x"]}, release_pr=True)[0] == "none"


def test_unreleased_entries_by_heading():
    entries = train.unreleased(CHANGELOG)
    assert entries == {"Added": ["- NIST pegs."], "Fixed": ["- A washer's bore."]}
    assert train.unreleased("## [Unreleased]\n\n### Added\n\n## [0.1.0] - x\n") == {}
    assert train.unreleased("## [0.1.0] - x\n\n### Added\n\n- old\n") == {}


def test_release_changelog_moves_the_entries_under_the_new_version():
    out = train.release_changelog(CHANGELOG, Version("0.8.0b1"), "0.9.0b1", DAY)
    assert "## [Unreleased]\n\n## [0.9.0b1] - 2026-12-10 (beta)\n\n### Added\n\n- NIST pegs." in out
    assert train.unreleased(out) == {}
    assert out.count("## [0.8.0b1]") == 1
    stable = train.release_changelog(out, Version("0.9.0b1"), "0.9.0", DAY)
    assert "## [0.9.0] - 2026-12-10\n\nStable release of 0.9.0b1, unchanged since its beta." in stable
    # no [Unreleased] section at all: one is made
    bare = train.release_changelog("# Changelog\n\n## [0.1.0] - x\n", Version("0.1.0"), "0.1.1", DAY)
    assert bare.index("## [Unreleased]") < bare.index("## [0.1.1]") < bare.index("## [0.1.0]")


def test_add_entry_under_its_heading():
    out = train.add_entry(CHANGELOG, "Changed", "- Generators released.")
    assert train.unreleased(out)["Changed"] == ["- Generators released."]
    out = train.add_entry(out, "Added", "- More.")
    assert train.unreleased(out)["Added"] == ["- NIST pegs.", "- More."]
    bare = train.add_entry("# Changelog\n\n## [0.1.0] - x\n", "Changed", "- y")
    assert train.unreleased(bare) == {"Changed": ["- y"]}


def test_follow_raises_only_older_minimums():
    pyproject = '"granulaire>=0.8.0b1",\n"quincaillerie>=0.8.0b1",\n"filaire>=0.8.0b1",\n'
    latest = {"granulaire": Version("0.8.0b1"), "quincaillerie": Version("0.9.0b1")}
    latest["filaire"] = Version("0.7.0")
    out, raised = train.follow(pyproject, latest)
    assert raised == {"quincaillerie": "0.9.0b1"}
    assert '"quincaillerie>=0.9.0b1"' in out and '"filaire>=0.8.0b1"' in out


def test_follow_keeps_the_bound_and_leaves_a_new_major_to_a_person():
    pyproject = '"granulaire>=1.0.0,<2",\n"primvaria-contract>=1.0.0,<2",\n'
    assert train.requirement(pyproject, "granulaire") == ("1.0.0", "<2")
    assert train.requirement(pyproject, "maillage") is None
    out, raised = train.follow(pyproject, {"granulaire": Version("1.1.0b1")})
    assert raised == {"granulaire": "1.1.0b1"} and '"granulaire>=1.1.0b1,<2"' in out
    versions = ["0.10.0b2", "1.0.0", "1.0.1.dev3", "1.0.1", "2.0.0b1", "2.0.0"]
    assert train.latest_allowed(versions, "<2") == Version("1.0.1")
    assert train.latest_allowed(versions, "") == Version("2.0.0")
    assert train.latest_allowed([*versions, "1.1.0b1"], "<2") == Version("1.1.0b1")


def test_pins_name_exact_versions_with_the_extras_the_tests_need():
    latest = {"granulaire": Version("0.9.0b1"), "maillage": Version("0.7.0b1"), "filaire": Version("0.9.0")}
    assert train.pins(latest) == "granulaire==0.9.0b1 maillage[sim]==0.7.0b1 filaire[sim]==0.9.0"


def job(name, conclusion="success", machine=True):
    return {
        "name": name,
        "conclusion": conclusion,
        "runner_id": 1000009643 if machine else 0,
        "steps": [{"name": "Set up job"}] if machine else [],
    }


def test_a_release_that_only_lacked_a_machine_runs_again_up_to_the_limit():
    # as GitHub reported Granulaire 0.10.0b2's release on 22 December 2026
    jobs = [
        job("Tests (Python 3.12, ubuntu-latest)"),
        job("Tests (Python 3.12, macos-latest)", "cancelled", machine=False),
        job("release", "skipped", machine=False),
        job("pypi", "skipped", machine=False),
    ]
    again, reason = train.relaunch(1, jobs)
    assert again and "macos-latest" in reason and "ubuntu" not in reason
    assert train.relaunch(train.ATTEMPTS - 1, jobs)[0]
    assert not train.relaunch(train.ATTEMPTS, jobs)[0]
    # a test that failed, a job stopped while it ran: the release must not go out on a second try
    assert not train.relaunch(1, [*jobs, job("Tests (Python 3.12, windows-latest)", "failure")])[0]
    assert not train.relaunch(1, [*jobs, job("Newton on CPU", "cancelled")])[0]
    assert not train.relaunch(1, jobs[:1])[0]


def test_relaunch_asks_github_only_when_the_run_is_still_stopped(monkeypatch):
    run = {"name": "Release", "head_branch": "v0.10.0b2", "status": "completed", "run_attempt": 2}
    jobs = {"jobs": [job("Tests (Python 3.12, macos-latest)", "cancelled", machine=False)]}
    asked = []

    def gh_api(*args):
        asked.append(args)
        return jobs if "jobs?" in args[-1] else run

    monkeypatch.setattr(train, "gh_api", gh_api)
    monkeypatch.setenv("GITHUB_REPOSITORY", "drscaon/granulaire")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    again = ("-X", "POST", "repos/drscaon/granulaire/actions/runs/123/rerun-failed-jobs")
    run["conclusion"] = "failure"
    assert train.main(["relaunch", "123"]) == 0 and asked[-1] == again
    asked.clear()
    run.update(status="queued", conclusion=None)  # someone has already started it again
    assert train.main(["relaunch", "123"]) == 0 and again not in asked


def test_versions_order_as_the_channels_mean():
    # a nightly sorts after the release it builds on and before the next one
    v = [Version(x) for x in ("0.8.0b1", "0.8.0b1.post0.dev20261205", "0.8.0b2", "0.8.0", "0.8.1", "0.9.0b1")]
    assert v == sorted(v)


def test_plan_reads_a_repository(tmp_path, monkeypatch):
    def run(*args):
        subprocess.run(args, cwd=tmp_path, check=True, capture_output=True)

    run("git", "init", "-q", "-b", "main")
    run("git", "config", "user.email", "t@example.com")
    run("git", "config", "user.name", "t")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.8.0b1"\n')
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG)
    run("git", "add", ".")
    run("git", "commit", "-qm", "first")
    run("git", "tag", "v0.8.0b1")
    run("git", "tag", "nightly")
    monkeypatch.chdir(tmp_path)
    assert train.new_commits() == []
    (tmp_path / "a.txt").write_text("a")
    run("git", "add", ".")
    run("git", "commit", "-qm", "Release 0.8.0b2")
    assert train.new_commits() == []  # the train's own commits do not count
    run("git", "commit", "-qm", "A change", "--allow-empty")
    assert train.new_commits() == ["A change"]
    assert train.project_version() == Version("0.8.0b1")
    train.set_project_version("0.9.0b1")
    assert train.project_version() == Version("0.9.0b1")
