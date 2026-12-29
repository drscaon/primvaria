"""The "try it" notebooks, for Google Colab: one for the suite and one per generator.

Each is the same four cells (install, choose and generate, look, download), with a Colab form whose
asset list is every preset the four generators offer, read from ``primvaria.describe`` when this
runs; the per-generator notebooks only start on one of that generator's assets. Run it after the
presets change; ``--check`` fails when the notebooks in the repository are not what it would write
(CI)::

    python scripts/build_notebooks.py           # writes notebooks/*.ipynb
    python scripts/build_notebooks.py --check
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import primvaria

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks"
REPO = "drscaon/primvaria"
INSTALL = "primvaria"  # the last stable release, as the README says; the menu follows the repository
GENERATORS = ["filaire", "quincaillerie", "granulaire", "maillage"]
START = {
    None: "filaire · usb_c",
    "filaire": "filaire · usb_c",
    "quincaillerie": "quincaillerie · ISO4762_M8x30",
    "granulaire": "granulaire · rice",
    "maillage": "maillage · napkin",
}
TITLE = {
    None: "Try Primvaria",
    "filaire": "Try Filaire: cables and connectors",
    "quincaillerie": "Try Quincaillerie: ISO fasteners, dowel pins, NIST pegs, battery cells and holders",
    "granulaire": "Try Granulaire: grains",
    "maillage": "Try Maillage: cloth",
}


def colab_link(name: str) -> str:
    return f"https://colab.research.google.com/github/{REPO}/blob/main/notebooks/{name}"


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


def notebook(generator: str | None, described: dict) -> dict:
    assets = [f"{g} · {p}" for g in GENERATORS for p in described[g]["presets"]]
    limits = {g: described[g]["count"]["max"] for g in GENERATORS}
    finishes = ["(default)", *described["quincaillerie"]["options"]["finish"]["choices"]]
    start = START[generator]
    cells = [
        _md(f"""
# {TITLE[generator]}

