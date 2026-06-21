"""DUNGEON KNIGHT — begehbare KayKit-Dungeon-Welt mit dem animierten Ritter.
Kitbash aus modularen Teilen (Grid=4), alles kohärent (eine dungeon_texture).
"""
import json
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_kaykit__"
FBX = r"C:\Users\DeinName\__mcp_assets\KayKit-Dungeon\addons\kaykit_dungeon_remastered\Assets\fbx"
SCENE = "Assets/Scenes/Dungeon.unity"
G = 4.0


def log(m): print(m, flush=True)
def wait(j, t=1200):
    s0, last = time.time(), None
    while time.time() - s0 < t:
        st = s.get_job_status(j)
        if st.get("status") != last:
            log(f"   [{int(time.time()-s0)}s] {st.get('status')}"); last = st.get("status")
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


def prefab(name, piece, pos, rot=None, mat=None, extra=None):
    g = {"name": name, "prefab": f"Assets/Dungeon/{piece}.fbx", "position": pos, "material": mat or dmat()}
    if rot:
        g["rotation"] = rot
    if extra:
        g.update(extra)
    return g


def main():
    p = Path(PROJECT)
    log("[1/4] Zusatz-Teile importieren ...")
    for n in ["coin_stack_small", "barrel_small"]:
        log(f"   {n}: " + str(s.import_external_asset(project_path=PROJECT, source_path=f"{FBX}\\{n}.fbx",
                                                      dest_rel=f"Assets/Dungeon/{n}.fbx").get("ok")))

    gobs = [
        {"name": "Main Camera", "camera": True, "position": [0, 8.5, -12], "rotation": [32, 0, 0]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 0.55, "color": [0.7, 0.75, 1.0]},
         "rotation": [55, -25, 0]},
    ]
    # Boden 3x3
    for ix, x in enumerate((-G, 0, G)):
        for iz, z in enumerate((-G, 0, G)):
            gobs.append(prefab(f"Floor_{ix}_{iz}", "floor_dirt_large", [x, 0, z]))
    # Wände + Eckpfeiler
    for i, x in enumerate((-G, 0, G)):
        gobs.append(prefab(f"WallN_{i}", "wall", [x, 0, 6], [0, 0, 0]))
        gobs.append(prefab(f"WallS_{i}", "wall", [x, 0, -6], [0, 180, 0]))
        gobs.append(prefab(f"WallE_{i}", "wall", [6, 0, x], [0, 90, 0]))
        gobs.append(prefab(f"WallW_{i}", "wall", [-6, 0, x], [0, -90, 0]))
    for cx in (-6, 6):
        for cz in (-6, 6):
            gobs.append(prefab(f"Pillar_{cx}_{cz}", "pillar", [cx, 0, cz]))
    # Fackeln + warmes Punktlicht
    for i, (tx, tz) in enumerate([(-5, 5), (5, 5), (-5, -5), (5, -5)]):
        gobs.append(prefab(f"Torch_{i}", "torch_lit", [tx, 0, tz]))
        gobs.append({"name": f"TorchLight_{i}", "position": [tx, 2.2, tz],
                     "light": {"type": "Point", "intensity": 3.0, "range": 9.0, "color": [1.0, 0.6, 0.3]}})
    # Truhe + Fässer
    gobs.append(prefab("Chest", "chest_gold", [4, 0, 5], [0, 200, 0]))
    gobs.append(prefab("Barrel1", "barrel_small", [-5, 0, -3]))
    gobs.append(prefab("Barrel2", "barrel_small", [-4.1, 0, -3.3]))
    # Sammelbare Münzstapel (Coin-Komponente)
    for i, (cx, cz) in enumerate([(-2, 2), (2, 0), (0, 3.5), (-3, -1), (3, 3)]):
        gobs.append(prefab(f"Coin_{i}", "coin_stack_small", [cx, 0, cz], [0, 0, 0],
                           extra={"components": ["Coin"]}))
    # Ritter (spielbar)
    gobs.append({"name": "Player", "prefab": "Assets/Characters/Knight.fbx", "position": [0, 0, -3],
                 "components": ["Animator", "PlayerController"],
                 "material": {"mainTexture": "Assets/Characters/knight_texture.png", "smoothness": 0.2},
                 "props": [{"component": "Animator", "name": "runtimeAnimatorController",
                            "asset": "Assets/Animators/Knight.controller"},
                           {"component": "Animator", "name": "applyRootMotion", "value": False},
                           {"component": "PlayerController", "name": "speed", "value": 4.0}]})

    spec = {"scenePath": SCENE, "addToBuildSettings": True,
            "environment": {"ambientMode": "Trilight", "ambient": [0.22, 0.2, 0.26]},
            "postProcessing": {"bloom": {"intensity": 0.9, "threshold": 0.85},
                               "vignette": {"intensity": 0.38, "smoothness": 0.4},
                               "colorAdjustments": {"postExposure": 0.1, "saturation": 8.0},
                               "tonemapping": {"mode": "ACES"},
                               "antialiasing": "SubpixelMorphologicalAntiAliasing"},
            "gameObjects": gobs}

    log(f"[2/4] build_scene (Dungeon, {len(gobs)} Objekte) ...")
    sc = step(s.build_scene, project_path=PROJECT, spec=spec)
    r = s.get_build_result(sc["result_file"])
    rr = r.get("result") or {}
    log("   scene ok=" + str(rr.get("ok")) + "  objects=" + str(rr.get("sceneCount")) + "  err=" + str(rr.get("error", ""))[:300])

    log("[3/4] render ...")
    out = str(p / "Build" / "dungeon.png")
    step(s.capture_scene_render, project_path=PROJECT, scene_path=SCENE, output_png=out, width=1100, height=720)
    log(f"   PNG: {Path(out).exists()}")

    log("[4/4] build_player (.exe) ...")
    exe = str(p / "Build" / "DungeonKnight.exe")
    rb = step(s.build_player, project_path=PROJECT, build_target="win64", output_path=exe, confirm=True)
    log("   build ok=" + str((s.get_build_result(rb["result_file"]).get("result") or {}).get("ok")))
    log(f"\nEXE: {Path(exe).exists()}  ->  {exe}")
    log("DUNGEON KNIGHT FERTIG  (RENDER_PNG=" + out + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
