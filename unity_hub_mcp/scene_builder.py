"""Deklarativer Profi-Szenenbau: reiche JSON-Spezifikation -> echte .unity-Szene.

Die FREUNDLICHE Spezifikation (was Claude schreibt) wird hier in ein stabiles
WIRE-Format übersetzt, das der C#-Bauer (UnityHubMcpAutomation.BuildScene) per
JsonUtility liest. Unterstützt: Primitives/Prefabs, Transform, Tag/Layer/static,
Material (Farbe/Metallic/Smoothness/Emission, URP-aware), beliebige
Komponenten-Properties (Werte, Objekt-Referenzen, Asset-Referenzen, Enums),
Licht, Kamera, Umgebung/Beleuchtung und das Speichern von GameObjects als Prefab.

Property-Eintrag-Formen (in gameObject.props[]):
  {"component":"Rigidbody","name":"mass","value":2.0}          # Skalar/Vektor (Typ wird inferiert)
  {"component":"Player","name":"target","ref":"Enemy"}          # Referenz auf anderes Scene-Objekt
  {"component":"AudioSource","name":"clip","asset":"Assets/Audio/x.wav"}  # Asset laden & zuweisen
  {"component":"Light","name":"color","color":[1,0.9,0.7]}      # Farbe
  {"component":"Rigidbody","name":"collisionDetectionMode","enum":"Continuous"}  # Enum
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

from . import editor_cli

# Bequeme Aliase für in Unity 6 umbenannte Rigidbody-Properties (Python-seitig nicht
# zwingend, aber das C# mappt sie zusätzlich ab):
_ALIASES = {"drag": "linearDamping", "angularDrag": "angularDamping", "velocity": "linearVelocity"}


def _vec_str(v) -> str:
    return ",".join(repr(float(x)) for x in v)


def _wire_prop(e: dict) -> dict:
    comp = e["component"]
    name = _ALIASES.get(e["name"], e["name"])
    base = {"component": comp, "name": name}
    if "ref" in e:
        return {**base, "type": "ref", "value": str(e["ref"])}
    if "asset" in e:
        return {**base, "type": "asset", "value": str(e["asset"])}
    if "color" in e:
        return {**base, "type": "color", "value": _vec_str(e["color"])}
    if "enum" in e:
        return {**base, "type": "enum", "value": str(e["enum"])}
    v = e.get("value")
    if isinstance(v, bool):
        return {**base, "type": "bool", "value": "true" if v else "false"}
    if isinstance(v, int):
        return {**base, "type": "int", "value": str(v)}
    if isinstance(v, float):
        return {**base, "type": "float", "value": repr(v)}
    if isinstance(v, (list, tuple)):
        t = {2: "vector2", 3: "vector3", 4: "vector4"}.get(len(v), "vector3")
        return {**base, "type": t, "value": _vec_str(v)}
    return {**base, "type": "string", "value": "" if v is None else str(v)}


def _wire_material(m: dict) -> dict:
    out = {"metallic": float(m.get("metallic", -1)),
           "smoothness": float(m.get("smoothness", -1)),
           "emissionIntensity": float(m.get("emissionIntensity", -1))}
    if m.get("color") is not None:
        out["color"] = [float(x) for x in m["color"]]
    if m.get("emission") is not None:
        out["emission"] = [float(x) for x in m["emission"]]
    if m.get("shader"):
        out["shader"] = m["shader"]
    if m.get("mainTexture"):
        out["mainTexture"] = m["mainTexture"]
    if m.get("normalMap"):
        out["normalMap"] = m["normalMap"]
    if m.get("occlusionMap"):
        out["occlusionMap"] = m["occlusionMap"]
    if m.get("metallicGlossMap"):
        out["metallicGlossMap"] = m["metallicGlossMap"]
    if m.get("normalScale") is not None:
        out["normalScale"] = float(m.get("normalScale", -1))
    return out


def _wire_go(g: dict) -> dict:
    out = {}
    for k in ("name", "primitive", "prefab", "parent", "tag", "components"):
        if k in g and g[k] is not None:
            out[k] = g[k]
    for k in ("position", "rotation", "scale"):
        if k in g:
            out[k] = [float(x) for x in g[k]]
    if "layer" in g:
        out["layer"] = int(g["layer"])
    if g.get("isStatic"):
        out["isStatic"] = True
    if g.get("camera"):
        out["camera"] = True
    if "light" in g:
        out["light"] = g["light"]
    if "material" in g:
        out["material"] = _wire_material(g["material"])
    if "physicMaterial" in g:
        out["physicMaterial"] = g["physicMaterial"]
    if "props" in g:
        out["props"] = [_wire_prop(e) for e in g["props"]]
    return out


_PP_EFFECTS = {
    "bloom": "Bloom", "vignette": "Vignette", "colorAdjustments": "ColorAdjustments",
    "tonemapping": "Tonemapping", "depthOfField": "DepthOfField", "motionBlur": "MotionBlur",
    "chromaticAberration": "ChromaticAberration", "filmGrain": "FilmGrain",
    "whiteBalance": "WhiteBalance", "lensDistortion": "LensDistortion",
    "liftGammaGain": "LiftGammaGain", "splitToning": "SplitToning",
    "paniniProjection": "PaniniProjection", "shadowsMidtonesHighlights": "ShadowsMidtonesHighlights",
}


def _wire_pp_value(v):
    if isinstance(v, bool):
        return "bool", "true" if v else "false"
    if isinstance(v, int):
        return "int", str(v)
    if isinstance(v, float):
        return "float", repr(v)
    if isinstance(v, (list, tuple)):
        return "color", _vec_str(v)
    return "enum", str(v)   # Strings -> Enum (z.B. Tonemapping.mode "ACES")


def _wire_postfx(pp: dict) -> dict:
    effects = []
    for key, params in pp.items():
        if key == "antialiasing" or not isinstance(params, dict):
            continue
        effect = _PP_EFFECTS.get(key, key[:1].upper() + key[1:])
        for pname, pval in params.items():
            t, val = _wire_pp_value(pval)
            effects.append({"effect": effect, "param": pname, "type": t, "value": val})
    out = {"effects": effects}
    if pp.get("antialiasing"):
        out["antialiasing"] = pp["antialiasing"]
    return out


def to_wire(spec: dict) -> dict:
    out = {
        "scenePath": spec.get("scenePath", "Assets/Scenes/Generated.unity"),
        "addToBuildSettings": bool(spec.get("addToBuildSettings", True)),
        "gameObjects": [_wire_go(g) for g in spec.get("gameObjects", [])],
    }
    if "environment" in spec:
        out["environment"] = spec["environment"]
    if "postProcessing" in spec:
        out["postProcessing"] = _wire_postfx(spec["postProcessing"])
    if "saveAsPrefabs" in spec:
        out["saveAsPrefabs"] = [{"objectName": p.get("object") or p.get("objectName"),
                                 "path": p["path"]} for p in spec["saveAsPrefabs"]]
    return out


def build_scene(settings, jobs, project: Path, spec: dict) -> dict:
    """Wandelt die freundliche Spec ins Wire-Format, schreibt sie und ruft den C#-Bauer."""
    wire = to_wire(spec)
    spec_dir = settings.data_dir / "scene-specs"
    spec_dir.mkdir(parents=True, exist_ok=True)
    spec_file = spec_dir / f"scene-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.json"
    spec_file.write_text(json.dumps(wire, ensure_ascii=False, indent=2), encoding="utf-8")
    res = editor_cli.run_method(settings, jobs, project, "BuildScene",
                                ["-mcpSceneSpec", str(spec_file)], "scene")
    if isinstance(res, dict):
        res["scene_spec_file"] = str(spec_file)
    return res