[Primvaria](https://primvaria.com) generates simulation-ready OpenUSD assets with physics
(UsdPhysics) and records what varies: cables and connectors (Filaire), ISO fasteners, dowel pins, NIST
task board pegs and battery cells (Quincaillerie), grains (Granulaire), cloth (Maillage). Run the cells in order (▶ on each, or
*Runtime → Run all*): pick an asset, generate variations, look at them, download the pack.

Runs on Colab's free CPU, nothing to install on your machine. What you generate is yours; the code is
MIT ([GitHub](https://github.com/{REPO})).
"""),
        _code(f"""
# @title 1. Install Primvaria (about 15 s)
!pip install -q {INSTALL}
import primvaria
print("Primvaria", primvaria.__version__, "with", ", ".join(m.name for m in primvaria.MEMBERS))
"""),
        _code(f"""
# @title 2. Choose an asset and generate
# @markdown **Asset**: generator · preset (Quincaillerie: its catalogue; a screw or a dowel pin also takes another standard length, e.g. ISO4762_M8x40 or ISO8734_6x30, and a pin's block another hole class, e.g. PinBlock_6H7, in *more options* as {{"preset": "ISO4762_M8x40"}}).
asset = {json.dumps(start)}  # @param {json.dumps(assets)}
variations = 2  # @param {{type:"slider", min:1, max:50, step:1}}
seed = 0  # @param {{type:"integer"}}
# @markdown **Finish** (Quincaillerie only):
finish = "(default)"  # @param {json.dumps(finishes)}
usdz = False  # @param {{type:"boolean"}}
# @markdown **MuJoCo model** (MJCF) beside each file; Granulaire's sands and regoliths need a scale, e.g. 50 (lengths and gravity x scale, the same motion in time):
mjcf = False  # @param {{type:"boolean"}}
mjcf_scale = 1  # @param {{type:"number"}}
# @markdown **SimReady export** (Isaac Sim's asset check; not for cloth) needs an author and a licence, written in each asset's metadata:
simready = False  # @param {{type:"boolean"}}
author = ""  # @param {{type:"string"}}
license = "CC-BY-4.0"  # @param {{type:"string"}}
# @markdown **More options**, as JSON: the generator's own (`primvaria.describe("filaire")["options"]`), e.g. {{"layout": "coil"}}.
more_options = "{{}}"  # @param {{type:"string"}}

import json, shutil
from pathlib import Path

LIMITS = {json.dumps(limits)}
generator, preset = asset.split(" · ")
if preset not in primvaria.describe(generator)["presets"]:
    raise SystemExit(f"{{preset}} is not in the release installed above: it comes with {{generator}}'s next one.")
options = json.loads(more_options or "{{}}")
preset = options.pop("preset", preset)
if finish != "(default)" and generator == "quincaillerie":
    options["finish"] = finish
if usdz:
    options["usdz"] = True
if simready:
    if generator == "maillage":
        raise SystemExit("SimReady's profiles are for rigid props; a Maillage cloth is a deformable body.")
    if not author.strip():
        raise SystemExit("The SimReady export needs your name as author (the field above).")
    options.update(simready=True, author=author.strip(), license=license.strip())
count = min(variations, LIMITS[generator])
if count < variations:
    print(f"{{generator}}: {{count}} variations at most in this notebook (install Primvaria for more)")
out = Path("/content/primvaria_out") if Path("/content").exists() else Path("primvaria_out")
shutil.rmtree(out, ignore_errors=True)
result = primvaria.generate(generator, preset, seed=seed, out=out, count=count, **options)
print(f"{{len(result.instances)}} assets in {{len(result.files)}} OpenUSD files, in {{result.folder}}")
if mjcf:
    from primvaria.cli import ENGINE_LAYERS
    from primvaria.mjcf import ExportError, export
    for f in result.files:
        if Path(f).stem.endswith(ENGINE_LAYERS) or "materials" in Path(f).parts:
            continue
        try:
            print("MuJoCo model:", export(f, scale=mjcf_scale).name)
        except ExportError as e:
            print(f"{{Path(f).name}}: {{e}}")
"""),
        _code("""
# @title 3. Look at them
import base64
from IPython.display import HTML, display
from primvaria.preview import to_glb, to_png

previews = out / "preview"  # beside the pack, not in it: the download is the pack alone
previews.mkdir(exist_ok=True)
shown = [row for row in result.instances if row.get("prim") and row.get("file")][:8]
images = []
for row in shown:
    png = to_png(result.folder / row["file"], row["prim"], previews / f"{row['name']}.png")
    data = base64.b64encode(png.read_bytes()).decode()
    images.append(
        f'<figure style="margin:4px;text-align:center"><img src="data:image/png;base64,{data}" width="200">'
        f'<figcaption style="font:12px sans-serif">{row["name"]}</figcaption></figure>'
    )
display(HTML('<div style="display:flex;flex-wrap:wrap">' + "".join(images) + "</div>"))

try:
    import pandas as pd
    columns = [c for c in result.instances[0] if c.startswith(("variation:", "measured:"))]
    display(pd.DataFrame(result.instances)[["name", *columns]])
except Exception:
    for row in result.instances:
        print(row)

# the whole pack in 3D (drag to turn); if it stays blank, the images above are the preview
glb = to_glb(result.files, previews / "pack.glb")
if glb and glb.stat().st_size < 12_000_000:
    data = base64.b64encode(glb.read_bytes()).decode()
    display(HTML(
        '<script type="module" src="https://unpkg.com/@google/model-viewer/dist/model-viewer.min.js"></script>'
        f'<model-viewer src="data:model/gltf-binary;base64,{data}" camera-controls auto-rotate '
        'style="width:100%;height:420px;background:#f2f2f2"></model-viewer>'
    ))
"""),
        _code("""
# @title 4. Download the pack
archive = shutil.make_archive(str(out / f"{generator}_{preset}_seed{seed}"), "zip", result.folder)
try:
    from google.colab import files
    files.download(archive)
except ImportError:
    print("written to", archive)
"""),
        _md(f"""
## On your machine

```bash
pip install {INSTALL}
```

```python
import primvaria
result = primvaria.generate("filaire", "usb_c", seed=0, count=6)   # no limit on count
primvaria.describe("quincaillerie")                                # assets and options
```

Each generator also has its own command line (`filaire generate --preset usb_c`). Documentation:
[primvaria.com](https://primvaria.com).
"""),
    ]
    return {
        "cells": cells,
        "metadata": {
            "colab": {"name": f"try_{generator or 'primvaria'}.ipynb", "provenance": []},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }


def build() -> dict[Path, str]:
    described = {g: primvaria.describe(g) for g in GENERATORS}
    return {
        OUT / f"try_{g or 'primvaria'}.ipynb": json.dumps(
            notebook(g, described), indent=1, ensure_ascii=False
        )
        + "\n"
        for g in (None, *GENERATORS)
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the notebooks are not up to date")
    args = parser.parse_args(argv)
    stale = []
    for path, text in build().items():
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
