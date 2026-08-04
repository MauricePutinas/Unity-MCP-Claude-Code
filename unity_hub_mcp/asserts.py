"""Szenen-Assertions: prüft Regeln gegen den `dump_scene`-Baum (Soll/Ist-Vergleich).

So kann Claude belegen, dass eine gebaute Szene wirklich das enthält, was gewollt war —
z.B. "Player hat Rigidbody + PlayerController" oder "Main Camera.follow.target == Player".
Reines Python über die von dump_scene erzeugte JSON-Struktur (kein Editor-Lauf nötig).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Union


def _flatten(node: dict, path: str, out: list) -> None:
    p = f"{path}/{node.get('name', '?')}"
    node["_path"] = p
    out.append(node)
    for ch in node.get("children", []) or []:
        _flatten(ch, p, out)


def _load_tree(dump: Union[str, dict]) -> list:
    data = dump
    if isinstance(dump, str):
        data = json.loads(Path(dump).read_text(encoding="utf-8"))
    nodes: list = []
    for root in data.get("roots", []) or []:
        _flatten(root, "", nodes)
    return nodes


def _find(nodes: list, name: str):
    # exakter Pfad-Suffix bevorzugt, sonst erster Namens-Treffer
    if "/" in name:
        for n in nodes:
            if n.get("_path", "").endswith(name):
                return n
    for n in nodes:
        if n.get("name") == name:
            return n
    return None


def _has_component(node: dict, comp: str) -> bool:
    return any(c.get("type") == comp for c in node.get("components", []) or [])


def _get_prop(node: dict, comp: str, prop: str):
    for c in node.get("components", []) or []:
        if c.get("type") == comp and isinstance(c.get("props"), dict) and prop in c["props"]:
            return True, c["props"][prop]
    return False, None


def _approx(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) <= 1e-3
    except (TypeError, ValueError):
        return str(a) == str(b)


def assert_scene(dump: Union[str, dict], rules: list) -> dict:
    """Prüft eine Liste von Regeln gegen einen dump_scene-Baum. Regel-Felder:
      gameObject (Pflicht, Name oder .../Pfad-Suffix),
      exists:true|false, hasComponent:"Rigidbody", componentCount:N,
      minChildren:N, active:true|false,
      component+prop+equals (Komponenten-Property vergleichen).
    Liefert ok=True nur, wenn ALLE Regeln erfüllt sind, plus Detail pro Regel."""
    try:
        nodes = _load_tree(dump)
    except Exception as e:
        return {"ok": False, "error": f"dump nicht lesbar: {e}"}
    results = []
    for rule in rules or []:
        go = rule.get("gameObject")
        node = _find(nodes, go) if go else None
        detail = {"gameObject": go}
        ok = True

        if "exists" in rule:
            got = node is not None
            ok = ok and (got == bool(rule["exists"]))
            detail["exists"] = got
        if node is None:
            if rule.get("exists") is False:
                results.append({"rule": rule, "pass": ok, "detail": detail})
            else:
                results.append({"rule": rule, "pass": False,
                                "detail": {**detail, "reason": "GameObject nicht gefunden"}})
            continue

        if "active" in rule:
            got = bool(node.get("active"))
            ok = ok and (got == bool(rule["active"]))
            detail["active"] = got
        if "hasComponent" in rule:
            got = _has_component(node, rule["hasComponent"])
            ok = ok and got
            detail["hasComponent"] = got
        if "componentCount" in rule:
            got = len(node.get("components", []) or [])
            ok = ok and (got == int(rule["componentCount"]))
            detail["componentCount"] = got
        if "minChildren" in rule:
            got = len(node.get("children", []) or [])
            ok = ok and (got >= int(rule["minChildren"]))
            detail["children"] = got
        if "equals" in rule and rule.get("component") and rule.get("prop"):
            found, val = _get_prop(node, rule["component"], rule["prop"])
            match = found and _approx(val, rule["equals"])
            ok = ok and match
            detail["prop"] = {"component": rule["component"], "name": rule["prop"],
                              "found": found, "value": val, "expected": rule["equals"]}

        results.append({"rule": rule, "pass": ok, "detail": detail})

    passed = sum(1 for r in results if r["pass"])
    return {"ok": passed == len(results) and len(results) > 0,
            "passed": passed, "failed": len(results) - passed,
            "total": len(results), "results": results}
