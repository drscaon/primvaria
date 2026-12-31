"""scripts/run_examples.py: the pages' examples run as a visitor would run them."""

import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_examples", ROOT / "scripts" / "run_examples.py")
run_examples = importlib.util.module_from_spec(spec)
sys.modules["run_examples"] = run_examples  # its dataclass looks its module up
spec.loader.exec_module(run_examples)

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the examples are written for bash")

FENCE = "```"


def page(folder, text, name="page.md"):
    path = folder / name
    path.write_text(text.replace("~~~", FENCE), encoding="utf-8")
    return path


def test_the_lines_of_a_page_run_in_its_order_in_one_empty_folder(tmp_path, capsys):
    text = """
~~~bash
pip install primvaria            # installs: not run
echo one > made.txt              # a step
cat made.txt \\
    made.txt > "twice #2.txt"
~~~

~~~python
from pathlib import Path

assert sorted(p.name for p in Path().glob("*.txt")) == ["made.txt", "twice #2.txt"]
~~~
"""
    assert run_examples.main([str(page(tmp_path, text))]) == 0
    out = capsys.readouterr().out
    assert [int(n) for n in re.findall(r"page\.md:(\d+)", out)] == [3, 4, 5, 10]
    assert "3 examples work, 0 fail, 1 not run" in out


@pytest.mark.parametrize("jobs", ["1", "2"])
def test_a_page_that_needs_another_page_fails_and_the_rest_still_runs(tmp_path, capsys, jobs):
    a = page(tmp_path, "~~~bash\necho made > made.txt\n~~~\n", "a.md")
    b = page(tmp_path, "~~~bash\ncat made.txt\necho after\n~~~\n", "b.md")
    assert run_examples.main(["--jobs", jobs, str(a), str(b)]) == 1
    out = capsys.readouterr().out
    assert "2 examples work, 1 fail" in out
    assert re.search(r"^FAIL .*b\.md:2  cat made\.txt$", out, re.M) and "No such file" in out


def test_what_cannot_run_says_why(tmp_path, capsys):
    text = """
<!-- not run: needs a robot -->
~~~bash
false
~~~

- in a list

  <!-- not run: a fragment -->
  ~~~python
  prim.move()
  ~~~

~~~bash
true
~~~
"""
    assert run_examples.main([str(page(tmp_path, text))]) == 0
    out = capsys.readouterr().out
    assert "not run: needs a robot" in out and "not run: a fragment" in out
    assert "1 examples work, 0 fail, 2 not run" in out


def test_a_line_that_takes_minutes_says_so(tmp_path, capsys, monkeypatch):
    slow = page(tmp_path, "~~~bash\nsleep 0.3        # settles, about 2 minutes\n~~~\n")
    assert run_examples.main([str(slow)]) == 0
    assert "not run: about 2 minutes" in capsys.readouterr().out
    assert run_examples.main(["--slow", "--patience", "0.1", str(slow)]) == 0
    assert "1 examples work" in capsys.readouterr().out
    silent = page(tmp_path, "~~~bash\nsleep 0.3        # settles\n~~~\n")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert run_examples.main(["--patience", "0.1", str(silent)]) == 0  # a slow machine stops no release
    printed = capsys.readouterr().out
    assert "say so on its line" in printed and f"::warning file={silent},line=2::" in printed


def test_the_extras_of_an_install_line_exist(tmp_path, capsys):
    text = '~~~bash\npip install "primvaria[all]"\npip install "primvaria[everything, sim]"\n~~~\n'
    assert run_examples.main([str(page(tmp_path, text))]) == 1
    assert "primvaria has no extra 'everything'" in capsys.readouterr().out


def test_words_of_a_line_can_be_replaced_and_an_html_page_read(tmp_path, capsys):
    text = (
        '<pre>elsewhere &gt; "out.txt"\ngrep -q here out.txt</pre>\n<!-- not run: ours -->\n<pre>no</pre>\n'
    )
    html = page(tmp_path, text, "page.html")
    assert run_examples.main([str(html), "--replace", "elsewhere=echo here"]) == 0
    assert "2 examples work, 0 fail, 1 not run" in capsys.readouterr().out


def test_every_page_with_examples_runs_in_ci():
    """A new page with a command is given to a job of ci.yml, or marks why it does not run."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    pages = [
        *ROOT.glob("*.md"),
        *ROOT.glob("docs/**/*.md"),
        *ROOT.glob("*/README.md"),
        *ROOT.glob("site/pages/*.html"),
    ]
    assert ROOT / "docs" / "usage.md" in pages and ROOT / "contract" / "README.md" in pages
    for path in pages:
        name = path.relative_to(ROOT).as_posix()
        if any(not e.skip for e in run_examples.examples(path)):
            assert re.search(rf"(?<![\w/]){re.escape(name)}(?![\w/])", ci), f"{name} runs in no job of ci.yml"
