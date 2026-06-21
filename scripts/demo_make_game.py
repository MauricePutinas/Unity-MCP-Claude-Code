"""DEMO: Komplettes Mini-Game headless aus dem Nichts bauen — Beweis der Authoring-Kette.

create_project -> write_script (MonoBehaviour) -> build_scene (Kamera/Licht/Boden/Player)
-> build_player -> fertige .exe. Beweist: Game from scratch to finished build.

Aufruf:  uv run python scripts\\demo_make_game.py
"""
import json
import shutil
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_game_demo__"

PLAYER_CS = """using UnityEngine;

// Von unity-hub-mcp generiert: simpler, garantiert kompilierbarer MonoBehaviour
public class PlayerController : MonoBehaviour
{
    public float rotateSpeed = 90f;

    void Update()
    {
        transform.Rotate(Vector3.up, rotateSpeed * Time.deltaTime);
    }
}
"""

SCENE_SPEC = {
    "scenePath": "Assets/Scenes/Game.unity",
    "addToBuildSettings": True,
    "gameObjects": [
        {"name": "Main Camera", "camera": True, "position": [0, 2, -8], "rotation": [10, 0, 0]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 1.0, "color": [1, 1, 0.95]},
         "rotation": [50, -30, 0]},
        {"name": "Floor", "primitive": "Plane", "scale": [3, 1, 3]},
        {"name": "Player", "primitive": "Capsule", "position": [0, 1, 0], "tag": "Player",
         "components": ["Rigidbody", "PlayerController"]},
    ],
}


def log(m): print(m, flush=True)
def show(t, o): log(f"\n=== {t} ==="); log(json.dumps(o, ensure_ascii=False, indent=2, default=str)[:2200])


def wait_job(job_id, timeout=1200):
    start, last = time.time(), None
    while time.time() - start < timeout:
        st = s.get_job_status(job_id)
        if st.get("status") != last:
            log(f"   [{int(time.time()-start)}s] {st.get('status')}"); last = st.get("status")
        if st.get("status") not in ("running",):
            return st
        time.sleep(5)
    return {"status": "timeout"}


def main():
    p = Path(PROJECT)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)

    log("[1/4] Projekt anlegen ...")
    r = s.create_project(project_path=PROJECT, confirm=True)
    if not r.get("job_id"):
        show("create FEHLER", r); return 1
    show("create fertig", wait_job(r["job_id"]))
    if not (p / "Assets").is_dir():
        log("ABBRUCH: Projekt fehlt"); return 1

    log("\n[2/4] MonoBehaviour-Skript schreiben ...")
    show("write_script", s.write_script(project_path=PROJECT,
         rel_path="Assets/Scripts/PlayerController.cs", content=PLAYER_CS))

    log("\n[3/4] Szene bauen (Kamera/Licht/Boden/Player + Rigidbody + Skript) ...")
    rs = s.build_scene(project_path=PROJECT, spec=SCENE_SPEC)
    show("build_scene gestartet", rs)
    if rs.get("job_id"):
        show("build_scene fertig", wait_job(rs["job_id"]))
        show("Szenen-Result", s.get_build_result(rs["result_file"]))

    log("\n[4/4] Player bauen (.exe) ...")
    out = str(p / "Build" / "MiniGame.exe")
    rb = s.build_player(project_path=PROJECT, build_target="win64", output_path=out, confirm=True)
    show("build_player gestartet", rb)
    if rb.get("job_id"):
        show("build_player fertig", wait_job(rb["job_id"]))
        res = s.get_build_result(rb["result_file"])
        show("Build-Result", res)
        log(f"\nEXE vorhanden: {Path(out).exists()}  ->  {out}")
        if not (res.get('result') or {}).get('ok', True):
            show("build log (tail)", {"out": s.read_job_output(rb['job_id'], 'stdout', 30)})

    log("\nDEMO FERTIG — Projekt bleibt erhalten unter " + PROJECT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
