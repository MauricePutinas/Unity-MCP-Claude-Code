"""Asset-Import-Einstellungen (Texture/Model/Audio) setzen — via C# ConfigureAssetImport.

Freundliche Properties -> Wire-PropSpec (name/type/value), die der C#-Reflection-Setter auf
den AssetImporter anwendet. Beispiele:
  configure_asset_import(..., "Assets/Textures/hero.png", [
      {"name":"maxTextureSize","value":1024},
      {"name":"textureCompression","enum":"Compressed"},
      {"name":"crunchedCompression","value":True},
      {"name":"mipmapEnabled","value":False},
  ])
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

from . import editor_cli


def _wire_prop(e: dict) -> dict:
    name = e["name"]
    if "enum" in e:
        return {"component": "", "name": name, "type": "enum", "value": str(e["enum"])}
    v = e.get("value")
    if isinstance(v, bool):
        return {"component": "", "name": name, "type": "bool", "value": "true" if v else "false"}
    if isinstance(v, int):
        return {"component": "", "name": name, "type": "int", "value": str(v)}
    if isinstance(v, float):
        return {"component": "", "name": name, "type": "float", "value": repr(v)}
    return {"component": "", "name": name, "type": "string", "value": "" if v is None else str(v)}


def configure_asset_import(settings, jobs, project: Path, asset_path: str,
                           props: list[dict]) -> dict:
    cfg = {"assetPath": asset_path, "props": [_wire_prop(p) for p in props]}
    cfg_dir = settings.data_dir / "asset-import-configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = cfg_dir / f"ai-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.json"
    cfg_file.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    res = editor_cli.run_method(settings, jobs, project, "ConfigureAssetImport",
                                ["-mcpConfig", str(cfg_file)], "assetimport")
    if isinstance(res, dict):
        res["config_file"] = str(cfg_file)
    return res


def create_sprite(settings, jobs, project: Path, path: str, width: int = 128, height: int = 128,
                  color: list = None, shape: str = "square") -> dict:
    """Erzeugt einen prozeduralen Platzhalter-Sprite (PNG, als Sprite importiert) — für 2D-Games
    ohne externe Art. shape: 'square' oder 'circle'."""
    cfg = {"path": path, "width": int(width), "height": int(height),
           "color": [float(x) for x in (color or [1, 1, 1, 1])], "shape": shape}
    cfg_dir = settings.data_dir / "sprite-configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = cfg_dir / f"sp-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.json"
    cfg_file.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return editor_cli.run_method(settings, jobs, project, "CreateSprite",
                                 ["-mcpConfig", str(cfg_file)], "sprite")
