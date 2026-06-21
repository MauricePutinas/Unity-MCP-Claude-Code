"""Projekt-Konfiguration: PlayerSettings, Tags, Layers, Quality, Color-Space.

Übersetzt eine freundliche Config in das Wire-Format für den C#-Handler
UnityHubMcpAutomation.ConfigureProject und führt ihn als Job aus.

Freundliche Config:
  {
    "productName":"My Game","companyName":"My Studio","bundleVersion":"1.0.0",
    "defaultWidth":1920,"defaultHeight":1080,
    "fullScreenMode":"FullScreenWindow|Windowed|ExclusiveFullScreen|MaximizedWindow",
    "runInBackground":true, "colorSpace":"Linear|Gamma", "qualityLevel":5,
    "tags":["Player","Enemy","Coin"],
    "layers":{"8":"Ground","9":"Player"}   # oder [{"index":8,"name":"Ground"}]
  }
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

from . import editor_cli


def _wire(config: dict) -> dict:
    out = {"defaultWidth": int(config.get("defaultWidth", -1)),
           "defaultHeight": int(config.get("defaultHeight", -1)),
           "qualityLevel": int(config.get("qualityLevel", -1))}
    for k in ("productName", "companyName", "bundleVersion", "fullScreenMode", "colorSpace"):
        if config.get(k):
            out[k] = str(config[k])
    if "runInBackground" in config:
        out["runInBackground"] = "true" if config["runInBackground"] else "false"
    if config.get("tags"):
        out["tags"] = list(config["tags"])
    layers = config.get("layers")
    if layers:
        if isinstance(layers, dict):
            out["layers"] = [{"index": int(i), "name": n} for i, n in layers.items()]
        else:
            out["layers"] = [{"index": int(l["index"]), "name": l["name"]} for l in layers]
    return out


def configure_project(settings, jobs, project: Path, config: dict) -> dict:
    wire = _wire(config)
    cfg_dir = settings.data_dir / "project-configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = cfg_dir / f"cfg-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.json"
    cfg_file.write_text(json.dumps(wire, ensure_ascii=False, indent=2), encoding="utf-8")
    res = editor_cli.run_method(settings, jobs, project, "ConfigureProject",
                                ["-mcpConfig", str(cfg_file)], "config")
    if isinstance(res, dict):
        res["config_file"] = str(cfg_file)
    return res
