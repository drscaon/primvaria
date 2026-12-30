"""Blender's command line with Blender as a Python module (``pip install bpy``), for the examples of the
pages: CI has no Blender to install, and its module runs the same scripts.

    python scripts/as_blender.py [-b] -P SCRIPT -- ARGUMENTS      # blender [-b] -P SCRIPT -- ARGUMENTS

Starts, as Blender does, from its default scene. Exits 1 when the script stops on an error, where Blender
prints it and goes on.
"""

import glob
import os
import runpy
import sys
import traceback

import bpy

# where usd-core is installed too, Blender's own OpenUSD first: its importer hands over its own stages
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(bpy.__file__))))
for folder in glob.glob(os.path.join(root, "python", "lib", "python3*", "site-packages")):
    if os.path.isdir(os.path.join(folder, "pxr")):
        sys.path.insert(0, folder)

script = sys.argv[sys.argv.index("-P") + 1]
sys.argv = ["blender", *sys.argv[1:]]
code = 0
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit as stop:
    code = stop.code if isinstance(stop.code, int) else int(stop.code is not None)
except Exception:  # noqa: BLE001 (whatever stops the script)
    traceback.print_exc()
    code = 1
bodies = sum(o.rigid_body is not None for o in bpy.context.scene.objects)
print(f"Blender {bpy.app.version_string}: {len(bpy.context.scene.objects)} objects, {bodies} rigid bodies")
sys.stdout.flush()
sys.stderr.flush()
os._exit(code)  # Blender's module can hang when Python ends
