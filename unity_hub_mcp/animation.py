"""Animator-Controller, prozedurale Animations-Clips und Clip-Listing.

Ermöglicht animierte Charaktere: Mixamo/Asset-Pack-FBX importieren (configure_asset_import
animationType=Human), Clips listen, und einen Animator-Controller (States/Parameter/Transitions)
aufbauen, der dann per build_scene als Animator-Komponente an den Charakter gehängt wird.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

from . import editor_cli


def _write_cfg(settings, kind: str, data: dict) -> Path:
    d = settings.data_dir / "anim-configs"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{kind}-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.json"
    f.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return f


def create_animation_clip(settings, jobs, project: Path, spec: dict) -> dict:
    """spec: {path:'Assets/Anims/Bob.anim', frameRate:30, loop:true,
    curves:[{relativePath:'Visual', type:'Transform', property:'localPosition.y',
             keys:[{t:0,v:0},{t:0.5,v:0.2},{t:1,v:0}]}]}."""
    f = _write_cfg(settings, "clip", spec)
    res = editor_cli.run_method(settings, jobs, project, "CreateAnimationClip",
                                ["-mcpConfig", str(f)], "clip")
    if isinstance(res, dict):
        res["config_file"] = str(f)
    return res


def build_animator_controller(settings, jobs, project: Path, spec: dict) -> dict:
    """spec: {path:'Assets/Animators/Player.controller',
    parameters:[{name:'Speed',type:'Float'},{name:'Jump',type:'Trigger'}],
    defaultState:'Idle',
    states:[{name:'Idle',clip:'Assets/Anims/Idle.anim'},
            {name:'Run',clip:'Assets/Models/Hero.fbx::Run',speed:1.0}],
    transitions:[{from:'Idle',to:'Run',conditions:[{param:'Speed',mode:'Greater',threshold:0.1}]},
                 {from:'Run',to:'Idle',conditions:[{param:'Speed',mode:'Less',threshold:0.1}]},
                 {from:'Any',to:'Jump',conditions:[{param:'Jump',mode:'If',threshold:0}]}]}.
    clip-Referenz: '.anim'-Pfad ODER 'Pfad.fbx::ClipName' (Sub-Asset)."""
    f = _write_cfg(settings, "animator", spec)
    res = editor_cli.run_method(settings, jobs, project, "BuildAnimatorController",
                                ["-mcpConfig", str(f)], "animator")
    if isinstance(res, dict):
        res["config_file"] = str(f)
    return res


def list_animation_clips(settings, jobs, project: Path, asset_path: str) -> dict:
    """Listet die AnimationClip-Namen in einem importierten Asset (FBX/.anim). Ergebnis in
    result.clips (via get_build_result)."""
    return editor_cli.run_method(settings, jobs, project, "ListClips",
                                 ["-mcpAsset", asset_path], "listclips")
