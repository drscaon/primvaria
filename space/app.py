"""Primvaria on Hugging Face: generate an OpenUSD asset of the four generators in the browser, or ask
for one as an MCP tool.

People pick a generator, an asset (a preset, or a part of Quincaillerie's catalogue), how many
variations, a seed and the generator's own options; they see the result in 3D and download the
pack (OpenUSD, with its engine layers, tables and, on request, the .usdz package and the SimReady
export). Agents call the same thing as two tools: ``describe_generator`` and ``generate_asset``.

Runs on Hugging Face's free CPU: the number of variations is bounded per generator
(``LIMITS`` in primvaria.generate, given by ``describe``) and one request runs at a time.
SimReady exports made here carry the author "Primvaria (generated)" and the licence CC-BY-4.0,
the licence of what this Space generates.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import gradio as gr

import primvaria
from primvaria.generate import quincaillerie_preset
from primvaria.preview import to_glb

GENERATORS = ["filaire", "quincaillerie", "granulaire", "maillage"]
AUTHOR, LICENSE = "Primvaria (generated)", "CC-BY-4.0"
# options this page sets itself: the output formats, and SimReady's author and licence
FIXED = {"usdz", "simready", "author", "license"}
# columns shown of the table of what was drawn (the download has them all)
SHOWN = ("name", "preset", "classes")
DESCRIBED = {g: primvaria.describe(g) for g in GENERATORS}


def _options(generator: str, given: dict) -> dict:
    """The options worth passing: known, not set by the page, and other than their default."""
    described = DESCRIBED[generator]["options"]
    kept = {}
    for name, value in given.items():
        option = described.get(name)
        if option is None or name in FIXED:
            raise gr.Error(f"{generator} has no option {name!r}; it has: {', '.join(sorted(described))}")
        default = option["default"]
        if isinstance(default, (list, tuple)):
            default = ",".join(map(str, default))
        if value in (None, "") or value == default:
            continue
        kept[name] = value
    return kept


def _run(generator: str, preset: str, seed: int, count: int, given: dict, usdz: bool, simready: bool):
    """Generate, then the preview, the download and the table."""
    described = DESCRIBED[generator]
    if preset not in described["presets"] and not (
        generator == "quincaillerie" and _known_length(preset, described["lengths"])
    ):
        raise gr.Error(f"{preset!r} is not an asset of {generator}")
    limit = described["count"]["max"]
    count = int(max(1, min(int(count), limit)))
    seed = int(max(0, min(int(seed), 2**31 - 1)))
    if simready and generator == "maillage":
        raise gr.Error("SimReady's profiles are for rigid props; a Maillage cloth is a deformable body")
    opts = _options(generator, given)
    if usdz:
        opts["usdz"] = True
    if simready:
        opts.update(simready=True, author=AUTHOR, license=LICENSE)
    work = Path(tempfile.mkdtemp(prefix="primvaria-"))
    try:
        result = primvaria.generate(generator, preset, seed=seed, out=work / "out", count=count, **opts)
    except (RuntimeError, TypeError, ValueError) as e:
        shutil.rmtree(work, ignore_errors=True)
        raise gr.Error(str(e)) from None
    glb = to_glb(result.files, work / f"{preset}.glb")
    archive = shutil.make_archive(str(work / f"{generator}_{preset}_seed{seed}"), "zip", result.folder)
    rows = [[row.get(c, "") for c in SHOWN] for row in result.instances]
    note = (
        f"**{generator} {described['version']}**, {preset}, seed {seed}: {len(result.instances)} assets "
        f"in {len(result.files)} OpenUSD files"
        + (" with the .usdz package" if usdz else "")
        + (", each rigid asset also exported for SimReady (Robotics-Prop)" if simready else "")
        + f". Licence of what is generated here: {LICENSE}."
    )
    return result, glb, archive, rows, note


def _known_length(name: str, lengths: dict) -> bool:
    """A threaded part of Quincaillerie at a standard length other than its catalogue's."""
    try:
        _, _, length = quincaillerie_preset(name)
    except ValueError:
        return False
    return length is not None and length in lengths.get(name.split("x")[0], [])


# --- the tools agents call (MCP): plain types, docstrings per argument ---


def describe_generator(generator: str) -> dict:
    """What a Primvaria generator offers: its assets (presets), how many variations one request may
    ask for, and each option with its type, default and choices.

    Args:
        generator: one of filaire (cables and connectors), quincaillerie (screws, nuts, washers,
            battery cells and holders), granulaire (grains: sand, gravel, rice...), maillage (cloth).
    """
    if generator not in DESCRIBED:
        raise gr.Error(f"unknown generator {generator!r}; known: {', '.join(GENERATORS)}")
    return DESCRIBED[generator]


def generate_asset(
    generator: str,
    preset: str,
    seed: int = 0,
    count: int = 1,
    options: str = "{}",
    usdz: bool = False,
    simready: bool = False,
) -> tuple[str, dict]:
    """Generate simulation-ready OpenUSD assets with physics (UsdPhysics), with the values drawn
    and measured for each. Returns a zip of the pack and a summary with one row per asset.

    Args:
        generator: filaire, quincaillerie, granulaire or maillage (see describe_generator).
        preset: an asset of that generator, from describe_generator's presets (e.g. usb_c,
            ISO4762_M8x30, rice, napkin).
        seed: the random seed; the same seed and options give the same assets.
        count: number of distinct variations, at most describe_generator's count.max.
        options: the generator's other options as a JSON object, e.g. {"finish": "black_oxide"}.
        usdz: also write the pack as one .usdz package.
        simready: also export each rigid asset in NVIDIA's SimReady layout (not maillage).
    """
    try:
        given = json.loads(options or "{}")
    except json.JSONDecodeError as e:
        raise gr.Error(f"options is not JSON: {e}") from None
    if not isinstance(given, dict):
        raise gr.Error("options must be a JSON object")
    result, _, archive, _, note = _run(generator, preset, seed, count, given, usdz, simready)
    return archive, {"summary": note, "instances": result.instances}


