# Releases

The five repositories (primvaria and its four generators: Granulaire, Maillage, Filaire,
Quincaillerie) are released by a nightly release train. Nobody tags by hand: changes are
merged during the day, each with its line in `CHANGELOG.md`, and the night (Monday to
Friday) decides what
they become. primvaria-contract is the exception: its tags hold only `contract/` changes,
are made by hand on the branch `contract` (see [primvaria-contract](#primvaria-contract))
and published by `release-contract.yml`.

## Channels

| Channel | Versions | Install | What it holds |
|---|---|---|---|
| Stable | `1.1.0`, `1.1.1` | `pip install primvaria` | a beta that stood 7 days without a new release or an open blocker |
| Beta | `1.1.0b1`, `1.1.0b2` | `pip install "primvaria>=0b0"` | main as it stood on the night it was released, then fixes only |
| Nightly | `1.1.0b1.post0.dev20270105` | `pip install --find-links https://github.com/drscaon/<repo>/releases/expanded_assets/nightly "<repo>>=0b0"` | main of the night before, built only; not checked beyond the commit checks |

`>=0b0` lets pip take a beta of that package alone. `--pre` would allow it for every
dependency, and bring the betas of SciPy or NumPy too.

The versions follow PEP 440 and sort as the channels mean: a nightly comes after the release
it builds on and before the next one. They also follow [Semantic
Versioning](https://semver.org/): what a major version promises to keep is in
[stability.md](stability.md).

## What a night does

The train runs on the nights after Monday to Friday, that is from Tuesday to Saturday
morning, not on Saturday and Sunday nights. Each generator's `nightly.yml` starts at 22:13 in
Paris (23:13 in summer); primvaria's at 00:43, after the generators have finished. GitHub
often starts scheduled runs hours late, so the evening start leaves the whole night for them
to finish. When a night is skipped, **Run workflow** on `nightly.yml` does the same run by
hand. The 7
days and the 1 day of the rules below are calendar days: a minor that reaches 7 days on a
weekend is released on the next night the train runs. `scripts/release_train.py plan` decides, from
`pyproject.toml`, `CHANGELOG.md` and the git history:

1. **No new commit** on main since the last night (the `nightly` tag; the train's own
   "Release" commits do not count), and no beta due to become stable: only the plan runs, a few seconds, and nothing else.
2. **No release** when *Unreleased* has Changed values or Removed entries: they break what
   1.0 promises, so they need [a new major version](#a-major-version), made by hand.
   Everything else on main waits with them, as nightly builds.
3. **A new minor beta** (1.1.0b1 to 1.2.0b1) when *Unreleased* has Added, Changed or
   Deprecated entries, once the current minor is 7 days old. Until then, a nightly build.
4. **The last number** (1.1.0b1 to 1.1.0b2, or 1.1.0 to 1.1.1) when *Unreleased* has only
   Fixed, Security or Documentation entries, once the last release is 1 day old.
5. **Stable** (1.1.0b2 to 1.1.0) when *Unreleased* is empty and the beta is 7 days old,
   unless an open issue carries the label `blocker`, or primvaria still requires a beta of a
   generator (pip would then install the generators' betas beside a stable primvaria).
6. Otherwise, with new commits: **a nightly build**, published on the rolling `nightly`
   GitHub release (the previous one is replaced).

A release first runs the repository's full checks (`ci.yml` with `full: true`: Linux and
Windows, every Python and every preset). If they fail, nothing is released and the night is red in the
Actions tab; the next night tries again. If they pass, the train opens a pull request
"Release X.Y.Z" with the version in `pyproject.toml` and the *Unreleased* entries moved
under it in `CHANGELOG.md`, and GitHub merges it once its required checks pass.
`tag-release.yml` then tags `vX.Y.Z`, and the repository's `release.yml` publishes the GitHub
release and the PyPI package, as before.

macOS is tested only for a new major version (X.0.0), once it is tagged and before it reaches
PyPI. GitHub often has no macOS machine free, and until 29 December 2026 every release waited for
one: Granulaire 0.10.0b2, tagged on 22 December, reached PyPI on the 24th. Isaac Lab follows the
same rule in primvaria's CI: every cable, every grain and a selection of the parts for a new major
version (`scripts/isaaclab_check.py`), the two examples of [its page](isaaclab.md) at any other
time. To run both at another time, run CI by hand on a branch whose name ends in `.0.0`.

GitHub cancels a job that no machine has taken after about 15 minutes, and the night or the release
then stops with nothing wrong in it. Each repository's `relaunch.yml` starts the stopped jobs again
when that is all that went wrong, up to 10 attempts in all, about two and a half hours. If a test
failed too, or if someone cancelled the run, it leaves it as it is. After the last attempt the run
stays red in the Actions tab, where **Re-run failed jobs** does the same by hand.

A fix merged while a feature waits for its 7 days waits with it: the train releases main
as it is, and keeps no separate branch per version.

## A major version

The train never raises the first number: a person decides it, as for 1.0.0. In the repository
concerned, on a branch `release/2.0.0b1` (an open pull request from a `release/` branch also
stops the train):

1. `python release_train.py prepare 2.0.0b1`, with primvaria's `scripts/release_train.py`,
   moves the *Unreleased* entries under the new version and writes it in `pyproject.toml`.
   Say in the section what changes for who compares results with 1.x.
2. Open a pull request named "Release 2.0.0b1". Once it is merged, `tag-release.yml` tags it and
   `release.yml` runs the full checks and publishes it, as for any other release. The train
   takes over from there.

primvaria requires its generators below their next major version (`granulaire>=1.0.0,<2`), so
it does not follow a generator to 2.0.0 by itself: raising that bound changes primvaria's own
assets, and is a major version of primvaria.

## Following the generators

primvaria follows its generators, and only to versions that worked with it. When a
generator's `release.yml` has published on PyPI, it sends primvaria the event
`generator-released`, which starts `follow.yml` at once, whatever the hour. That run installs
the generators' latest releases, exactly those versions from PyPI, rebuilds the Colab
notebooks and the site's facts with them, and runs primvaria's tests. Only if all of that
passes does it raise primvaria's minimum versions in `pyproject.toml`, in a pull request merged
at once, with a CHANGELOG entry. The pull request keeps the README, notebooks and site as they
are: those follow the generators' main branches, which `ci.yml` checks, so a part already on a
generator's main but not yet on PyPI stays listed. If it fails, main keeps the last versions that worked and the
run is red in the Actions tab. Primvaria's own night repeats the same step first, as a fallback
(it does nothing when primvaria already follows every latest release), and primvaria's
release of the change then follows its own rules.

## primvaria-contract

The contract lives in this repository, so a tag made on `main` carries every commit of
`main` since the previous contract tag, though only `contract/` is packaged. Its tags are
made on the branch `contract` instead, which receives only the commits that change
`contract/`:

1. Merge the change to `contract/` into `main` as usual (a pull request limited to
   `contract/`), then the version bump in `contract/pyproject.toml` and the changelog
   section, also limited to `contract/`.
2. Bring both commits onto `contract`:
   `git checkout contract && git cherry-pick <commit>... && git push origin contract`.
3. Tag the head of `contract`: `git tag contract-vX.Y.Z && git push origin contract-vX.Y.Z`.
   `release-contract.yml` checks that the tag matches `contract/pyproject.toml`, tests,
   publishes to PyPI and creates the GitHub release from `contract/CHANGELOG.md`.

Between two contract tags, GitHub then shows only the contract's commits. The branch starts
at `contract-v0.7.0b1` (15 December 2026), the last tag made on `main`.

## Stopping a night

- One release: open an issue with the label `blocker` (it stops a beta from becoming
  stable), or leave the *Unreleased* section empty of the entries that would release.
- Every night: disable the workflow "Nightly" in the repository's Actions tab.

GitHub disables scheduled workflows in a public repository after 60 days without activity;
the Actions tab then offers to enable them again.

## Setup (once per repository)

- **The token.** A fine-grained personal access token with access to the five repositories,
  permissions *Contents* and *Pull requests* in read and write, saved as the repository
  secret `RELEASE_TOKEN` in each of them. Pull requests, merges and tags made with the
  workflows' own token start no other workflow, so the release pull request would never get
  its checks and its tag would never start `release.yml`. The generators also send
  primvaria's `generator-released` event with it (Contents write on primvaria).
- **Auto-merge.** Settings, General, *Allow auto-merge*: the release pull request is merged
  as soon as its required checks pass.
- **PyPI.** Unchanged: `release.yml` publishes through PyPI's trusted publishing, from the
  tag `tag-release.yml` pushes.

The decisions are tested in `tests/test_release_train.py`. The workflow that does each
step, for the five repositories, is `.github/workflows/release-train.yml`.
