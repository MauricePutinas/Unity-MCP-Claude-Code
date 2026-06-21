"""Blender-Headless-Bridge: führt bpy-Python-Skripte ohne GUI aus.

Das ist das mächtige Primitiv für 3D-Asset-Erstellung (analog zur Unity-`executeMethod`-
Schicht): Claude schreibt ein bpy-Skript (Mesh/Material/Bake/Export/Render), der MCP führt es
via `blender --background --factory-startup --python script.py -- args` aus und liest ein
optionales `[MCP_RESULT] {...}`-JSON aus stdout.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from .core import run_capture

_RESULT_RE = re.compile(r"\[MCP_RESULT\]\s*(\{.*\})")
_ERR_RE = re.compile(r"(^Error|Traceback \(most recent|^\w+Error:|Exception|RuntimeError)", re.M)

# Kleines bpy-Hilfs-Präludium, das Skripte nutzen können (args + Result-Ausgabe).
PRELUDE = r'''import bpy, sys, json
def mcp_args():
    a = sys.argv
    return a[a.index("--")+1:] if "--" in a else []
def mcp_result(d):
    print("[MCP_RESULT] " + json.dumps(d))
'''


def available(settings) -> bool:
    return bool(settings.blender_exe and settings.blender_exe.exists())


def run_python(settings, script_source: str, args: Optional[list] = None,
               timeout: int = 600, with_prelude: bool = True) -> dict:
    """Führt ein bpy-Skript headless aus. Mit with_prelude stehen mcp_args()/mcp_result() bereit."""
    if not available(settings):
        return {"ok": False, "error": "Blender nicht gefunden. BLENDER_EXE setzen oder Blender installieren."}
    d = settings.data_dir / "blender" / "scripts"
    d.mkdir(parents=True, exist_ok=True)
    script = d / f"bl-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.py"
    body = (PRELUDE + "\n" + script_source) if with_prelude else script_source
    script.write_text(body, encoding="utf-8")

    cmd = ["--background", "--factory-startup", "--python", str(script)]
    if args:
        cmd += ["--"] + [str(a) for a in args]
    r = run_capture(settings.blender_exe, cmd, timeout=timeout, filter_stderr=False)

    out = r.stdout or ""
    result = None
    matches = list(_RESULT_RE.finditer(out))
    if matches:
        try:
            result = json.loads(matches[-1].group(1))
        except json.JSONDecodeError:
            result = None
    errors = _ERR_RE.findall(out + "\n" + (r.stderr or ""))
    ok = r.ok and not (result is None and errors)
    if isinstance(result, dict) and result.get("ok") is False:
        ok = False
    return {"ok": ok, "exit_code": r.exit_code, "timed_out": r.timed_out,
            "result": result, "errors": errors[:15],
            "stdout_tail": "\n".join(out.splitlines()[-40:]),
            "script": str(script), "blender": str(settings.blender_exe)}


_RENDER_SCRIPT = r'''
import bpy, os, math, mathutils
a = mcp_args()
model, out = a[0], a[1]
w = int(a[2]) if len(a) > 2 else 800
h = int(a[3]) if len(a) > 3 else 600
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
ext = os.path.splitext(model)[1].lower()
if ext in ('.glb', '.gltf'): bpy.ops.import_scene.gltf(filepath=model)
elif ext == '.fbx': bpy.ops.import_scene.fbx(filepath=model)
elif ext == '.obj': bpy.ops.wm.obj_import(filepath=model)
else: mcp_result({"ok": False, "error": "unsupported: " + ext}); raise SystemExit
objs = [o for o in bpy.data.objects if o.type == 'MESH']
if not objs: mcp_result({"ok": False, "error": "no mesh imported"}); raise SystemExit
mn = mathutils.Vector((1e9, 1e9, 1e9)); mx = mathutils.Vector((-1e9, -1e9, -1e9))
for o in objs:
    for c in o.bound_box:
        wc = o.matrix_world @ mathutils.Vector(c)
        mn = mathutils.Vector((min(mn[i], wc[i]) for i in range(3)))
        mx = mathutils.Vector((max(mx[i], wc[i]) for i in range(3)))
center = (mn + mx) / 2; radius = max((mx - mn).length / 2, 0.5)
cam_d = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_d)
bpy.context.collection.objects.link(cam)
dist = radius * 2.6
cam.location = center + mathutils.Vector((dist * 0.7, -dist, dist * 0.7))
cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
bpy.context.scene.camera = cam
ld = bpy.data.lights.new("Sun", 'SUN'); ld.energy = 3.0
lo = bpy.data.objects.new("Sun", ld); bpy.context.collection.objects.link(lo)
lo.rotation_euler = (math.radians(55), 0, math.radians(40))
world = bpy.data.worlds.new("W"); bpy.context.scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg: bg.inputs[0].default_value = (0.55, 0.58, 0.65, 1); bg.inputs[1].default_value = 1.0
sc = bpy.context.scene
sc.render.engine = 'CYCLES'          # EEVEE rendert headless unter Windows NICHT
try: sc.cycles.samples = 48; sc.cycles.device = 'CPU'
except Exception: pass
sc.render.resolution_x = w; sc.render.resolution_y = h
sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = out
bpy.ops.render.render(write_still=True)
mcp_result({"ok": os.path.exists(out), "out": out, "meshes": len(objs)})
'''


def render_preview(settings, model_path: str, output_png: str,
                   width: int = 800, height: int = 600, timeout: int = 900) -> dict:
    """Importiert ein 3D-Modell (GLB/FBX/OBJ) und rendert eine Vorschau-PNG (CYCLES, headless)."""
    res = run_python(settings, _RENDER_SCRIPT, args=[model_path, output_png, width, height],
                     timeout=timeout)
    if isinstance(res, dict):
        res["output_png"] = output_png
    return res


_BAKE_SCRIPT = r'''
import bpy, os, math
a = mcp_args()
preset, out_dir, res = a[0], a[1], int(a[2])
os.makedirs(out_dir, exist_ok=True)

# Saubere Szene + eine Ebene mit UV
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_plane_add(size=2)
obj = bpy.context.active_object
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66))
bpy.ops.object.mode_set(mode='OBJECT')

mat = bpy.data.materials.new("MCP_Mat"); mat.use_nodes = True
obj.data.materials.append(mat)
nt = mat.node_tree; nodes, links = nt.nodes, nt.links
bsdf = nodes.get("Principled BSDF")
tc = nodes.new("ShaderNodeTexCoord")

def ramp(inp, stops):
    r = nodes.new("ShaderNodeValToRGB")
    while len(r.color_ramp.elements) > 2:
        r.color_ramp.elements.remove(r.color_ramp.elements[-1])
    for i, (pos, col) in enumerate(stops):
        e = r.color_ramp.elements[i] if i < len(r.color_ramp.elements) else r.color_ramp.elements.new(pos)
        e.position = pos; e.color = col
    links.new(inp, r.inputs[0])
    return r

# --- Presets: speisen Base Color, Roughness und einen Bump (->Normal) ---
height_out = None
if preset == "brick":
    bt = nodes.new("ShaderNodeTexBrick"); bt.inputs["Scale"].default_value = 6.0
    bt.inputs["Color1"].default_value = (0.42, 0.13, 0.09, 1)
    bt.inputs["Color2"].default_value = (0.5, 0.18, 0.12, 1)
    bt.inputs["Mortar"].default_value = (0.74, 0.72, 0.68, 1)
    bt.inputs["Mortar Size"].default_value = 0.02
    links.new(tc.outputs["UV"], bt.inputs["Vector"])
    links.new(bt.outputs["Color"], bsdf.inputs["Base Color"])
    height_out = bt.outputs["Fac"]
    rr = ramp(bt.outputs["Fac"], [(0.0, (0.45,0.45,0.45,1)), (1.0, (0.85,0.85,0.85,1))])
    links.new(rr.outputs["Color"], bsdf.inputs["Roughness"])
elif preset == "rock":
    ns = nodes.new("ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = 8.0
    ns.inputs["Detail"].default_value = 9.0
    links.new(tc.outputs["Object"], ns.inputs["Vector"])
    cr = ramp(ns.outputs["Fac"], [(0.25,(0.16,0.15,0.14,1)), (0.7,(0.42,0.4,0.37,1)), (1.0,(0.6,0.58,0.55,1))])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    height_out = ns.outputs["Fac"]
    bsdf.inputs["Roughness"].default_value = 0.85
elif preset == "wood":
    wv = nodes.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 3.0
    wv.inputs["Distortion"].default_value = 6.0; wv.inputs["Detail"].default_value = 4.0
    links.new(tc.outputs["Object"], wv.inputs["Vector"])
    cr = ramp(wv.outputs["Color"], [(0.1,(0.23,0.13,0.06,1)), (0.6,(0.45,0.27,0.13,1)), (1.0,(0.55,0.36,0.19,1))])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    height_out = wv.outputs["Color"]
    bsdf.inputs["Roughness"].default_value = 0.55
elif preset == "metal":
    ns = nodes.new("ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = 40.0
    ns.inputs["Detail"].default_value = 6.0
    links.new(tc.outputs["UV"], ns.inputs["Vector"])
    bsdf.inputs["Base Color"].default_value = (0.56, 0.57, 0.58, 1)
    bsdf.inputs["Metallic"].default_value = 1.0
    rr = ramp(ns.outputs["Fac"], [(0.3,(0.2,0.2,0.2,1)), (0.8,(0.45,0.45,0.45,1))])
    links.new(rr.outputs["Color"], bsdf.inputs["Roughness"])
    height_out = ns.outputs["Fac"]
else:
    mcp_result({"ok": False, "error": "unbekanntes Preset: " + preset}); raise SystemExit

# Bump -> Normal-Eingang (damit der NORMAL-Bake echtes Relief liefert)
if height_out is not None:
    bump = nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.4
    links.new(height_out, bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

sc = bpy.context.scene
sc.render.engine = 'CYCLES'
try: sc.cycles.samples = 24; sc.cycles.device = 'CPU'
except Exception: pass

def new_img(name, non_color):
    img = bpy.data.images.new(name, res, res)
    img.colorspace_settings.name = 'Non-Color' if non_color else 'sRGB'
    return img

def bake_pass(role, non_color, setup):
    img = new_img("bk_" + role, non_color)
    tex = nodes.new("ShaderNodeTexImage"); tex.image = img
    nodes.active = tex; tex.select = True
    setup()
    bpy.ops.object.bake(**setup.kwargs)
    path = os.path.join(out_dir, preset + "_" + role + ".png")
    img.filepath_raw = path; img.file_format = 'PNG'; img.save()
    nodes.remove(tex)
    return path

maps = {}
def mk(kwargs):
    def f(): pass
    f.kwargs = kwargs; return f

# BaseColor: nur Farbe (ohne Beleuchtung) -> Bake-Pass-Flags unter render.bake
sc.render.bake.use_pass_direct = False
sc.render.bake.use_pass_indirect = False
sc.render.bake.use_pass_color = True
maps["baseColor"] = bake_pass("baseColor", False,
    mk({"type":"DIFFUSE","pass_filter":{'COLOR'}}))
# Roughness
maps["roughness"] = bake_pass("roughness", True, mk({"type":"ROUGHNESS"}))
# Normal (POS_Y = OpenGL = Unity)
maps["normal"] = bake_pass("normal", True,
    mk({"type":"NORMAL","normal_space":'TANGENT',"normal_r":'POS_X',"normal_g":'POS_Y',"normal_b":'POS_Z'}))
# AO
maps["ao"] = bake_pass("ao", True, mk({"type":"AO"}))

mcp_result({"ok": all(os.path.exists(p) for p in maps.values()), "maps": maps, "preset": preset})
'''


def bake_procedural_pbr(settings, preset: str, out_dir: str, resolution: int = 1024,
                        timeout: int = 900) -> dict:
    """Erzeugt prozedural einen tileable PBR-Satz (baseColor/normal/roughness/ao) via CYCLES-Bake.
    presets: brick, rock, wood, metal. Selbst-erzeugte Premium-Textur ohne Download."""
    res = run_python(settings, _BAKE_SCRIPT, args=[preset, out_dir, int(resolution)], timeout=timeout)
    out = (res.get("result") or {})
    return {"ok": res.get("ok", False) and out.get("ok", False),
            "preset": preset, "out_dir": out_dir, "maps": out.get("maps", {}),
            "errors": res.get("errors", []), "stdout_tail": res.get("stdout_tail", ""),
            "license": "selbst erzeugt (CC0)", "source": "Blender procedural bake",
            "note": "In Unity build_scene material: mainTexture=baseColor, normalMap=normal, occlusionMap=ao."}


def status(settings) -> dict:
    if not available(settings):
        return {"ok": True, "available": False,
                "note": "Blender nicht gefunden. BLENDER_EXE setzen für 3D-Asset-Erstellung."}
    res = run_python(settings,
                     'mcp_result({"version": bpy.app.version_string, '
                     '"python": sys.version.split()[0], '
                     '"gltf": hasattr(bpy.ops.export_scene,"gltf"), '
                     '"fbx": hasattr(bpy.ops.export_scene,"fbx")})',
                     timeout=60)
    return {"ok": res.get("ok", False), "available": True,
            "path": str(settings.blender_exe), **(res.get("result") or {})}
