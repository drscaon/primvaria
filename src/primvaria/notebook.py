"""A panel to generate assets from a notebook (Colab, Jupyter): menus instead of code.

    from primvaria.notebook import panel
    app = panel()        # or panel("granulaire"), to start on the grains

Choose a group, a family, an asset. Each menu lists only what goes with the one above it, and the
options are those of the chosen asset: a finish for a screw, a fabric for a towel. *Generate* draws
the variations and shows them in 3D with the values drawn and measured for each; *Download* gives the
pack; under them, the same request in Python and as a command. ``app.result`` is what
``primvaria.generate`` returned. Everything comes from ``primvaria.describe``, so the menus are those
of the installed generators. Needs ipywidgets, which Colab has.
"""

from __future__ import annotations

import base64
import html
import importlib
import json
import math
import shlex
import shutil
import time
from pathlib import Path

from .generate import arguments, describe, generate, quincaillerie_preset

__all__ = ["Panel", "panel"]

GROUPS = {
    "filaire": "Cables and connectors (Filaire)",
    "quincaillerie": "Screws, pins, pegs, batteries (Quincaillerie)",
    "granulaire": "Grains (Granulaire)",
    "maillage": "Cloth (Maillage)",
}
# what each group opens on, and with how many variations
FIRST = {
    "filaire": ("usb_c", 3),
    "quincaillerie": ("ISO4762_M8x30", 3),
    "granulaire": ("rice", 20),
    "maillage": ("napkin", 3),
}
CABLE_LENGTHS = (0.3, 0.5, 1.0, 2.0, 3.0)  # m
FINISHED = ("screw", "bolt", "cap_screw", "nut", "washer", "pin", "pin_block", "peg", "peg_hole")
WITH_DEFECTS = ("screw", "bolt", "cap_screw", "nut", "washer", "cell")
# what comes with a Quincaillerie part when asked: what it fits
FITS = {
    "screw": ("nut,washer", "With its nut and washer"),
    "bolt": ("nut,washer", "With its nut and washer"),
    "cap_screw": ("nut,washer", "With its nut and washer"),
    "nut": ("screw", "With its screw"),
    "washer": ("screw,nut", "With its screw and nut"),
    "pin": ("pin_block", "With the block it goes into"),
    "pin_block": ("pin", "With its pin"),
    "peg": ("peg_hole", "With its hole"),
    "peg_hole": ("peg", "With its peg"),
    "cell": ("holder", "With its holder"),
    "holder": ("cell", "With its cell"),
}
# "" stands for None, the generator's own choice, in a menu: ipywidgets shows an empty menu for None
OWN = ""
# aspects that a menu of the panel already holds or draws
IN_A_MENU = {"filaire": {"length", "layout"}, "quincaillerie": {"defect"}, "maillage": {"fabric"}}
SHOWN = 8  # assets in the table
SMALL_GRAIN, MJCF_SCALE = 1e-3, 50  # m: under it MuJoCo needs scaled units (docs/mjcf.md)
LARGEST_VIEW = 12_000_000  # bytes of GLB sent to the browser
VIEWER = "https://unpkg.com/@google/model-viewer@4.4.0/dist/model-viewer.min.js"


def _shortest_coil(preset: str) -> float:
    """The length in m from which a cable can lie coiled: infinite for a wide flat one."""
    filaire = importlib.import_module("filaire")
    if hasattr(filaire.generator, "shortest_coil"):
        return filaire.generator.shortest_coil(preset)
    coils = getattr(filaire.generator, "coils", lambda profile: True)  # Filaire before 0.12.0b5
    return 1.0 if coils(filaire.PRESETS[preset]["profile"]) else math.inf


def panel(start: str = "filaire") -> Panel:
    """Show the panel, opened on a group ("filaire", "quincaillerie", "granulaire" or "maillage"),
    and generate a first pack of it."""
    from IPython.display import display

    app = Panel(start)
    display(app.box)
    app.generate()
    return app


