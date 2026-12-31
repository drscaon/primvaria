"""Runs the examples of the pages: what a visitor copies must work, in the order of the page.

    python scripts/run_examples.py README.md docs/*.md          # the quick lines
    python scripts/run_examples.py --slow README.md docs/*.md   # and those that say they take minutes
    python scripts/run_examples.py --list README.md             # what would run, and what would not

Each page runs in a folder of its own, empty at first, so a page must hold every step it needs. Its
``bash`` blocks run line by line and its ``python`` blocks whole; in an HTML page, its ``<pre>`` blocks,
as bash. Every line runs, even after one that fails; the exit code is 1 if any did. ``--jobs`` runs
several pages side by side.

What does not run:

* what installs or sets up a clone (pip, git, python -m venv, pytest...): the packages to test are
  installed already. Their extras must exist (``pip install "maillage[render]"``);
* a block after the comment ``<!-- not run: REASON -->``, which readers do not see;
* without ``--slow``, a line whose own comment says how long it takes: ``# about 4 minutes``. A line that
  takes more than two minutes without saying so gets a warning: whoever copies it should know. It is no
  failure, as one of GitHub's machines can take three times as long as another.

``--replace OLD=NEW`` runs a line with other words than the page's: a program of another environment, a
file of this checkout instead of the one on GitHub. ``--python`` runs the python blocks elsewhere.
"""

from __future__ import annotations

import argparse
import html
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

SUITE = ("primvaria", "primvaria-contract", "granulaire", "maillage", "filaire", "quincaillerie")
SETUP = re.compile(
    r"(uv )?pip3? (install|download)|python3? -m (venv|pip)|source |git |cd |pytest|ruff |"
    r"PRIMVARIA_GOLDEN_UPDATE"
)
NOT_RUN = re.compile(r"<!--\s*not run:\s*((?:(?!-->).)+?)\s*-->\s*$", re.S)
MINUTES = re.compile(r"\s#.*\b(about (?:an hour|half an hour|an? minute|[\d.]+ minutes))")
PATIENCE = 120  # s: a line that takes longer should say so
TIMEOUT = 3600  # s


@dataclass
class Example:
    page: Path
    line: int  # of the page
    kind: str  # "bash" or "python"
    text: str
    skip: str = ""  # why it does not run
    slow: str = ""  # how long it says it takes


def blocks(page: Path):
    """The code blocks of a page: (line of the first line of code, language, code, text before)."""
    text = page.read_text(encoding="utf-8")
    if page.suffix == ".html":
        for m in re.finditer(r"<pre>(.*?)</pre>", text, re.S):
            yield text.count("\n", 0, m.start(1)) + 1, "bash", html.unescape(m[1]), text[: m.start()]
        return
    for m in re.finditer(r"^([ \t]*)```(\w*)\n(.*?)^\1```", text, re.S | re.M):
        yield text.count("\n", 0, m.start(3)) + 1, m[2], textwrap.dedent(m[3]), text[: m.start()]


def commands(code: str):
    """The commands of a bash block: (offset of its line, the whole line, comment included)."""
    lines = code.split("\n")
    i = 0
    while i < len(lines):
        first, line = i, lines[i]
        while line.rstrip().endswith("\\") and i + 1 < len(lines):
            i += 1
            line = line.rstrip()[:-1].rstrip() + " " + lines[i].strip()
        i += 1
        if line.strip() and not line.strip().startswith("#"):
            yield first, line.strip()


def examples(page: Path) -> list[Example]:
    """What a page shows, in its order: each command of its bash blocks, each python block."""
    out = []
    for line, language, code, before in blocks(page):
        marked = NOT_RUN.search(before)
        reason = " ".join(marked[1].split()) if marked else ""
        if language == "python":
            out.append(Example(page, line, "python", code, reason))
        elif language == "bash":
            for offset, command in commands(code):
                skip = reason or ("sets up" if SETUP.match(command) else "")
                slow = MINUTES.search(command)
                out.append(Example(page, line + offset, "bash", command, skip, slow[1] if slow else ""))
    return out


