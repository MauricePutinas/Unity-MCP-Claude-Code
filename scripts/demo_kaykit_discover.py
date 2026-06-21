"""KayKit-Knight: importieren, echte Animations-Clips lesen, texturiert rendern.

Aufruf:  uv run python scripts\\demo_kaykit_discover.py
"""
import json
import shutil
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_kaykit__"
KIT = r"C:\Users\DeinName\__mcp_assets\KayKit-Adventurers\addons\kaykit_character_pack_adventures\Characters\fbx"
KNIGHT = KIT + r"\Knight.fbx"
TEX = KIT + r"\knight_texture.png"
SCENE = "Assets/Scenes/Knight.unity"


def log(m): print(m, flush=True)
def show(t, o): log(f"\n=== {t} ==="); log(json.dumps(o, ensure_ascii=False, indent=2, default=str)[:1800])


def wait(job_id, timeout=1200):
    start, last = time.time(), None
    while time.time() - start < timeout:
        st = s.get_job_status(job_id)
        if st.get("status") != last:
            log(f"   [{int(time.time()-start)}s] {st.get('status')}"); last = st.get("status")
        if st.get("status") not in ("running",):
            return st
        time.sleep(4)
    return {"status": "timeout"}


def step(fn, *a, **k):
    r = fn(*a, **k)
    if r.get("job_id"):
        wait(r["job_id"])
    return r


def main():
    p = Path(PROJECT)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)

    log("[1/6] create_project ..."); r = s.create_project(project_path=PROJECT, confirm=True)
    if not r.get("job_id"):
        show("FEHLER", r); return 1
    wait(r["job_id"])
    if not (p / "Assets").is_dir():
        log("ABBRUCH"); return 1

    log("[2/6] Knight.fbx + Textur importieren ...")
    show("import Knight", s.import_external_asset(project_path=PROJECT, source_path=KNIGHT,
                                                  dest_rel="Assets/Characters/Knight.fbx"))
    log("   tex: " + str(s.import_external_asset(project_path=PROJECT, source_path=TEX,
                         dest_rel="Assets/Characters/knight_texture.png").get("ok")))

    log("[3/6] configure_asset_import (Generic-Anim, keine Standard-Materialien) ...")
    step(s.configure_asset_import, project_path=PROJECT, asset_path="Assets/Characters/Knight.fbx",
         settings_props=[{"name": "animationType", "enum": "Generic"},
                         {"name": "materialImportMode", "enum": "None"}])

    log("[4/6] list_animation_clips (echte Clip-Namen) ...")
    rc = step(s.list_animation_clips, project_path=PROJECT, asset_path="Assets/Characters/Knight.fbx")
    res = s.get_build_result(rc["result_file"])
    clips = (res.get("result") or {}).get("clips") or []
    show("KNIGHT-CLIPS", {"count": len(clips), "clips": clips})

    log("[5/6] build_scene (Knight texturiert platzieren) ...")
    spec = {
        "scenePath": SCENE, "addToBuildSettings": True,
        "environment": {"ambientMode": "Trilight", "ambient": [0.45, 0.47, 0.55]},
        "postProcessing": {"tonemapping": {"mode": "ACES"},
                           "antialiasing": "SubpixelMorphologicalAntiAliasing"},
        "gameObjects": [
            {"name": "Main Camera", "camera": True, "position": [0, 1.4, -3.2], "rotation": [6, 0, 0]},
            {"name": "Sun", "light": {"type": "Directional", "intensity": 1.2, "color": [1, 0.97, 0.9]},
             "rotation": [50, -30, 0]},
            {"name": "Ground", "primitive": "Plane", "scale": [1, 1, 1],
             "material": {"color": [0.3, 0.32, 0.38], "smoothness": 0.3}},
            {"name": "Knight", "prefab": "Assets/Characters/Knight.fbx", "position": [0, 0, 0],
             "rotation": [0, 180, 0],
             "material": {"mainTexture": "Assets/Characters/knight_texture.png", "smoothness": 0.2}},
        ],
    }
    sc = step(s.build_scene, project_path=PROJECT, spec=spec)
    show("Scene-Result", s.get_build_result(sc["result_file"]))

    log("[6/6] capture_scene_render ...")
    out_png = str(p / "Build" / "knight.png")
    step(s.capture_scene_render, project_path=PROJECT, scene_path=SCENE, output_png=out_png,
         width=720, height=900)
    log(f"   PNG: {Path(out_png).exists()} ({Path(out_png).stat().st_size if Path(out_png).exists() else 0} bytes)")
    log("\nKAYKIT-DISCOVERY FERTIG  (RENDER_PNG=" + out_png + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
