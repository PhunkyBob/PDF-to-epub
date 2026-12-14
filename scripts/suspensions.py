#!/usr/bin/env python3
"""Points de suspension lus comme un point : Tesseract rend souvent « couche… Nuit et jour » par « couche. Nuit et jour ».

Rien ne le signale dans le texte (les deux ponctuations se valent) : on compte les points sur l'image, en bas de ligne,
à la fin de chaque mot lu sans « … ». Trois petites taches régulières suffisent à conclure. Écrit
build/relecture/suspensions.txt (page, mot, suite de la ligne). Chaque cas absent du texte final se corrige par une règle
de fixes.tsv, après vérification sur l'image.

Usage : suspensions.py --work DOSSIER
"""
from __future__ import annotations

import html
import re

import numpy as np
import pypdfium2 as pdfium

from common import ctx_from_args, parser

WORD = re.compile(r"ocrx_word'[^>]*bbox (\d+) (\d+) (\d+) (\d+)[^>]*>(.*?)</span>", re.S)


def text(s: str) -> str:
    return html.unescape(re.sub(r"<.*?>", "", s))


def has_dots(crop: np.ndarray, u: float) -> bool:
    """Trois taches basses, étroites et régulières dans l'extrait ? u : échelle (1 à 300 dpi)."""
    if not crop.size:
        return False
    dark = crop < np.percentile(crop, 90) - 70
    edge = np.diff(np.r_[0, dark.any(0).astype(int), 0])
    dots = []
    for a, z in zip(np.where(edge == 1)[0], np.where(edge == -1)[0]):
        rows = np.where(dark[:, a:z].any(1))[0]
        if z - a <= 9 * u and rows[-1] - rows[0] < 9 * u and rows[0] > 0.45 * dark.shape[0]:
            dots.append(a)
    return any(dots[i + 1] - dots[i] < 22 * u and dots[i + 2] - dots[i + 1] < 22 * u for i in range(len(dots) - 2))


def main():
    ctx = ctx_from_args(parser(__doc__).parse_args())
    dpi = ctx.cfg["dpi"]
    u = dpi / 300
    doc = pdfium.PdfDocument(str(ctx.pdf))
    pg = ctx.cfg["pages"]
    last = pg.get("body_last") or len(doc)
    pages = set(range(pg["body_first"], last + 1)) - set(pg.get("skip") or [])
    for sec in (pg.get("sections_before_body") or []) + (pg.get("sections_after_body") or []):
        pages |= set(range(sec["first"], sec["last"] + 1))
    out = []
    for n in sorted(pages):
        f = ctx.ocr / f"page-{n:03d}.hocr"
        if not f.exists():
            continue
        words = [(*map(int, m.groups()[:4]), text(m[5])) for m in WORD.finditer(f.read_text("utf-8"))]
        img = np.array(doc[n - 1].render(scale=dpi / 72).to_pil().convert("L")).astype(int)
        for k, (l, t, r, b, w) in enumerate(words):
            if len(w) < 2 or ".." in w or "…" in w:
                continue
            if has_dots(img[max(0, t - 2):b + 6, max(l, r - int(60 * u)):r + int(45 * u)], u):
                out.append(f"p.{n}\t{w}\t{' '.join(x[4] for x in words[k + 1:k + 6])}")
    dst = ctx.build / "relecture" / "suspensions.txt"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(out) + "\n", "utf-8")
    print(f"{len(out)} cas possible(s) -> {dst}")


if __name__ == "__main__":
    main()
