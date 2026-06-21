"""GUI-Klick-Automation (pywinauto / UIA).

Funktioniert gut für den Electron-basierten Unity **Hub** (UIA-Baum sichtbar) und
liefert Koordinaten-Klick + Tastatur als Fallback für den selbst gezeichneten
Unity-**Editor**. pywinauto wird lazy importiert — fehlt es, laden trotzdem alle
übrigen Tools, und die GUI-Tools liefern eine klare Meldung.
"""
from __future__ import annotations

import re
from typing import Optional

_PW_HINT = ("pywinauto ist nicht installiert. 'uv sync' im Projektordner ausführen "
            "(pywinauto ist als Abhängigkeit eingetragen).")


def _pw():
    try:
        import pywinauto  # noqa
        from pywinauto import Desktop, mouse, keyboard  # noqa
        return Desktop, mouse, keyboard
    except Exception as e:  # ImportError o.ä.
        raise RuntimeError(f"{_PW_HINT} ({e})")


def _rect(r) -> dict:
    try:
        return {"left": r.left, "top": r.top, "right": r.right, "bottom": r.bottom,
                "width": r.width(), "height": r.height()}
    except Exception:
        return {}


def list_windows(name_filter: Optional[str] = None, limit: int = 40) -> dict:
    Desktop, _, _ = _pw()
    out = []
    for w in Desktop(backend="uia").windows():
        try:
            title = w.window_text()
            if not title:
                continue
            if name_filter and name_filter.lower() not in title.lower():
                continue
            out.append({"title": title, "class": w.class_name(),
                        "handle": w.handle, "rect": _rect(w.rectangle())})
            if len(out) >= limit:
                break
        except Exception:
            continue
    return {"ok": True, "count": len(out), "windows": out}


def focus_window(title: str) -> dict:
    Desktop, _, _ = _pw()
    try:
        w = Desktop(backend="uia").window(title_re=f".*{re.escape(title)}.*")
        w.set_focus()
        return {"ok": True, "title": w.window_text(), "rect": _rect(w.rectangle())}
    except Exception as e:
        return {"ok": False, "error": f"Fenster '{title}' nicht fokussierbar: {e}"}


def click_at(x: int, y: int, button: str = "left", double: bool = False) -> dict:
    _, mouse, _ = _pw()
    try:
        if double:
            mouse.double_click(button=button, coords=(x, y))
        else:
            mouse.click(button=button, coords=(x, y))
        return {"ok": True, "x": x, "y": y, "button": button, "double": double}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _escape(text: str) -> str:
    # pywinauto-Sonderzeichen literal machen
    return re.sub(r"([{}()\[\]+^%~])", r"{\1}", text)


def type_text(text: str) -> dict:
    """Tippt literalen Text in das fokussierte Fenster."""
    _, _, keyboard = _pw()
    try:
        keyboard.send_keys(_escape(text), with_spaces=True, with_tabs=True, with_newlines=True)
        return {"ok": True, "typed_chars": len(text)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def send_keys(keys: str) -> dict:
    """Sendet rohe pywinauto-Tastenfolgen, z.B. '^s' (Strg+S), '{ENTER}', '%{F4}'."""
    _, _, keyboard = _pw()
    try:
        keyboard.send_keys(keys)
        return {"ok": True, "keys": keys}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def inspect_window(title: str, max_nodes: int = 120) -> dict:
    """Listet den UIA-Steuerelementbaum eines Fensters (ideal für den Hub)."""
    Desktop, _, _ = _pw()
    try:
        w = Desktop(backend="uia").window(title_re=f".*{re.escape(title)}.*")
        nodes = []
        for c in w.descendants():
            try:
                t = (c.window_text() or "").strip()
                ct = c.element_info.control_type
                if not t and ct in ("Pane", "Group", "Custom", "Document"):
                    continue
                nodes.append({"control_type": ct, "text": t[:120],
                              "auto_id": c.element_info.automation_id, "rect": _rect(c.rectangle())})
                if len(nodes) >= max_nodes:
                    break
            except Exception:
                continue
        return {"ok": True, "title": w.window_text(), "node_count": len(nodes), "nodes": nodes}
    except Exception as e:
        return {"ok": False, "error": f"Inspektion fehlgeschlagen für '{title}': {e}"}
