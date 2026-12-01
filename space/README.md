---
title: Primvaria
emoji: 🧩
colorFrom: gray
colorTo: green
sdk: gradio
app_file: app.py
pinned: true
license: cc-by-4.0
short_description: Simulation-ready OpenUSD assets with physics, as MCP tools
tags:
  - openusd
  - robotics
  - simulation
  - synthetic-data
  - mcp-server
---

# Primvaria

Generate simulation-ready OpenUSD assets with physics (UsdPhysics) and recorded variation, from
the four generators of the [Primvaria](https://primvaria.com) suite: Filaire (cables and
connectors), Quincaillerie (ISO fasteners, battery cells and holders), Granulaire (grains) and
Maillage (cloth). Pick an asset, generate variations, look at them in 3D, download the pack, with
on request a `.usdz` package and the SimReady export for Isaac Sim.

**For agents**: the Space is an MCP server with two tools, `describe_generator` and
`generate_asset` (endpoint: this Space's URL + `/gradio_api/mcp/`).

**Limits**: free CPU, one request at a time, up to 50 grain shapes, 4 cloths, 6 cables or 10
parts per request. Install the generators (`pip install primvaria`) for more.

**Licence**: what this Space generates is under CC BY 4.0, SimReady exports carry the author
"Primvaria (generated)". The code is MIT ([GitHub](https://github.com/drscaon/primvaria)).
