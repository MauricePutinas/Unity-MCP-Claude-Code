"""DEMO 4: Bloom-Post-Processing + UI-Canvas-HUD + Render-Sichtprüfung + Laufzeit-Profiling.

create_project -> Coin-Skript -> configure_project -> build_scene (emissive Coins + Bloom + UI)
-> capture_scene_render (Glow sichtbar) -> profile_play (Dev-Build) -> run_profiled_player
-> get_profile_result.

Aufruf:  uv run python scripts\\demo_pro_plus.py
"""
import json
import shutil
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_pp_game__"
SCENE = "Assets/Scenes/Game.unity"

COIN_CS = """using UnityEngine;
public class Coin : MonoBehaviour {
    public float spin = 80f;
    void Update(){ transform.Rotate(Vector3.up, spin*Time.deltaTime, Space.World); }
}
"""


def _coins():
    import math
    out = []
    for i in range(6):
        a = (i / 6.0) * 2 * math.pi
        out.append({"name": f"Coin{i+1}", "primitive": "Cube",
                    "position": [round(4 * math.cos(a), 2), 1.0, round(4 * math.sin(a), 2)],
                    "scale": [0.6, 0.6, 0.6], "components": ["Coin"],
                    "material": {"color": [1, 0.7, 0.1], "metallic": 0.3, "smoothness": 0.8,
                                 "emission": [1, 0.6, 0.05], "emissionIntensity": 5.0},
                    "props": [{"component": "Coin", "name": "spin", "value": 80.0}]})
    return out


SCENE_SPEC = {
    "scenePath": SCENE, "addToBuildSettings": True,
    "environment": {"ambientMode": "Trilight", "ambient": [0.18, 0.2, 0.32]},
    "postProcessing": {
        "bloom": {"intensity": 1.6, "threshold": 0.7, "scatter": 0.8},
        "colorAdjustments": {"postExposure": 0.2, "contrast": 8.0, "saturation": 20.0},
        "vignette": {"intensity": 0.35, "smoothness": 0.4},
        "tonemapping": {"mode": "ACES"},
        "antialiasing": "SubpixelMorphologicalAntiAliasing",
    },
    "gameObjects": [
        {"name": "Main Camera", "camera": True, "position": [0, 6, -9], "rotation": [30, 0, 0]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 1.0, "color": [1, 0.96, 0.85]},
         "rotation": [50, -30, 0]},
        {"name": "Ground", "primitive": "Plane", "scale": [2, 1, 2],
         "material": {"color": [0.1, 0.11, 0.16], "metallic": 0.2, "smoothness": 0.5}},
        {"name": "Player", "primitive": "Sphere", "position": [0, 1, 0],
         "material": {"color": [0.2, 0.5, 1.0], "metallic": 0.6, "smoothness": 0.8,
                      "emission": [0.15, 0.4, 1.0], "emissionIntensity": 3.0}},
        # --- UI: ScreenSpaceCamera-Canvas, damit der Render es einfängt ---
        {"name": "HUD Canvas", "components": ["Canvas"],
         "props": [{"component": "Canvas", "name": "renderMode", "enum": "ScreenSpaceCamera"},
                   {"component": "Canvas", "name": "worldCamera", "ref": "Main Camera"},
                   {"component": "Canvas", "name": "planeDistance", "value": 1.0}]},
        {"name": "Score Text", "components": ["Text"], "parent": "HUD Canvas",
         "props": [{"component": "Text", "name": "text", "value": "* NEON ROLLER *"},
                   {"component": "Text", "name": "fontSize", "value": 44},
                   {"component": "Text", "name": "color", "color": [1, 1, 0.6]},
                   {"component": "Text", "name": "alignment", "enum": "MiddleCenter"},
                   {"component": "RectTransform", "name": "anchorMin", "value": [0.5, 1]},
                   {"component": "RectTransform", "name": "anchorMax", "value": [0.5, 1]},
                   {"component": "RectTransform", "name": "pivot", "value": [0.5, 1]},
                   {"component": "RectTransform", "name": "anchoredPosition", "value": [0, -55]},
                   {"component": "RectTransform", "name": "sizeDelta", "value": [900, 90]}]},
    ] + _coins(),
}


def log(m): print(m, flush=True)
def show(t, o): log(f"\n=== {t} ==="); log(json.dumps(o, ensure_ascii=False, indent=2, default=str)[:1600])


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


def main():
    p = Path(PROJECT)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)

    log("[1/6] create_project ..."); r = s.create_project(project_path=PROJECT, confirm=True)
    if not r.get("job_id"):
        show("create FEHLER", r); return 1
    wait(r["job_id"])
    if not (p / "Assets").is_dir():
        log("ABBRUCH"); return 1

    log("\n[2/6] Coin-Skript schreiben ...")
    log("   " + str(s.write_script(project_path=PROJECT, rel_path="Assets/Scripts/Coin.cs", content=COIN_CS).get("ok")))

    log("\n[3/6] configure_project ...")
    rc = s.configure_project(project_path=PROJECT, config={"productName": "Neon Roller PP",
                             "companyName": "MP Studio", "bundleVersion": "1.0.0"})
    if rc.get("job_id"):
        wait(rc["job_id"])

    log("\n[4/6] build_scene (Bloom + UI) ...")
    r = s.build_scene(project_path=PROJECT, spec=SCENE_SPEC)
    if r.get("job_id"):
        wait(r["job_id"]); show("Scene-Result", s.get_build_result(r["result_file"]))

    log("\n[5/6] capture_scene_render ...")
    out_png = str(p / "Build" / "bloom_preview.png")
    r = s.capture_scene_render(project_path=PROJECT, scene_path=SCENE, output_png=out_png,
                               width=960, height=540)
    if r.get("job_id"):
        wait(r["job_id"])
        log(f"   PNG: {Path(out_png).exists()} ({Path(out_png).stat().st_size if Path(out_png).exists() else 0} bytes)")

    log("\n[6/6] Profiling: profile_play (Dev-Build) -> run_profiled_player -> get_profile_result ...")
    pb = s.profile_play(project_path=PROJECT, scene_path=SCENE, frames=120)
    show("profile_play (Build gestartet)", pb)
    if pb.get("job_id"):
        wait(pb["job_id"], timeout=1800)
        exe, perf = pb.get("exe_path"), pb.get("perf_file")
        log(f"   Player gebaut: {Path(exe).exists() if exe else False}")
        if exe and Path(exe).exists():
            rp = s.run_profiled_player(exe_path=exe, perf_file=perf, frames=120)
            show("run_profiled_player", rp)
            if rp.get("job_id"):
                wait(rp["job_id"], timeout=600)
                show("PROFILING-ERGEBNIS", s.get_profile_result(perf))

    log("\nDEMO 4 FERTIG  (RENDER_PNG=" + out_png + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
