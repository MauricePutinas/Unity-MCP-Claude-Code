"""Vision-&-Verify v2.2 Live-Test: legt ein Wegwerf-Projekt an, baut eine kleine Szene
(Player-Cube mit Mover+Rigidbody, Boden, Kamera, Licht, UI-Canvas mit Text) und prüft
dump_scene + inspect_gameobject. Weitere Tools (ui_layout, play_and_capture, ...) werden
danach ergänzt.
"""
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\Maurice\__mcp_vv__"
SCENE = "Assets/Scenes/VV.unity"


def log(m): print(m, flush=True)


def wait(j, t=1800):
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


MOVER = """using UnityEngine;
public class Mover : MonoBehaviour {
    public float speed = 3f;
    float _t;
    void Update() {
        transform.position += Vector3.forward * speed * Time.deltaTime;
        _t += Time.deltaTime;
        if (_t >= 0.5f) { _t = 0f; Debug.Log("[MCP_EVENT] moved z=" + transform.position.z.ToString("0.0")); }
    }
}
"""


def main():
    p = Path(PROJECT)
    if not p.exists():
        log("[1/5] Projekt anlegen ...")
        step(s.create_project, project_path=PROJECT, confirm=True)
    else:
        log("[1/5] Projekt existiert, weiter.")

    log("[2/5] Mover-Skript schreiben ...")
    log("   " + str(s.write_script(project_path=PROJECT, rel_path="Assets/Scripts/Mover.cs",
                                   content=MOVER).get("ok")))

    gobs = [
        {"name": "Main Camera", "camera": True, "position": [0, 4, -8], "rotation": [20, 0, 0]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 1.1, "color": [1, 0.97, 0.9]},
         "rotation": [50, -30, 0]},
        {"name": "Floor", "primitive": "Plane", "position": [0, 0, 0], "scale": [3, 1, 3],
         "material": {"color": [0.5, 0.5, 0.55], "smoothness": 0.1}},
        {"name": "Player", "primitive": "Cube", "position": [0, 0.5, -3],
         "components": ["Rigidbody", "Mover"],
         "material": {"color": [0.2, 0.6, 1.0], "metallic": 0.1, "smoothness": 0.6},
         "props": [{"component": "Mover", "name": "speed", "value": 3.0},
                   {"component": "Rigidbody", "name": "useGravity", "value": True}]},
        {"name": "Canvas", "components": ["Canvas", "CanvasScaler", "GraphicRaycaster"]},
        {"name": "ScoreText", "parent": "Canvas", "components": ["Text"],
         "props": [{"component": "Text", "name": "text", "value": "Score: 0"}]},
    ]
    spec = {"scenePath": SCENE, "addToBuildSettings": True, "gameObjects": gobs}

    log("[3/5] build_scene ...")
    sc = step(s.build_scene, project_path=PROJECT, spec=spec)
    rr = (s.get_build_result(sc["result_file"]).get("result") or {}) if sc.get("result_file") else {}
    log("   scene ok=" + str(rr.get("ok")) + " err=" + str(rr.get("error", ""))[:200])

    log("[4/5] dump_scene ...")
    dj = str(p / "Build" / "dump.json")
    d = step(s.dump_scene, project_path=PROJECT, output_json=dj, scene_path=SCENE, include_props=True)
    log("   dump ok=" + str(Path(dj).exists()) + "  -> " + dj)

    log("[5/5] inspect_gameobject Player ...")
    ij = str(p / "Build" / "player.json")
    step(s.inspect_gameobject, project_path=PROJECT, target="Player", output_json=ij, scene_path=SCENE)
    log("   inspect ok=" + str(Path(ij).exists()) + "  -> " + ij)
    log("DONE  DUMP=" + dj + "  INSPECT=" + ij)
    return 0


if __name__ == "__main__":
    sys.exit(main())