def unknown_extras(command: str) -> list[str]:
    """The extras a ``pip install`` line asks of the suite's packages that those do not have."""
    problems = []
    for name, extras in re.findall(r"([\w-]+)\[([\w, -]+)\]", command):
        if name in SUITE:
            known = metadata.metadata(name).get_all("Provides-Extra") or []
            wanted = [e.strip() for e in extras.split(",")]
            problems += [f"{name} has no extra {e!r}" for e in wanted if e not in known]
    return problems


def run(example: Example, folder: Path, args) -> tuple[int, float, str]:
    """(exit code, seconds, what it printed) of one example."""
    text = example.text
    for pair in args.replace:
        text = text.replace(*pair.split("=", 1))
    if example.kind == "python":
        script = folder / ".example.py"
        script.write_text(text, encoding="utf-8")
        command = [args.python, script.name]
    else:
        command = ["bash", "-c", text]
    env = {**os.environ, "MPLBACKEND": "Agg", "PYTHONUNBUFFERED": "1"}
    if args.jobs > 1:  # a core for each page: the threads of NumPy would wait for those of the others
        env |= {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    pipes = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
    start = time.time()
    try:
        done = subprocess.run(command, cwd=folder, env=env, timeout=TIMEOUT, **pipes)
        code, printed = done.returncode, done.stdout
    except subprocess.TimeoutExpired as e:
        code, printed = 124, e.stdout or b""
    return code, time.time() - start, printed.decode("utf-8", errors="replace")


def check(example: Example, folder: Path, args) -> tuple[str, str]:
    """What became of an example, and what to print under its line."""
    if example.skip == "sets up":
        problems = unknown_extras(example.text)
        return ("FAIL", "\n".join(problems)) if problems else ("--", "")
    if reason := example.skip or ("" if args.slow else example.slow):
        return "--", f"not run: {reason}"
    if args.list:
        return "--", "would run"
    code, seconds, printed = run(example, folder, args)
    if code != 0:
        end = printed.strip().split("\n")[-15:]
        return f"FAIL {seconds:6.1f} s", "\n".join([*end, f"exit code {code}"])
    note = ""
    if seconds > args.patience and not example.slow:
        note = "takes minutes: say so on its line, '# about N minutes'"
        if "GITHUB_ACTIONS" in os.environ:  # shown on the run's page, and beside the line in a pull request
            print(f"::warning file={example.page},line={example.line}::{note}", flush=True)
    return f"ok   {seconds:6.1f} s", note


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pages", nargs="+", type=Path)
    ap.add_argument("--slow", action="store_true", help="also run the lines that say they take minutes")
    ap.add_argument("--list", action="store_true", help="only say what would run, and what would not")
    ap.add_argument("--replace", action="append", default=[], metavar="OLD=NEW", help="run NEW for OLD")
    ap.add_argument("--python", default=sys.executable, metavar="PATH", help="for the python blocks")
    ap.add_argument("--patience", type=float, default=PATIENCE, metavar="S", help="(default: %(default)s s)")
    ap.add_argument("--jobs", type=int, default=1, metavar="N", help="pages run at a time (default: 1)")
    ap.add_argument("--work", type=Path, help="folder to work in, kept (default: a temporary one)")
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:

        def run_page(page: Path) -> list[str]:
            folder = (args.work or Path(tmp)).resolve() / re.sub(r"[^\w.-]+", "_", str(page).strip("./"))
            folder.mkdir(parents=True, exist_ok=True)
            results = []
            for example in examples(page):
                result, note = check(example, folder, args)
                results.append(result.split()[0])
                first, *rest = example.text.strip().split("\n")
                title = re.sub(r"\s+# .*", "", first)[:100] + (" ..." if rest else "")
                text = f"{result:14s} {page}:{example.line}  {title}\n" + textwrap.indent(note, " " * 15)
                print(text.rstrip("\n"), flush=True)  # at once: pages can run side by side
            return results

        with ThreadPoolExecutor(args.jobs) as pool:
            results = [result for page in pool.map(run_page, args.pages) for result in page]
    ok, failed, left = (results.count(what) for what in ("ok", "FAIL", "--"))
    print(f"{ok} examples work, {failed} fail, {left} not run")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
