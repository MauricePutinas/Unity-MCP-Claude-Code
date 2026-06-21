"""DEMO 3: Poliertes Profi-Spiel — reizt die neue Authoring-Schicht voll aus.

Materialien (metallic/emissive), Physik-Properties (mass/linearDamping/enum),
Objekt-Referenzen (Kamera.target -> Player via ref), Physik-Material, Umgebung,
configure_project (PlayerSettings/Tags/Layer), Prefab speichern + instanziieren,
build_player -> .exe.

Aufruf:  uv run python scripts\\demo_pro_game.py
"""
import json
import shutil
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_pro_game__"

PLAYER_CS = """using UnityEngine;
[RequireComponent(typeof(Rigidbody))]
public class PlayerController : MonoBehaviour {
    public float speed = 10f;
    private Rigidbody rb; private int score; private int total;
    void Start(){ rb = GetComponent<Rigidbody>(); total = Object.FindObjectsByType<Coin>().Length; }
    void FixedUpdate(){ rb.AddForce(new Vector3(Input.GetAxis(\"Horizontal\"),0f,Input.GetAxis(\"Vertical\"))*speed); }
    void OnTriggerEnter(Collider o){ var c=o.GetComponent<Coin>(); if(c!=null){ score+=c.value; c.gameObject.SetActive(false);} }
    void OnGUI(){ GUI.Label(new Rect(14,12,420,28),\"Score: \"+score); GUI.Label(new Rect(14,36,520,24),\"WASD/Pfeile — sammle die leuchtenden Wuerfel\"); }
}
"""

COIN_CS = """using UnityEngine;
public class Coin : MonoBehaviour {
    public int value = 10; public float spin = 90f;
    void Awake(){ var c=GetComponent<Collider>(); if(c!=null) c.isTrigger=true; }
    void Update(){ transform.Rotate(Vector3.up, spin*Time.deltaTime, Space.World); }
}
"""

CAMERA_CS = """using UnityEngine;
public class CameraFollow : MonoBehaviour {
    public Transform target;                       // wird per build_scene props 'ref' gesetzt
    public Vector3 offset = new Vector3(0f,12f,-12f);
    void LateUpdate(){ if(target==null) return;
        transform.position=Vector3.Lerp(transform.position, target.position+offset, 0.12f);
        transform.LookAt(target.position); }
}
"""

SETUP_CS = """using UnityEditor; using UnityEngine;
public static class McpProjectSetup {
    public static void EnableLegacyInput(){ try {
        var a = AssetDatabase.LoadAllAssetsAtPath(\"ProjectSettings/ProjectSettings.asset\");
        if (a!=null && a.Length>0){ var so=new SerializedObject(a[0]); var p=so.FindProperty(\"activeInputHandler\");
            if(p!=null){ p.intValue=2; so.ApplyModifiedProperties(); } }
        AssetDatabase.SaveAssets(); Debug.Log(\"[MCP] input->Both\");
    } catch(System.Exception e){ Debug.LogError(e.Message); } }
}
"""

CONFIG = {
    "productName": "Neon Roller", "companyName": "MP Studio", "bundleVersion": "1.0.0",
    "defaultWidth": 1920, "defaultHeight": 1080, "fullScreenMode": "FullScreenWindow",
    "runInBackground": True, "tags": ["Coin"], "layers": {"8": "Ground"},
}


def _coins():
    import math
    out = []
    for i in range(6):
        ang = (i / 6.0) * 2 * math.pi
        x, z = round(5 * math.cos(ang), 2), round(5 * math.sin(ang), 2)
        out.append({
            "name": f"Coin{i+1}", "primitive": "Cube", "position": [x, 0.8, z],
            "scale": [0.6, 0.6, 0.6], "tag": "Coin", "components": ["Coin"],
            "material": {"color": [1, 0.85, 0.1], "metallic": 0.2, "smoothness": 0.8,
                         "emission": [1, 0.7, 0.05], "emissionIntensity": 3.0},
            "props": [{"component": "Coin", "name": "value", "value": 10},
                      {"component": "Coin", "name": "spin", "value": 120.0}],
        })
    return out