class Panel:
    """The panel's widgets and what they do; ``box`` holds them all."""

    def __init__(self, start: str = "filaire", out: str | Path | None = None):
        try:
            import ipywidgets
        except ImportError as e:
            raise ImportError('the panel needs ipywidgets: pip install "primvaria[notebook]"') from e
        if start not in GROUPS:
            raise ValueError(f"unknown group {start!r}; expected one of {', '.join(GROUPS)}")
        self.w = w = ipywidgets
        colab = Path("/content")
        self.out = Path(out or (colab if colab.is_dir() else ".")) / "primvaria_out"
        self.result = None
        self.described = {}
        self._fields = {}  # {generator: its option widgets}
        self._filling = False

        self.group = self._menu("Group", [(name, key) for key, name in GROUPS.items()], start)
        self.family = self._menu("Family", [])
        self.asset = self._menu("Asset", [])
        self.count = w.IntSlider(description="Variations", min=1, max=1, **self._look())
        self.seed = w.BoundedIntText(description="Seed", min=0, max=2**31 - 1, value=0, **self._look())
        self.usdz = self._box("One .usdz package of the pack")
        self.mjcf = self._box("MuJoCo model (MJCF) of each file")
        self.simready = self._box("SimReady export (Isaac Sim's asset check)")
        self.author = w.Text(description="Author", placeholder="written in each asset", **self._look())
        self.license = w.Text(description="Licence", placeholder="yours to choose", **self._look())

        self.note = w.HTML()  # under the options: what the menus leave out, and why
        self.options, self.varies, self.formats = w.VBox(), w.VBox(), w.VBox()
        more = w.Accordion([self.options, self.varies, self.formats], selected_index=None)
        for i, title in enumerate(("Options", "What varies", "Formats")):
            more.set_title(i, title)
        self.run = w.Button(description="Generate", button_style="primary", icon="play")
        self.again = w.Button(description="Another draw", icon="refresh", tooltip="the next seed")
        self.save = w.Button(description="Download", icon="download", disabled=True)
        self.says, self.view = w.HTML(), w.HTML()
        self.box = w.VBox(
            [
                w.VBox(
                    [
                        *(self.group, self.family, self.asset, self.count, self.seed, more),
                        w.HBox([self.run, self.again, self.save], layout=w.Layout(flex_flow="row wrap")),
                        self.says,
                    ],
                    layout=w.Layout(max_width="560px", padding="4px"),
                ),
                self.view,
            ]
        )
        for menu in (self.group, self.family, self.asset, self.simready):
            menu.observe(self._chosen, "value")
        self.run.on_click(lambda _: self.generate())
        self.again.on_click(lambda _: self.draw_again())
        self.save.on_click(lambda _: self.download())
        self._fill(self.group)

    # --- the widgets

    def _look(self) -> dict:
        return {
            "style": {"description_width": "90px"},
            "layout": self.w.Layout(width="auto", max_width="520px"),
        }

    def _menu(self, name: str, choices: list, value=None):
        menu = self.w.Dropdown(description=name, options=choices, **self._look())
        if choices:
            menu.value = value
        return menu

    def _box(self, name: str, value: bool = False):
        layout = self.w.Layout(width="auto")
        return self.w.Checkbox(description=name, value=value, indent=False, layout=layout)

    # --- the menus follow one another

    def _chosen(self, change) -> None:
        if not self._filling:  # not one that _fill is writing
            self._fill(change["owner"])

    def _fill(self, changed) -> None:
        """Fill what depends on the menu that changed."""
        self._filling = True
        try:
            generator = self.group.value
            if generator not in self.described:
                self.described[generator] = describe(generator)
            families = self.described[generator]["families"]
            if changed is self.group:
                preset, count = FIRST[generator]
                self.family.options = list(families)
                self.family.value = next(f for f, assets in families.items() if preset in assets)
                self.count.value = 1
                self.count.max = self.described[generator]["count"]["max"]
                self.count.value = count
            if changed in (self.group, self.family):
                assets = families[self.family.value]
                self.asset.options = [(label, name) for name, label in assets.items()]
                if changed is self.group:
                    self.asset.value = preset
            self._fill_options()
        finally:
            self._filling = False

    def _fill_options(self) -> None:
        """Show the options that the chosen asset takes, and no other."""
        generator, preset = self.group.value, self.asset.value
        if generator not in self._fields:
            self._fields[generator] = getattr(self, f"_{generator}_fields")()
        fields = self._fields[generator]
        self.note.value = ""
        takes = getattr(self, f"_{generator}_takes")(preset, fields)
        self.shown = {name: fields[name] for name in takes}
        self.options.children = [*self.shown.values(), self.note]

        aspects = {
            name: text
            for name, text in self.described[generator]["aspects"].items()
            if name not in IN_A_MENU.get(generator, ())
        }
        boxes = fields.setdefault(
            "aspects",
            {name: self._box(f"{name}: {text.split(' (off')[0]}", True) for name, text in aspects.items()},
        )
        note = "Each has its own random draw: untick one, and the others stay as they were."
        self.varies.children = [self.w.HTML(f"<small>{note}</small>"), *boxes.values()]

        formats = [self.usdz, self.mjcf]
        if generator != "maillage":  # a cloth is not a rigid prop
            formats.append(self.simready)
            if self.simready.value:
                formats += [self.author, self.license]
        self.formats.children = formats

    def _filaire_fields(self) -> dict:
        length = self._menu("Length", [("1 m", 1.0)], 1.0)
        length.observe(self._chosen_length, "value")
        return {"length": length, "layout": self._menu("Layout", [("drawn", OWN)], OWN)}

    def _filaire_takes(self, preset: str, fields: dict) -> list[str]:
        sold = importlib.import_module("filaire").PRESETS[preset]["lengths"]
        lengths = [(f"{x:g} m", x) for x in sorted({*CABLE_LENGTHS, *sold})]
        kept = fields["length"].value if fields["length"].value in {*sold, *CABLE_LENGTHS, "preset"} else 1.0
        self._offer(fields["length"], [*lengths, ("drawn, as sold in shops", "preset")], kept)
        self._offer_layouts(preset, fields)
        return ["length", "layout"]

    def _chosen_length(self, _change) -> None:
        if not self._filling:
            self._offer_layouts(self.asset.value, self._fields["filaire"])

    def _offer_layouts(self, preset: str, fields: dict) -> None:
        """A cable is offered coiled when it is long enough for it, and never when it is wide and flat."""
        layouts = [("drawn", OWN), ("straight", "straight"), ("slack", "slack")]
        self.note.value = ""
        length, shortest = fields["length"].value, _shortest_coil(preset)
        if length == "preset":
            length = max(importlib.import_module("filaire").PRESETS[preset]["lengths"])
        if length >= shortest:
            layouts.append(("coiled", "coil"))
        elif math.isfinite(shortest):
            self.note.value = (
                f"<small>This cable can lie coiled from {math.ceil(shortest * 10) / 10:g} m.</small>"
            )
        self._offer(fields["layout"], layouts)

    def _quincaillerie_fields(self) -> dict:
        options = self.described["quincaillerie"]["options"]
        finishes = [(f.replace("_", ", ", 1), f) for f in options["finish"]["choices"]]
        classes = [(c, c) for c in options["property_class"]["choices"] if c != "12.9"]
        return {
            "part_length": self._menu("Length", [("", OWN)], OWN),
            "hole": self._menu("Hole", [(c, c) for c in options["hole_class"]["choices"]], "F8"),
            "property_class": self._menu("Class", [("12.9", OWN), *classes], OWN),
            "finish": self._menu("Finish", [("the usual one", OWN), *finishes], OWN),
            "defect_rate": self.w.FloatSlider(
                description="Defects",
                min=0,
                max=1,
                step=0.05,
                value=options["defect_rate"]["default"],
                readout_format=".0%",
                **self._look(),
            ),
            "with": self._box("With what it fits"),
        }

    def _quincaillerie_takes(self, preset: str, fields: dict) -> list[str]:
        kind, _, length = quincaillerie_preset(preset)
        lengths = self.described["quincaillerie"]["lengths"].get(preset.partition("x")[0], [])
        if lengths:
            self._offer(fields["part_length"], [(f"{x:g} mm", x) for x in lengths], length)
        fields["with"].description = FITS[kind][1]
        return [
            *(["part_length"] if lengths else []),
            *(["hole"] if kind == "pin_block" else []),
            *(["property_class"] if kind == "cap_screw" else []),
            *(["finish"] if kind in FINISHED else []),
            *(["defect_rate"] if kind in WITH_DEFECTS else []),
            "with",
        ]

    def _granulaire_fields(self) -> dict:
        return {
            "copies": self.w.IntSlider(description="Copies of each", min=1, max=10, value=5, **self._look()),
            "moisture": self._box("Moisture: dry, damp, wet and saturated grains"),
        }

    def _granulaire_takes(self, preset: str, fields: dict) -> list[str]:
        wet = importlib.import_module("granulaire").PRESETS[preset].get("moisture", True)
        return ["copies", "moisture"] if wet else ["copies"]

    def _maillage_fields(self) -> dict:
        fabrics = importlib.import_module("maillage").FABRICS
        choices = [(f["label"], name) for name, f in fabrics.items()]
        return {"fabric": self._menu("Fabric", [("drawn, the usual ones", OWN), *choices], OWN)}

    def _maillage_takes(self, preset: str, fields: dict) -> list[str]:
        return ["fabric"]

    @staticmethod
    def _offer(menu, choices: list, value=None) -> None:
        """Other choices in a menu, which keeps its value if it still has it."""
        values = [v for _, v in choices]
        kept = value if value is not None else menu.value if menu.value in values else values[0]
        menu.options = choices
        menu.value = kept

    # --- what is asked

    def request(self) -> tuple[str, str, dict]:
        """The generator, the preset and the arguments of ``primvaria.generate``, defaults left out."""
        generator, preset = self.group.value, self.asset.value
        options, described = {}, self.described[generator]["options"]
        for name, field in self.shown.items():
            value = None if field.value == OWN else field.value
            if name == "part_length":
                preset = f"{preset.partition('x')[0]}x{value:g}"
            elif name == "hole":
                preset = preset[:-2] + value
            elif name == "with":
                if value:
                    options["with_"] = FITS[quincaillerie_preset(preset)[0]][0]
            elif value != described[name]["default"]:
                options[name] = value
        held = [name for name, box in self._fields[generator]["aspects"].items() if not box.value]
        if held:
            options["no_vary"] = ",".join(held)
        if self.usdz.value:
            options["usdz"] = True
        if self.simready in self.formats.children and self.simready.value:
            author, licence = self.author.value.strip(), self.license.value.strip()
            options.update(simready=True, author=author, license=licence)
        return generator, preset, {"seed": self.seed.value, "count": self.count.value, **options}

    def code(self) -> tuple[str, str]:
        """The same request in Python, and as a command."""
        generator, preset, asked = self.request()
        written = {k: json.dumps(v) if isinstance(v, str) else v for k, v in asked.items()}
        given = "".join(f", {name}={value}" for name, value in written.items())
        python = f'primvaria.generate("{generator}", "{preset}"{given})'
        line = arguments(generator, preset, out="output", **asked)
        return python, shlex.join([generator, *line]).replace(" --out output", "")

    # --- the buttons

    def draw_again(self) -> None:
        self.seed.value += 1
        self.generate()

    def generate(self) -> None:
        """Generate what the menus ask for and show it; an error is said under the buttons."""
        generator, preset, asked = self.request()
        if asked.get("simready") and not (asked["author"] and asked["license"]):
            what = "an author and a licence in each asset: fill them in, under Formats."
            self._say(f"The SimReady export writes {what}", True)
            return
        buttons = (self.run, self.again, self.save)
        for button in buttons:
            button.disabled = True
        self._say(f"Generating {asked['count']} × {preset}...")
        started = time.time()
        try:
            shutil.rmtree(self.out, ignore_errors=True)
            result = generate(generator, preset, out=self.out, **asked)
            notes = self._write_mjcf(result) if self.mjcf.value else ""
            self._say(f"{len(result.instances)} assets: drawing them...")
            shown = self._draw(result)
        except Exception as e:  # said here: nobody sees the traceback of a button
            self._say(html.escape(str(e)) or type(e).__name__, True)
        else:
            self.result = result
            self.view.value = shown
            self._say(
                f"{len(result.instances)} assets in {len(result.files)} OpenUSD files, "
                f"{time.time() - started:.0f} s.{notes}"
            )
        for button in buttons:
            button.disabled = button is self.save and self.result is None

    def download(self) -> None:
        """The pack as a zip: sent to the browser on Colab, written beside the pack elsewhere."""
        r = self.result
        name = self.out / f"{r.generator}_{r.preset}_seed{r.manifest['seed']}"
        archive = Path(shutil.make_archive(str(name), "zip", r.folder))
        try:
            from google.colab import files
        except ImportError:
            self._say(f"Written to <code>{html.escape(str(archive.resolve()))}</code>")
            return
        files.download(str(archive))
        where = archive.relative_to("/content") if archive.is_relative_to("/content") else archive
        self._say(f"Downloading. If nothing comes, it is in the Files pane on the left: <code>{where}</code>")

    def _say(self, text: str, wrong: bool = False) -> None:
        self.says.value = f'<span style="color:#c5221f">{text}</span>' if wrong else text

    def _write_mjcf(self, result) -> str:
        from .cli import _usd_files
        from .mjcf import export

        sizes = [row.get("measured:diameter_nominal_m") for row in result.instances]  # of grains
        small = min((float(size) for size in sizes if size), default=1.0) < SMALL_GRAIN
        for file in _usd_files([str(result.folder)]):
            export(file, scale=MJCF_SCALE if small else 1.0)
        if not small:
            return " MuJoCo models (.xml) beside the files."
        return (
            f" MuJoCo model in scaled units, lengths and gravity × {MJCF_SCALE}: at real scale these grains "
            "are too small for MuJoCo."
        )

    # --- what is shown

    def _draw(self, result) -> str:
        """The pack in 3D, a table with each asset's image and values, and the code of the request."""
        from .cli import _usd_files
        from .preview import to_glb, to_png

        previews = self.out / "preview"  # beside the pack, not in it: the download is the pack alone
        previews.mkdir(parents=True, exist_ok=True)
        rows = [row for row in result.instances if row.get("prim") and row.get("file")]
        images = [
            to_png(result.folder / row["file"], row["prim"], previews / f"{row['name']}.png")
            for row in rows[:SHOWN]
        ]
        files = _usd_files([str(result.folder)])
        glb = to_glb([f for f in files if f.stem == "scene"] or files, previews / "pack.glb")
        python, command = self.code()
        pre = '<pre style="white-space:pre-wrap;margin:4px 0 12px">{}</pre>'
        some = f"{SHOWN} of the {len(rows)} assets; instances.csv, in the pack, has them all. "
        return "\n".join(
            [
                _viewer(glb, [row["name"] for row in rows if row.get("variation:layout") == "coil"]),
                f"<small>{some if len(rows) > SHOWN else ''}What differs from one asset to the next comes "
                "first.</small>",
                _table(rows[:SHOWN], images),
                "<b>The same in Python</b>",
                pre.format(html.escape(f"import primvaria\nresult = {python}")),
                "<b>and as a command</b>",
                pre.format(html.escape(command)),
            ]
        )


