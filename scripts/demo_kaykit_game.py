"""KNIGHT QUEST — echtes Spiel mit dem KayKit-Ritter (echte Animationen).
Nutzt das bereits importierte Projekt __mcp_kaykit__ (Knight.fbx).

Aufruf:  uv run python scripts\\demo_kaykit_game.py
"""
import json
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_kaykit__"
SCENE = "Assets/Scenes/Game.unity"

PLAYER_CS = """using UnityEngine;
public class PlayerController : MonoBehaviour {
    public float speed = 4f, turn = 12f;
    private Animator anim; private int score, total;
    void Start(){ anim = GetComponent<Animator>(); if (anim) anim.applyRootMotion = false;
        total = Object.FindObjectsByType<Coin>().Length; }
    void Update(){
        float h = Input.GetAxis(\"Horizontal\"), v = Input.GetAxis(\"Vertical\");
        Vector3 move = new Vector3(h, 0f, v);
        transform.position += move * speed * Time.deltaTime;
        if (move.sqrMagnitude > 0.001f)
            transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(move), turn*Time.deltaTime);
        if (anim) anim.SetFloat(\"Speed\", move.magnitude);
        foreach (var c in Object.FindObjectsByType<Coin>())
            if (c.gameObject.activeSelf && Vector3.Distance(transform.position, c.transform.position) < 1.2f)
                { c.gameObject.SetActive(false); score++; }
    }
    void OnGUI(){ GUI.Label(new Rect(14,12,400,28), \"Coins: \"+score+\" / \"+total);
        GUI.Label(new Rect(14,36,560,24), \"WASD/Pfeile bewegen - sammle die Muenzen\"); }
}
"""

COIN_CS = """using UnityEngine;
public class Coin : MonoBehaviour { public float spin = 90f;
    void Update(){ transform.Rotate(Vector3.up, spin*Time.deltaTime, Space.World); } }
"""

SETUP_CS = """using UnityEditor; using UnityEngine;
public static class McpProjectSetup {
    public static void EnableLegacyInput(){ try {
        var a = AssetDatabase.LoadAllAssetsAtPath(\"ProjectSettings/ProjectSettings.asset\");
        if (a!=null && a.Length>0){ var so=new SerializedObject(a[0]); var p=so.FindProperty(\"activeInputHandler\");
            if(p!=null){ p.intValue=2; so.ApplyModifiedProperties(); } }
        AssetDatabase.SaveAssets(); } catch(System.Exception e){ Debug.LogError(e.Message); } }
}
"""

ANIMATOR = {
    "path": "Assets/Animators/Knight.controller",
    "parameters": [{"name": "Speed", "type": "Float"}],
    "defaultState": "Idle",
    "states": [{"name": "Idle", "clip": "Assets/Characters/Knight.fbx::Idle"},
               {"name": "Run", "clip": "Assets/Characters/Knight.fbx::Running_A"}],
    "transitions": [
        {"from": "Idle", "to": "Run", "conditions": [{"param": "Speed", "mode": "Greater", "threshold": 0.1}]},
        {"from": "Run", "to": "Idle", "conditions": [{"param": "Speed", "mode": "Less", "threshold": 0.1}]},
    ],
}


def _coins():
    import math
    out = []
    for i in range(6):
        a = (i / 6.0) * 2 * math.pi
        out.append({"name": f"Coin{i+1}", "primitive": "Cube",
                    "position": [round(4.5 * math.cos(a), 2), 0.7, round(4.5 * math.sin(a), 2)],
                    "scale": [0.5, 0.5, 0.5], "rotation": [0, 0, 0], "components": ["Coin"],
                    "material": {"color": [1, 0.8, 0.1], "emission": [1, 0.65, 0.05], "emissionIntensity": 5.0,
                                 "metallic": 0.4, "smoothness": 0.8}})
    return out


SCENE_SPEC = {
    "scenePath": SCENE, "addToBuildSettings": True,
    "environment": {"ambientMode": "Trilight", "ambient": [0.35, 0.38, 0.48]},
    "postProcessing": {"bloom": {"intensity": 1.2, "threshold": 0.8}, "tonemapping": {"mode": "ACES"},
                       "vignette": {"intensity": 0.25}, "antialiasing": "SubpixelMorphologicalAntiAliasing"},
    "gameObjects": [
        {"name": "Main Camera", "camera": True, "position": [0, 5.5, -6.5], "rotation": [38, 0, 0]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 1.2, "color": [1, 0.97, 0.9]},
         "rotation": [50, -30, 0]},
        {"name": "Ground", "primitive": "Plane", "scale": [2, 1, 2],
         "material": {"color": [0.28, 0.3, 0.36], "smoothness": 0.3}},
        {"name": "Player", "prefab": "Assets/Characters/Knight.fbx", "position": [0, 0, 0],
         "components": ["Animator", "PlayerController"],
         "material": {"mainTexture": "Assets/Characters/knight_texture.png", "smoothness": 0.2},
         "props": [{"component": "Animator", "name": "runtimeAnimatorController",
                    "asset": "Assets/Animators/Knight.controller"},
                   {"component": "Animator", "name": "applyRootMotion", "value": False},
                   {"component": "PlayerController", "name": "speed", "value": 4.0}]},
    ] + _coins(),
}


def log(m): print(m, flush=True)
def show(t, o): log(f"\n=== {t} ==="); log(json.dumps(o, ensure_ascii=False, indent=2, default=str)[:1500])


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
    if not (p / "Assets" / "Characters" / "Knight.fbx").exists():
        log("ABBRUCH: Knight nicht importiert (erst demo_kaykit_discover.py laufen lassen)."); return 1

    log("[1/6] Skripte ...")
    for rel, c in [("Assets/Scripts/PlayerController.cs", PLAYER_CS),
                   ("Assets/Scripts/Coin.cs", COIN_CS),
                   ("Assets/Editor/McpProjectSetup.cs", SETUP_CS)]:
        log("   " + rel + ": " + str(s.write_script(project_path=PROJECT, rel_path=rel, content=c).get("ok")))

    log("[2/6] Input -> Both ...")
    step(s.run_editor_method, project_path=PROJECT, method="McpProjectSetup.EnableLegacyInput", confirm=True)

    log("[3/6] configure_project ...")
    step(s.configure_project, project_path=PROJECT, config={"productName": "Knight Quest",
         "companyName": "MP Studio", "bundleVersion": "1.0.0"})

    log("[4/6] Animator (Idle/Running_A aus Knight.fbx) ...")
    ac = step(s.build_animator_controller, project_path=PROJECT, spec=ANIMATOR)
    show("build_animator_controller", s.get_build_result(ac["result_file"]))

    log("[5/6] build_scene (Knight + Coins + Bloom) + render ...")
    sc = step(s.build_scene, project_path=PROJECT, spec=SCENE_SPEC)
    show("Scene-Result", s.get_build_result(sc["result_file"]))
    out_png = str(p / "Build" / "knightquest.png")
    step(s.capture_scene_render, project_path=PROJECT, scene_path=SCENE, output_png=out_png, width=960, height=600)
    log(f"   PNG: {Path(out_png).exists()}")

    log("[6/6] build_player (.exe) ...")
    out = str(p / "Build" / "KnightQuest.exe")
    rb = step(s.build_player, project_path=PROJECT, build_target="win64", output_path=out, confirm=True)
    show("Build-Result", s.get_build_result(rb["result_file"]))
    log(f"\nEXE: {Path(out).exists()}  ->  {out}")
    log("KNIGHT QUEST FERTIG  (RENDER_PNG=" + out_png + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
