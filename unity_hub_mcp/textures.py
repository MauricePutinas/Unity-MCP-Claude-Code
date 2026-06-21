"""Premium-Texturen: CC0-PBR-Materialien herunterladen (ambientCG).

Holt gescannte/profi-authorte PBR-Sets (BaseColor/Normal/Roughness/AO/Height/Metallic), CC0,
kostenlos, in 1K–16K — der schnellste Weg zu hochwertigen Texturen. Direkt in Unity (URP) oder
Blender verbaubar.
"""
from __future__ import annotations

import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path
from typing import Optional

_UA = {"User-Agent": "unity-hub-mcp/2.0"}
_AMBIENTCG = "https://ambientcg.com/api/v2/full_json"

# Dateiname-Suffix (ambientCG) -> PBR-Rolle
_MAP_CLASS = {
    "color": "baseColor", "basecolor": "baseColor",
    "normalgl": "normal", "normal": "normal", "normaldx": "normalDX",
    "roughness": "roughness", "metalness": "metallic", "metallic": "metallic",
    "ambientocclusion": "ao", "ao": "ao",
    "displacement": "height", "height": "height",
    "opacity": "opacity", "emission": "emission",
}


def search_ambientcg(query: str = "", limit: int = 20) -> dict:
    """Sucht CC0-Materialien auf ambientCG (Name/Kategorie). Liefert Asset-IDs."""
    url = f"https://ambientcg.com/api/v2/full_json?type=Material&limit={int(limit)}"
    if query:
        url += "&q=" + urllib.request.quote(query)
    try:
        data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=30).read())
    except Exception as e:
        return {"ok": False, "error": f"ambientCG-Suche: {e}"}
    ids = [a.get("assetId") for a in (data.get("foundAssets") or [])]
    return {"ok": True, "count": len(ids), "assets": ids}


def download_ambientcg(settings, asset_id: str, resolution: str = "2K-PNG",
                       dest_dir: Optional[str] = None) -> dict:
    """Lädt ein ambientCG-PBR-Set (z.B. asset_id='Bricks075A', resolution='2K-PNG') und entpackt es.
    Gibt die klassifizierten Map-Pfade zurück (baseColor/normal/roughness/ao/height/metallic)."""
    url = f"{_AMBIENTCG}?id={urllib.request.quote(asset_id)}&include=downloadData"
    try:
        data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=30).read())
    except Exception as e:
        return {"ok": False, "error": f"ambientCG-API: {e}"}
    assets = data.get("foundAssets") or []
    if not assets:
        return {"ok": False, "error": f"Asset nicht gefunden: {asset_id}"}
    zips = (((assets[0].get("downloadFolders") or {}).get("default") or {})
            .get("downloadFiletypeCategories", {}).get("zip", {}).get("downloads", []))
    link = next((z.get("downloadLink") for z in zips if z.get("attribute") == resolution), None)
    if not link:
        return {"ok": False, "error": f"Auflösung {resolution} nicht verfügbar.",
                "available": [z.get("attribute") for z in zips]}
    dest = Path(dest_dir) if dest_dir else (settings.data_dir / "textures" / asset_id)
    dest.mkdir(parents=True, exist_ok=True)
    try:
        raw = urllib.request.urlopen(urllib.request.Request(link, headers=_UA), timeout=300).read()
        zipfile.ZipFile(io.BytesIO(raw)).extractall(dest)
    except Exception as e:
        return {"ok": False, "error": f"Download/Entpacken: {e}"}
    maps = {}
    for f in dest.rglob("*"):
        if f.suffix.lower() in (".png", ".jpg", ".jpeg"):
            m = re.search(r"_([A-Za-z]+)\.(?:png|jpg|jpeg)$", f.name)
            role = _MAP_CLASS.get(m.group(1).lower()) if m else None
            if role and role not in maps:
                maps[role] = str(f)
    return {"ok": bool(maps), "asset_id": asset_id, "resolution": resolution, "dir": str(dest),
            "maps": maps, "license": "CC0", "source": "ambientCG",
            "note": "In Unity: baseColor→_BaseMap, normal→_BumpMap (als NormalMap importieren), "
                    "roughness→Smoothness invertieren/Mask, ao/height optional."}


_POLYHAVEN = "https://api.polyhaven.com"
# Poly-Haven-Map-Schluessel -> PBR-Rolle (Unity nutzt OpenGL-Normalen = nor_gl)
_PH_MAP_CLASS = {
    "diffuse": "baseColor", "albedo": "baseColor", "color": "baseColor",
    "nor_gl": "normal", "nor_dx": "normalDX",
    "rough": "roughness", "metal": "metallic",
    "ao": "ao", "displacement": "height", "arm": "arm",
}


def search_polyhaven(query: str = "", limit: int = 30) -> dict:
    """Sucht CC0-Texturen auf Poly Haven (Kategorie-/Tag-Filter). Liefert Asset-Slugs/IDs."""
    url = f"{_POLYHAVEN}/assets?type=textures"
    try:
        data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=30).read())
    except Exception as e:
        return {"ok": False, "error": f"Poly-Haven-Suche: {e}"}
    q = (query or "").lower()
    out = []
    for slug, meta in data.items():
        if not q or q in slug.lower() or any(q in str(t).lower() for t in (meta.get("tags") or [])) \
           or any(q in str(t).lower() for t in (meta.get("categories") or [])):
            out.append(slug)
        if len(out) >= int(limit):
            break
    return {"ok": True, "count": len(out), "assets": out}


def download_polyhaven(settings, asset_id: str, resolution: str = "2k", fmt: str = "png",
                       dest_dir: Optional[str] = None) -> dict:
    """Laedt ein Poly-Haven-Textur-Set (z.B. asset_id='brick_wall_02', resolution='2k', fmt='png').
    Liest die Download-URLs dynamisch aus /files/<id> und klassifiziert die Maps."""
    url = f"{_POLYHAVEN}/files/{urllib.request.quote(asset_id)}"
    try:
        data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=30).read())
    except Exception as e:
        return {"ok": False, "error": f"Poly-Haven-API: {e}"}
    dest = Path(dest_dir) if dest_dir else (settings.data_dir / "textures" / asset_id)
    dest.mkdir(parents=True, exist_ok=True)
    maps, missing = {}, []
    for key, role in _PH_MAP_CLASS.items():
        # Poly Haven nutzt mal Klein-, mal Großschreibung der Map-Keys.
        block = data.get(key) or data.get(key.capitalize()) or data.get(key.upper())
        if not isinstance(block, dict):
            continue
        res_block = block.get(resolution) or next(iter(block.values()), None)
        if not isinstance(res_block, dict):
            continue
        entry = res_block.get(fmt) or next(iter(res_block.values()), None)
        link = entry.get("url") if isinstance(entry, dict) else None
        if not link:
            continue
        try:
            raw = urllib.request.urlopen(urllib.request.Request(link, headers=_UA), timeout=300).read()
            out_path = dest / f"{asset_id}_{role}{Path(link).suffix or '.png'}"
            out_path.write_bytes(raw)
            if role not in maps:
                maps[role] = str(out_path)
        except Exception as e:
            missing.append(f"{role}: {e}")
    return {"ok": bool(maps), "asset_id": asset_id, "resolution": resolution, "dir": str(dest),
            "maps": maps, "missing": missing, "license": "CC0", "source": "Poly Haven",
            "note": "In Unity build_scene material: mainTexture=baseColor, normalMap=normal (nor_gl!), "
                    "occlusionMap=ao. arm (AO/Rough/Metal gepackt) ggf. als metallicGlossMap nutzbar."}