def _data(path: Path, kind: str) -> str:
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def _places(glb: Path, coiled: list[str]) -> list[tuple[str, list[float], float]]:
    """Where the 3D view can look from close: (name, centre, distance of the camera), in m. Each asset,
    and of a cable its ends: a metre of cable is a line, its plugs are what there is to see, unless it
    is coiled."""
    import numpy as np
    import trimesh

    scene = trimesh.load(glb, process=False)
    boxes = {}
    for node in scene.graph.nodes_geometry:
        place, shape = scene.graph[node]
        corners = trimesh.transform_points(scene.geometry[shape].bounds, place)
        _, scope, *path = node.strip("/").split("/")
        name = scope if scope not in ("Cables", "Sockets", "Grains", "Cloths") else path.pop(0)
        if scope == "Cables":
            if name in coiled:
                boxes.setdefault(name, []).append(corners)
            if not path[0].startswith("End_"):
                continue
            name = f"{name}, end {path[0][-1]}"
        elif scope == "Sockets":
            name = f"{name} socket"
        elif name.startswith("assembly_"):  # Quincaillerie's scene: the parts put together
            name = "together"
        boxes.setdefault(name, []).append(corners)
    found = []
    for name in sorted(boxes, key=lambda name: (name.endswith("socket"), name))[: 2 * SHOWN]:
        corners = np.concatenate(boxes[name])
        lo, hi = corners.min(0), corners.max(0)
        found.append((name, ((lo + hi) / 2).tolist(), 2.1 * float(np.linalg.norm(hi - lo))))
    return found