# --- the page ---


def _option_component(name: str, option: dict):
    label, info = name.replace("_", " "), (option["help"] or "")[:200]
    default = option["default"]
    if option["type"] == "bool":
        return gr.Checkbox(value=bool(default), label=label, info=info)
    if option["type"] == "choice":
        choices = [str(c) for c in option["choices"]]
        value = str(default) if default is not None and str(default) in choices else None
        return gr.Dropdown(choices=choices, value=value, label=label, info=info)
    if option["type"] in ("int", "float"):
        return gr.Number(
            value=default, label=label, info=info, precision=0 if option["type"] == "int" else None
        )
    if isinstance(default, (list, tuple)):
        default = ",".join(map(str, default))
    return gr.Textbox(value=default or "", label=label, info=info)


def _on_generator(generator: str):
    d = DESCRIBED[generator]
    count = d["count"]
    return (
        gr.Dropdown(choices=d["presets"], value=d["presets"][0]),
        gr.Slider(minimum=1, maximum=count["max"], value=min(count["default"] or 1, count["max"]), step=1),
        gr.Checkbox(value=False, interactive=generator != "maillage"),
    )


with gr.Blocks(title="Primvaria", delete_cache=(3600, 3600)) as demo:
    gr.Markdown(
        "# Primvaria\nSimulation-ready OpenUSD assets with physics and recorded variation: cables, "
        "fasteners and battery cells, grains, cloth. Pick an asset, generate variations, look at them, "
        "download the pack. [primvaria.com](https://primvaria.com) · "
        "[GitHub](https://github.com/drscaon/primvaria)"
    )
    with gr.Tab("Generate"):
        with gr.Row():
            with gr.Column(scale=1):
                generator = gr.Dropdown(GENERATORS, value=GENERATORS[0], label="Generator")
                first = DESCRIBED[GENERATORS[0]]
                preset = gr.Dropdown(
                    first["presets"], value=first["presets"][0], label="Asset", filterable=True
                )
                count = gr.Slider(1, first["count"]["max"], value=1, step=1, label="Variations")
                seed = gr.Number(value=0, precision=0, label="Seed")
                usdz = gr.Checkbox(label="Also a .usdz package")
                simready = gr.Checkbox(label="SimReady export (Isaac Sim, Robotics-Prop)")

                @gr.render(inputs=generator)
                def options_form(name: str):
                    described = {k: v for k, v in DESCRIBED[name]["options"].items() if k not in FIXED}
                    with gr.Accordion(f"Options of {name}", open=False):
                        components = [_option_component(k, v) for k, v in described.items()]
                    button = gr.Button("Generate", variant="primary")

                    def run(gen, pre, sd, cnt, uz, sr, *values):
                        given = dict(zip(described, values, strict=True))
                        _, glb, archive, rows, note = _run(gen, pre, sd, cnt, given, uz, sr)
                        return glb, archive, rows, note

                    button.click(
                        run,
                        [generator, preset, seed, count, usdz, simready, *components],
                        [view, download, table, summary],
                        api_visibility="private",
                    )

            with gr.Column(scale=2):
                view = gr.Model3D(label="Preview", clear_color=(0.95, 0.95, 0.95, 1.0), height=480)
                summary = gr.Markdown()
                download = gr.File(label="The pack (zip)")
                table = gr.Dataframe(headers=list(SHOWN), label="What was drawn", wrap=True)
        generator.change(_on_generator, generator, [preset, count, simready], api_visibility="private")

    with gr.Tab("For agents (MCP)"):
        gr.Markdown(
            "The same generators as MCP tools: `describe_generator` then `generate_asset`. "
            "MCP endpoint: this Space's URL + `/gradio_api/mcp/`."
        )
        with gr.Row():
            a_gen = gr.Dropdown(GENERATORS, value="filaire", label="generator")
            a_preset = gr.Textbox(value="usb_c", label="preset")
            a_seed = gr.Number(value=0, precision=0, label="seed")
            a_count = gr.Number(value=1, precision=0, label="count")
        a_options = gr.Textbox(value="{}", label="options (JSON)")
        with gr.Row():
            a_usdz = gr.Checkbox(label="usdz")
            a_simready = gr.Checkbox(label="simready")
        a_button = gr.Button("generate_asset")
        a_file, a_out = gr.File(label="pack"), gr.JSON(label="summary")
        a_button.click(
            generate_asset,
            [a_gen, a_preset, a_seed, a_count, a_options, a_usdz, a_simready],
            [a_file, a_out],
            api_name="generate_asset",
        )
        d_button = gr.Button("describe_generator")
        d_out = gr.JSON(label="description")
        d_button.click(describe_generator, a_gen, d_out, api_name="describe_generator")

demo.queue(default_concurrency_limit=1, max_size=16)

if __name__ == "__main__":
    demo.launch(mcp_server=True)
