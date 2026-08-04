"""v2.2.1 Live-Test: get_ui_layout, render_scene_multi (Turntable+Wireframe),
run_play_scenario, render_animation_strip."""
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s
from unity_hub_mcp import image_tools

PROJECT = r"C:\Users\Maurice\__mcp_vv2__"
SCENE = "Assets/Scenes/VV.unity"
B = Path(PROJECT) / "Build"


def log(m): print(m, flush=True)


def wait(j, t=1800):
    s0, last = time.time(), None
    while j and time.time() - s0 < t:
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
    public float speed = 3f; float _t;
    void Update() {
        transform.position += Vector3.forward * speed * Time.deltaTime;
        _t += Time.deltaTime;
        if (_t >= 0.5f) { _t = 0f; Debug.Log("[MCP_EVENT] moved z=" + transform.position.z.ToString("0.0")); }
    }
}
"""


def strip(pattern, out, cols=4):
    import glob
    frames = sorted(glob.glob(pattern))
    if frames:
        image_tools.tile_strip(frames, out, cols=cols)
    return len(frames)


def main():
    p = Path(PROJECT)
    if not p.exists():
        log("[setup] Projekt anlegen ...")
        step(s.create_project, project_path=PROJECT, confirm=True)
    s.write_script(project_path=PROJECT, rel_path="Assets/Scripts/Mover.cs", content=MOVER)

    gobs = [
        {"name": "Main Camera", "camera": True, "position": [0, 4, -8], "rotation": [20, 0, 0]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 1.1, "color": [1, 0.97, 0.9]},
         "rotation": [50, -30, 0]},
        {"name": "Floor", "primitive": "Plane", "scale": [3, 1, 3],
         "material": {"color": [0.5, 0.5, 0.55], "smoothness": 0.1}},
        {"name": "Player", "primitive": "Cube", "position": [0, 0.5, -3],
         "components": ["Rigidbody", "Mover"],
         "material": {"color": [0.2, 0.6, 1.0], "metallic": 0.1, "smoothness": 0.6},
         "props": [{"component": "Mover", "name": "speed", "value": 3.0}]},
        {"name": "Canvas", "components": ["Canvas", "CanvasScaler", "GraphicRaycaster"]},
        {"name": "Panel", "parent": "Canvas", "components": ["RectTransform"]},
    ]
    log("[setup] build_scene ...")
    step(s.build_scene, project_path=PROJECT,
         spec={"scenePath": SCENE, "addToBuildSettings": True, "gameObjects": gobs})

    log("[setup] Bob-Clip erzeugen ...")
    clip_spec = {"path": "Assets/Anims/Bob.anim", "frameRate": 30, "loop": False,
                 "curves": [{"relativePath": "", "type": "Transform", "property": "m_LocalPosition.y",
                             "keys": [{"t": 0.0, "v": 0.5}, {"t": 0.5, "v": 1.6}, {"t": 1.0, "v": 0.5}]}]}
    step(s.create_animation_clip, project_path=PROJECT, spec=clip_spec)

    log("[1/4] get_ui_layout ...")
    uij = str(B / "ui.json")
    step(s.get_ui_layout, project_path=PROJECT, output_json=uij, scene_path=SCENE)
    log("   ui.json exists=" + str(Path(uij).exists()))

    log("[2/4] render_scene_multi (Turntable) ...")
    step(s.render_scene_multi, project_path=PROJECT, out_dir=str(B / "multi"), angles=4,
         wireframe=False, scene_path=SCENE)
    n = strip(str(B / "multi" / "angle_*.png"), str(B / "multi_strip.png"), cols=4)
    log("   turntable frames=" + str(n))

    log("[2b/4] render_scene_multi (Wireframe) ...")
    step(s.render_scene_multi, project_path=PROJECT, out_dir=str(B / "wire"), angles=4,
         wireframe=True, scene_path=SCENE)
    strip(str(B / "wire" / "angle_*.png"), str(B / "wire_strip.png"), cols=4)

    log("[3/4] run_play_scenario (watch Player) ...")
    scj = str(B / "scenario.json")
    step(s.run_play_scenario, project_path=PROJECT, scene_path=SCENE, output_json=scj,
         watch=["Player"], frames=90)
    log("   scenario.json exists=" + str(Path(scj).exists()))

    log("[4/4] render_animation_strip (Bob on Player) ...")
    step(s.render_animation_strip, project_path=PROJECT, clip="Assets/Anims/Bob.anim",
         target="Player", out_dir=str(B / "anim"), samples=6, scene_path=SCENE)
    strip(str(B / "anim" / "anim_*.png"), str(B / "anim_strip.png"), cols=6)

    log("DONE  UI=" + uij + "  MULTI=" + str(B / "multi_strip.png") +
        "  WIRE=" + str(B / "wire_strip.png") + "  SCEN=" + scj + "  ANIM=" + str(B / "anim_strip.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