def _viewer(glb: Path | None, coiled: list[str] = ()) -> str:
    """The pack in 3D, in a page of its own: a script in a widget's text would not run. ``coiled``: the
    names of the cables that lie coiled."""
    if glb is None or glb.stat().st_size > LARGEST_VIEW:
        return "<small>This pack is too large for the 3D view; the images below show its assets.</small>"
    looks = [("the pack", "auto auto auto", "30deg 65deg 105%")]
    for name, centre, away in _places(glb, coiled):
        looks.append((name, " ".join(f"{x:.5f}m" for x in centre), f"30deg 65deg {away:.5f}m"))
    opens = [i for i, look in enumerate(looks) if look[0] in coiled or ", end " in look[0]]
    first = opens[0] if opens else 0  # a coil or a plug, rather than long thin cables
    buttons = "".join(
        f'<button data-target="{target}" data-orbit="{orbit}">{html.escape(name)}</button>'
        for name, target, orbit in looks
    )
    page = f"""<!doctype html><style>
html,body{{margin:0;height:100%;font:12px sans-serif}}
model-viewer{{width:100%;height:100%;background:linear-gradient(#e6eaed,#b4bcc4)}}
div{{position:absolute;left:0;right:0;bottom:0;padding:4px;overflow-x:auto;white-space:nowrap}}
button{{margin:2px;padding:3px 9px;border:1px solid #bbb;border-radius:12px;background:#fff;color:#333}}
button.on{{background:#333;color:#fff}}
</style><script type="module" src="{VIEWER}"></script>
<model-viewer src="{_data(glb, "model/gltf-binary")}" camera-controls auto-rotate
camera-target="{looks[first][1]}" camera-orbit="{looks[first][2]}"
min-camera-orbit="auto auto 0.0005m"></model-viewer><div>{buttons}</div><script>
const view = document.querySelector("model-viewer"), all = [...document.querySelectorAll("button")];
const mark = (one) => all.forEach((b) => b.classList.toggle("on", b === one));
all.forEach((b) => b.onclick = () => {{
  view.cameraTarget = b.dataset.target; view.cameraOrbit = b.dataset.orbit; mark(b);
}});
mark(all[{first}]);
</script>"""
    return (
        f'<iframe srcdoc="{html.escape(page)}" title="the pack in 3D: drag to turn, scroll to zoom" '
        'style="width:100%;height:420px;border:0"></iframe>'
    )


