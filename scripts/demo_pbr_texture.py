"""PBR-LIVE-TEST: lädt ein CC0-Ziegel-Set (ambientCG), legt es auf zwei Kugeln und rendert.
Links = nur BaseColor (flach), Rechts = volle PBR (BaseColor+Normal+AO) => Relief sichtbar.
Beweist, dass normalMap/occlusionMap in URP korrekt verdrahtet werden.
"""
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s
from unity_hub_mcp import textures
from unity_hub_mcp.settings import load_settings

PROJECT = r"C:\Users\DeinName\__mcp_coin_dash__"
SCENE = "Assets/Scenes/PBRTest.unity"
ASSET_ID = "Bricks075A"
RES = "2K-PNG"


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


def rel(abs_path: str) -> str:
    """Absoluten Map-Pfad in projekt-relativen Assets/-Pfad wandeln (für Unity)."""
    p = Path(abs_path)
    proj = Path(PROJECT)
    return str(p.relative_to(proj)).replace("\\", "/")


def main():
    p = Path(PROJECT)
    settings = load_settings()

    log(f"[1/4] CC0-Ziegel laden ({ASSET_ID} {RES}) direkt in Assets/Textures ...")
    dest = p / "Assets" / "Textures" / ASSET_ID
    dl = textures.download_ambientcg(settings, ASSET_ID, RES, str(dest))
    if not dl.get("ok"):
        log("   FEHLER: " + str(dl)); return 1
    maps = dl["maps"]
    log("   Maps: " + ", ".join(f"{k}" for k in maps))
    base = rel(maps["baseColor"]); nrm = rel(maps.get("normal", "")); ao = rel(maps.get("ao", ""))
    log(f"   baseColor={base}\n   normal={nrm}\n   ao={ao}")

    flat_mat = {"mainTexture": base, "smoothness": 0.2}
    pbr_mat = {"mainTexture": base, "normalMap": nrm, "occlusionMap": ao,
               "smoothness": 0.25, "normalScale": 1.0}

    gobs = [
        {"name": "Main Camera", "camera": True, "position": [0, 0.3, -4.2], "rotation": [4, 0, 0]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 1.15, "color": [1.0, 0.97, 0.9]},
         "rotation": [38, 28, 0]},
        {"name": "Fill", "light": {"type": "Directional", "intensity": 0.25, "color": [0.7, 0.8, 1.0]},
         "rotation": [-20, -130, 0]},
        {"name": "FlatBrick", "primitive": "Sphere", "position": [-1.35, 0, 0], "material": flat_mat},
        {"name": "PBRBrick", "primitive": "Sphere", "position": [1.35, 0, 0], "material": pbr_mat},
    ]
    spec = {"scenePath": SCENE, "addToBuildSettings": False,
            "environment": {"ambientMode": "Trilight", "ambient": [0.28, 0.29, 0.33]},
            "postProcessing": {"tonemapping": {"mode": "ACES"},
                               "colorAdjustments": {"postExposure": 0.05, "saturation": 6.0},
                               "vignette": {"intensity": 0.28, "smoothness": 0.5}},
            "gameObjects": gobs}

    log(f"[2/4] build_scene (2 Kugeln: flach vs. PBR) ...")
    sc = step(s.build_scene, project_path=PROJECT, spec=spec)
    r = s.get_build_result(sc["result_file"])
    rr = r.get("result") or {}
    log("   scene ok=" + str(rr.get("ok")) + "  err=" + str(rr.get("error", ""))[:300])

    log("[3/4] render ...")
    out = str(p / "Build" / "pbr_test.png")
    step(s.capture_scene_render, project_path=PROJECT, scene_path=SCENE, output_png=out, width=1200, height=680)
    log(f"   PNG: {Path(out).exists()}  ->  {out}")
    log("[4/4] fertig. RENDER_PNG=" + out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
