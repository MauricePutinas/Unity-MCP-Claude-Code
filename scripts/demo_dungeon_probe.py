"""Dungeon-Mess-Render: KayKit-Dungeon-Teile importieren + Maßstab/Grid prüfen (mit Ritter)."""
import json
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_kaykit__"
FBX = r"C:\Users\DeinName\__mcp_assets\KayKit-Dungeon\addons\kaykit_dungeon_remastered\Assets\fbx"
TEX = r"C:\Users\DeinName\__mcp_assets\KayKit-Dungeon\addons\kaykit_dungeon_remastered\Assets\texture\dungeon_texture.png"
SCENE = "Assets/Scenes/DungeonProbe.unity"
PIECES = ["floor_dirt_large", "wall", "pillar", "torch_lit", "coin", "chest_gold"]


def log(m): print(m, flush=True)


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


def dmat():
    return {"mainTexture": "Assets/Dungeon/dungeon_texture.png", "smoothness": 0.15}


def main():
    p = Path(PROJECT)
    log("[1/3] Dungeon-Teile + Textur importieren ...")
    s.import_external_asset(project_path=PROJECT, source_path=TEX, dest_rel="Assets/Dungeon/dungeon_texture.png")
    for n in PIECES:
        ok = s.import_external_asset(project_path=PROJECT, source_path=f"{FBX}\\{n}.fbx",
                                     dest_rel=f"Assets/Dungeon/{n}.fbx").get("ok")
        log(f"   {n}.fbx: {ok}")

    log("[2/3] Probe-Szene (4er-Grid testen) ...")
    G = 4.0
    spec = {
        "scenePath": SCENE, "addToBuildSettings": True,
        "environment": {"ambientMode": "Trilight", "ambient": [0.4, 0.4, 0.48]},
        "gameObjects": [
            {"name": "Main Camera", "camera": True, "position": [2, 9, -7], "rotation": [48, 0, 0]},
            {"name": "Sun", "light": {"type": "Directional", "intensity": 1.2}, "rotation": [50, -30, 0]},
            {"name": "FloorA", "prefab": "Assets/Dungeon/floor_dirt_large.fbx", "position": [0, 0, 0], "material": dmat()},
            {"name": "FloorB", "prefab": "Assets/Dungeon/floor_dirt_large.fbx", "position": [G, 0, 0], "material": dmat()},
            {"name": "FloorC", "prefab": "Assets/Dungeon/floor_dirt_large.fbx", "position": [0, 0, G], "material": dmat()},
            {"name": "FloorD", "prefab": "Assets/Dungeon/floor_dirt_large.fbx", "position": [G, 0, G], "material": dmat()},
            {"name": "WallBack", "prefab": "Assets/Dungeon/wall.fbx", "position": [0, 0, 6], "material": dmat()},
            {"name": "Pillar", "prefab": "Assets/Dungeon/pillar.fbx", "position": [G, 0, 6], "material": dmat()},
            {"name": "Torch", "prefab": "Assets/Dungeon/torch_lit.fbx", "position": [-2, 0, 6], "material": dmat()},
            {"name": "Chest", "prefab": "Assets/Dungeon/chest_gold.fbx", "position": [-2, 0, 0], "material": dmat()},
            {"name": "Coin1", "prefab": "Assets/Dungeon/coin.fbx", "position": [2, 0.5, 2], "material": dmat()},
            {"name": "Knight", "prefab": "Assets/Characters/Knight.fbx", "position": [2, 0, 0], "rotation": [0, 180, 0],
             "material": {"mainTexture": "Assets/Characters/knight_texture.png", "smoothness": 0.2}},
        ],
    }
    sc = step(s.build_scene, project_path=PROJECT, spec=spec)
    r = s.get_build_result(sc["result_file"])
    log("   scene ok=" + str((r.get("result") or {}).get("ok")) + "  err=" + str((r.get("result") or {}).get("error", ""))[:200])

    log("[3/3] render ...")
    out = str(p / "Build" / "dungeon_probe.png")
    step(s.capture_scene_render, project_path=PROJECT, scene_path=SCENE, output_png=out, width=1000, height=650)
    log(f"   PNG: {Path(out).exists()} -> {out}")
    log("PROBE FERTIG")
    return 0


if __name__ == "__main__":
    sys.exit(main())
