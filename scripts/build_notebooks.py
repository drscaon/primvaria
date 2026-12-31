"""The "try it" notebook, for Google Colab: one cell that installs Primvaria and opens its panel.

There is one notebook, at five addresses. ``try_primvaria.ipynb`` is the one; ``try_filaire.ipynb`` and
its three sisters are the same page, opened on that generator's group: posts, READMEs and pages on
PyPI link to them. The menus are primvaria.notebook's, filled from the installed generators, so a new
preset needs no new notebook. ``--check`` fails when the notebooks in the repository are not what this
would write (CI)::

    python scripts/build_notebooks.py           # writes notebooks/*.ipynb
    python scripts/build_notebooks.py --check
    python scripts/build_notebooks.py --ref my-branch   # they install that branch: to try it in Colab
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks"
REPO = "drscaon/primvaria"
# the group each address opens on, and its title
NOTEBOOKS = {
    "primvaria": ("filaire", "Try Primvaria"),
    "filaire": ("filaire", "Try Filaire: cables and connectors"),
    "quincaillerie": ("quincaillerie", "Try Quincaillerie: screws, pins, pegs and batteries"),
    "granulaire": ("granulaire", "Try Granulaire: grains"),
    "maillage": ("maillage", "Try Maillage: cloth"),
}


def _md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def _code(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {"cellView": "form"},
        "outputs": [],
        "source": text.strip("\n").splitlines(keepends=True),
    }


def notebook(name: str, ref: str | None = None) -> dict:
    group, title = NOTEBOOKS[name]
    source = f"primvaria @ git+https://github.com/{REPO}" + (f"@{ref}" if ref else "")
    cells = [
        _md(f"""
# {title}

[Primvaria](https://primvaria.com) generates OpenUSD assets with physics for robot simulation: cables
and connectors, screws and batteries, grains, cloth. Every instance is different, and every value drawn
or measured is recorded.

**Press ▶ below.** Primvaria installs in about 15 seconds, then a panel opens: choose a group, a family
and an asset, press *Generate*, look, download. It runs on Colab's free CPU, with nothing to install on
your machine. What you generate is yours; the code is MIT ([GitHub](https://github.com/{REPO})).
"""),
        _code(f"""
# @title ▶ Install Primvaria and open the panel
!pip install -q "{source}"
from primvaria.notebook import panel
app = panel("{group}")
"""),
        _md(f"""
## Further

Under each result, the panel shows the same request in Python and as a command, to run on your machine:

```bash
pip install "{source}"
```

In a new cell here, `app.result` is the last pack: `app.result.files`, the OpenUSD files;
`app.result.instances`, one row per asset with what was drawn and measured. Everything a generator
offers: `primvaria.describe("{group}")`. Documentation: [primvaria.com/docs](https://primvaria.com/docs/).
"""),
    ]
    return {
        "cells": cells,
        "metadata": {
            "colab": {"name": f"try_{name}.ipynb", "provenance": []},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }


def build(ref: str | None = None) -> dict[Path, str]:
    return {
        OUT / f"try_{name}.ipynb": json.dumps(notebook(name, ref), indent=1, ensure_ascii=False) + "\n"
        for name in NOTEBOOKS
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the notebooks are not up to date")
    parser.add_argument("--ref", help="the branch or commit they install (default: the main branch)")
    args = parser.parse_args(argv)
    stale = []
    for path, text in build(args.ref).items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(path.name)
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print("wrote", path.relative_to(ROOT))
    if stale:
        print("not up to date (run scripts/build_notebooks.py):", ", ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