def _value(text: str) -> str:
    """A recorded value, short enough for a table: four digits, a colour as its swatch too."""
    words = []
    for word in str(text).split():
        try:
            words.append(word if word.lstrip("-").isdigit() else f"{float(word):.4g}")
        except ValueError:
            if len(word) == 7 and word.startswith("#"):
                style = f"display:inline-block;width:.8em;height:.8em;border:1px solid #888;background:{word}"
                words.append(f'<span style="{html.escape(style)}"></span>')
            words.append(html.escape(word))
    return " ".join(words)


def _table(rows: list[dict], images: list[Path]) -> str:
    """One column per asset: its image, then what was drawn and measured, what differs first."""
    cell = "padding:2px 8px;text-align:left;white-space:nowrap"
    lines = [
        "<tr><td></td>"
        + "".join(
            f'<td style="{cell}"><img src="{_data(image, "image/png")}" width="128"><br>'
            f"{html.escape(row['name'])}</td>"
            for row, image in zip(rows, images, strict=True)
        )
        + "</tr>"
    ]
    for prefix, title in (("variation:", "Drawn"), ("measured:", "Measured")):
        found = []
        for name in dict.fromkeys(k for row in rows for k in row if k.startswith(prefix)):
            values = [_value(row.get(name) or "") for row in rows]
            if any(values):
                found.append((len({v for v in values if v}) < 2, name, values))
        lines.append(f'<tr><th style="{cell}" colspan="{len(rows) + 1}">{title}</th></tr>')
        for same, name, values in sorted(found, key=lambda line: line[0]):
            faded = ";opacity:.55" if same and len(rows) > 1 else ""
            cells = "".join(f'<td style="{cell}">{value}</td>' for value in values)
            lines.append(
                f'<tr style="border-top:1px solid #8884{faded}"><td style="{cell}">'
                f"<code>{html.escape(name.removeprefix(prefix))}</code></td>{cells}</tr>"
            )
    table = "".join(lines)
    return (
        '<div style="overflow-x:auto;margin:4px 0 12px">'
        f'<table style="border-collapse:collapse;font-size:13px">{table}</table></div>'
    )
