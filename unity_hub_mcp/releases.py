"""Online-Auflösung von Editor-Versionen über die offizielle Unity-Release-API.

Liefert u.a. den Changeset (shortRevision) und einen fertigen unityhub://-Deep-Link.
Nutzt nur die Standardbibliothek (urllib) — keine zusätzlichen Abhängigkeiten.
"""
from __future__ import annotations

import json
import urllib.request
import urllib.parse
from typing import Optional

_API = "https://services.api.unity.com/unity/editor/release/v1/releases"


def _get(url: str, timeout: int = 20) -> Optional[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "unity-hub-mcp/1.0",
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def resolve_changeset(version: str) -> dict:
    """version (z.B. 6000.4.10f1) -> changeset + Deep-Link + Stream/Empfehlung."""
    url = f"{_API}?{urllib.parse.urlencode({'version': version})}"
    try:
        data = _get(url)
    except Exception as e:  # Netzwerk/HTTP
        return {"ok": False, "error": f"Release-API nicht erreichbar: {e}"}
    results = (data or {}).get("results") or []
    if not results:
        return {"ok": False, "error": f"Keine Release-Daten für '{version}'."}
    r = results[0]
    cs = r.get("shortRevision")
    return {
        "ok": True,
        "version": r.get("version", version),
        "changeset": cs,
        "deep_link": r.get("unityHubDeepLink") or (f"unityhub://{version}/{cs}" if cs else None),
        "stream": r.get("stream"),
        "recommended": r.get("recommended"),
        "releaseDate": r.get("releaseDate"),
    }


def list_releases(limit: int = 20, stream: Optional[str] = None) -> dict:
    params = {"limit": max(1, min(limit, 100))}
    if stream:
        params["stream"] = stream
    try:
        data = _get(f"{_API}?{urllib.parse.urlencode(params)}")
    except Exception as e:
        return {"ok": False, "error": f"Release-API nicht erreichbar: {e}"}
    out = []
    for r in (data or {}).get("results", []):
        out.append({"version": r.get("version"), "changeset": r.get("shortRevision"),
                    "stream": r.get("stream"), "recommended": r.get("recommended"),
                    "deep_link": r.get("unityHubDeepLink")})
    return {"ok": True, "count": len(out), "releases": out}