SCENE = {
    "scenePath": "Assets/Scenes/Game.unity", "addToBuildSettings": True,
    "environment": {"ambientMode": "Trilight", "ambient": [0.4, 0.45, 0.6],
                    "fog": True, "fogColor": [0.05, 0.05, 0.1], "fogDensity": 0.015},
    "gameObjects": [
        {"name": "Main Camera", "camera": True, "position": [0, 12, -12], "rotation": [45, 0, 0],
         "components": ["CameraFollow"],
         "props": [{"component": "CameraFollow", "name": "target", "ref": "Player"}]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 1.2, "color": [1, 0.96, 0.85]},
         "rotation": [50, -30, 0]},
        {"name": "Ground", "primitive": "Plane", "scale": [2.5, 1, 2.5], "layer": 8,
         "material": {"color": [0.18, 0.2, 0.25], "metallic": 0.1, "smoothness": 0.3}},
        {"name": "Player", "primitive": "Sphere", "position": [0, 1, 0],
         "components": ["Rigidbody", "PlayerController"],
         "material": {"color": [0.2, 0.6, 1.0], "metallic": 0.8, "smoothness": 0.7},
         "physicMaterial": {"bounciness": 0.6, "dynamicFriction": 0.4, "staticFriction": 0.4},
         "props": [
             {"component": "PlayerController", "name": "speed", "value": 12.0},
             {"component": "Rigidbody", "name": "mass", "value": 1.5},
             {"component": "Rigidbody", "name": "linearDamping", "value": 0.6},
             {"component": "Rigidbody", "name": "interpolation", "enum": "Interpolate"},
             {"component": "Rigidbody", "name": "collisionDetectionMode", "enum": "Continuous"},
         ]},
    ] + _coins(),
    "saveAsPrefabs": [{"object": "Coin1", "path": "Assets/Prefabs/Coin.prefab"}],
}

PREFAB_TEST = {
    "scenePath": "Assets/Scenes/PrefabTest.unity", "addToBuildSettings": False,
    "gameObjects": [
        {"name": "C1", "prefab": "Assets/Prefabs/Coin.prefab", "position": [2, 1, 0]},
        {"name": "C2", "prefab": "Assets/Prefabs/Coin.prefab", "position": [-2, 1, 0]},
    ],
}


def log(m): print(m, flush=True)
def show(t, o): log(f"\n=== {t} ==="); log(json.dumps(o, ensure_ascii=False, indent=2, default=str)[:2200])


def wait(job_id, timeout=1200):
    start, last = time.time(), None
    while time.time() - start < timeout:
        st = s.get_job_status(job_id)
        if st.get("status") != last:
            log(f"   [{int(time.time()-start)}s] {st.get('status')}"); last = st.get("status")
        if st.get("status") not in ("running",):
            return st
        time.sleep(5)
    return {"status": "timeout"}


def step_scene(spec, title):
    r = s.build_scene(project_path=PROJECT, spec=spec)
    if not r.get("job_id"):
        show(title + " FEHLER", r); return None
    wait(r["job_id"])
    res = s.get_build_result(r["result_file"])
    show(title, res)
    return res


def main():
    p = Path(PROJECT)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)

    log("[1/6] Projekt anlegen ...")
    r = s.create_project(project_path=PROJECT, confirm=True)
    if not r.get("job_id"):
        show("create FEHLER", r); return 1
    wait(r["job_id"])
    if not (p / "Assets").is_dir():
        log("ABBRUCH"); return 1

    log("\n[2/6] Skripte schreiben ...")
    for rel, c in [("Assets/Scripts/PlayerController.cs", PLAYER_CS),
                   ("Assets/Scripts/Coin.cs", COIN_CS),
                   ("Assets/Scripts/CameraFollow.cs", CAMERA_CS),
                   ("Assets/Editor/McpProjectSetup.cs", SETUP_CS)]:
        res = s.write_script(project_path=PROJECT, rel_path=rel, content=c)
        log(f"   {rel}: {'ok' if res.get('ok') else res.get('error')}")

    log("\n[3/6] Input -> Both ...")
    ri = s.run_editor_method(project_path=PROJECT, method="McpProjectSetup.EnableLegacyInput", confirm=True)
    if ri.get("job_id"): log("   " + wait(ri["job_id"]).get("status", "?"))

    log("\n[4/6] configure_project (PlayerSettings/Tags/Layer) ...")
    rc = s.configure_project(project_path=PROJECT, config=CONFIG)
    if rc.get("job_id"):
        wait(rc["job_id"]); show("configure_project", s.get_build_result(rc["result_file"]))

    log("\n[5/6] Szene bauen (Material/Physik/Referenzen/Umgebung/Prefab-Save) ...")
    sres = step_scene(SCENE, "Game-Szene Result")
    step_scene(PREFAB_TEST, "Prefab-Instanziierung Result")

    log("\n[6/6] Player bauen (.exe) ...")
    out = str(p / "Build" / "NeonRoller.exe")
    rb = s.build_player(project_path=PROJECT, build_target="win64", output_path=out, confirm=True)
    if rb.get("job_id"):
        wait(rb["job_id"])
        res = s.get_build_result(rb["result_file"])
        show("Build-Result", res)
        log(f"\nEXE vorhanden: {Path(out).exists()}  ->  {out}")
        if not (res.get('result') or {}).get('ok', True):
            show("build log tail", {"out": s.read_job_output(rb['job_id'], 'stdout', 40)})

    log("\nDEMO 3 FERTIG — " + PROJECT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
