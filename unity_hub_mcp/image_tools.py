"""Bild-Werkzeuge für visuelle Prüfung: Regressions-Diff + Frame-Montage.

`visual_diff` vergleicht zwei Renders (z.B. Baseline vs. aktuell) und liefert Mess-
werte + eine verstärkte Diff-Heatmap, damit Claude visuelle Abweichungen wirklich
sieht und belegen kann. `tile_strip` fügt eine Frame-Serie (Gameplay/Animation) zu
einem Kontaktbogen zusammen.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional


def _load(path):
    from PIL import Image
    return Image.open(path).convert("RGB")


def visual_diff(image_a: str, image_b: str, out_diff: Optional[str] = None,
                threshold: int = 12) -> dict:
    """Vergleicht zwei Bilder pixelweise. Liefert mittlere/maximale Abweichung und den
    Anteil geänderter Pixel (> threshold, 0..255). Schreibt optional eine Heatmap nach out_diff.
    Kleine Werte = praktisch identisch; großer changed_pct = echte visuelle Änderung."""
    try:
        from PIL import Image, ImageChops
    except Exception as e:  # pragma: no cover
        return {"ok": False, "error": f"Pillow fehlt: {e}"}
    pa, pb = Path(image_a), Path(image_b)
    if not pa.exists() or not pb.exists():
        return {"ok": False, "error": "Bild(er) nicht gefunden",
                "a_exists": pa.exists(), "b_exists": pb.exists()}
    a = _load(pa)
    b = _load(pb)
    if a.size != b.size:
        b = b.resize(a.size)
    diff = ImageChops.difference(a, b)
    w, h = a.size
    px = diff.load()
    total = w * h
    changed = 0
    sum_abs = 0
    max_abs = 0
    for y in range(h):
        for x in range(w):
            r, g, bl = px[x, y]
            m = max(r, g, bl)
            sum_abs += (r + g + bl)
            if m > max_abs:
                max_abs = m
            if m > threshold:
                changed += 1
    mean_abs = sum_abs / (total * 3) if total else 0.0
    result = {
        "ok": True,
        "size": [w, h],
        "mean_abs_diff": round(mean_abs, 3),
        "max_abs_diff": max_abs,
        "changed_pixels": changed,
        "changed_pct": round(100.0 * changed / total, 3) if total else 0.0,
        "identical": changed == 0,
        "threshold": threshold,
    }
    if out_diff:
        try:
            # Heatmap: Differenz verstärken (autokontrast) für Sichtbarkeit
            from PIL import ImageOps
            heat = ImageOps.autocontrast(diff.convert("L")).convert("RGB")
            Path(out_diff).parent.mkdir(parents=True, exist_ok=True)
            heat.save(out_diff)
            result["diff_image"] = str(out_diff)
        except Exception as e:
            result["diff_image_error"] = str(e)
    return result


def encode_for_display(path: str, max_side: int = 1280) -> tuple:
    """Lädt ein Bild, skaliert es auf max_side herunter und gibt (png_bytes, 'png') zurück —
    kompakt genug, um als MCP-Bild-Inhalt direkt an Claude zurückzufließen."""
    from io import BytesIO
    from PIL import Image
    im = Image.open(path).convert("RGB")
    if max(im.size) > max_side:
        ratio = max_side / max(im.size)
        im = im.resize((max(1, int(im.width * ratio)), max(1, int(im.height * ratio))))
    buf = BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue(), "png"


def tile_strip(frames: list[str], out_path: str, cols: int = 4,
               cell_width: int = 320, pad: int = 6) -> dict:
    """Fügt PNG-Frames (Gameplay-/Animations-Serie) zu einem Kontaktbogen zusammen,
    damit Claude eine Bewegung als EIN Bild prüfen kann."""
    try:
        from PIL import Image
    except Exception as e:  # pragma: no cover
        return {"ok": False, "error": f"Pillow fehlt: {e}"}
    imgs = [Path(f) for f in frames if Path(f).exists()]
    if not imgs:
        return {"ok": False, "error": "keine Frames gefunden"}
    thumbs = []
    for p in imgs:
        im = Image.open(p).convert("RGB")
        ratio = cell_width / im.width
        thumbs.append(im.resize((cell_width, max(1, int(im.height * ratio)))))
    cw = cell_width
    ch = max(t.height for t in thumbs)
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw + (cols + 1) * pad, rows * ch + (rows + 1) * pad), (16, 18, 22))
    for i, t in enumerate(thumbs):
        rx, ry = i % cols, i // cols
        sheet.paste(t, (pad + rx * (cw + pad), pad + ry * (ch + pad)))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return {"ok": True, "out": str(out_path), "frames": len(thumbs),
            "grid": [cols, rows], "size": list(sheet.size)}
