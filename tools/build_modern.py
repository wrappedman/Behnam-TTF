#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Behnam Modern — the single final font (project owner's choice).

Base: official static Vazirmatn-Regular.ttf (SIL OFL 1.1, not committed;
get it from github.com/rastikerdar/vazirmatn → fonts/ttf/). The build
only replaces the dot contours with rounded-square dots (x1.12) —
proportions, advances, anchors and all OpenType layout stay untouched,
which keeps the file maximally standard for strict installers
(e.g. Windows). Naming follows the conservative pattern proven to
install everywhere: Windows-platform records only, and all original
name records of the base are preserved (only the family/full/PS names
and metadata strings are updated).

Output: ./BehnamModern.ttf  (repo root)
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from build_samples_v2 import contours_from_ops, _signed_area, _depths, _is_mark_codepoint  # noqa: E402

from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

DOT_SCALE = 1.12


# ---------------------------------------------------------------------------
def contours_ops(ops):
    contours, cur = [], []
    for op, args in ops:
        if op == "moveTo":
            if cur:
                contours.append(cur)
            cur = [(op, args)]
        else:
            cur.append((op, args))
            if op in ("closePath", "endPath"):
                contours.append(cur)
                cur = []
    if cur:
        contours.append(cur)
    return contours


def sampled_all(cops_list):
    out = []
    for c in cops_list:
        cs = contours_from_ops(c)
        out.append(cs[0] if cs else [])
    return out


def reverse_contour_ops(cops):
    segs = []
    cur = None
    for op, args in cops:
        if op == "moveTo":
            cur = args[0]
        elif op == "lineTo":
            segs.append((cur, [], args[0])); cur = args[0]
        elif op == "qCurveTo":
            pts = list(args)
            if len(pts) == 1:
                segs.append((cur, [], pts[0])); cur = pts[0]; continue
            controls, end = pts[:-1], pts[-1]
            prev = cur
            for i, c in enumerate(controls):
                nxt = end if i == len(controls) - 1 else \
                    ((c[0] + controls[i + 1][0]) / 2, (c[1] + controls[i + 1][1]) / 2)
                segs.append((prev, [c], nxt)); prev = nxt
            cur = end
        elif op == "curveTo":
            segs.append((cur, [args[0], args[1]], args[2])); cur = args[2]
    if not segs:
        return cops
    out = [("moveTo", (segs[-1][2],))]
    for st, ctrls, _en in reversed(segs):
        if not ctrls:
            out.append(("lineTo", (st,)))
        elif len(ctrls) == 1:
            out.append(("qCurveTo", (ctrls[0], st)))
        else:
            out.append(("curveTo", (ctrls[1], ctrls[0], st)))
    out.append(("closePath", ()))
    return out


def rsquare_dot_ops(cx, cy, s):
    """Rounded-square (cut-corner square) dot contour."""
    h, k = s / 2, s * 0.30
    pts = [(cx - h + k, cy - h), (cx + h - k, cy - h), (cx + h, cy - h + k),
           (cx + h, cy + h - k), (cx + h - k, cy + h), (cx - h + k, cy + h),
           (cx - h, cy + h - k), (cx - h, cy - h + k)]
    return [("moveTo", (pts[0],))] + [("lineTo", (p,)) for p in pts[1:]] + [("closePath", ())]


def transform(font):
    """Replace dot contours with rounded-square dots; curves preserved."""
    upm = font["head"].unitsPerEm
    glyph_set = font.getGlyphSet()
    hmtx = font["hmtx"]
    cmap_rev = {}
    for cp, name in font.getBestCmap().items():
        cmap_rev.setdefault(name, []).append(cp)
    out = {}
    for name in font.getGlyphOrder():
        adv = hmtx[name][0]
        pen = DecomposingRecordingPen(glyph_set)
        try:
            glyph_set[name].draw(pen)
        except Exception:
            out[name] = (adv, [])
            continue
        cops = contours_ops(pen.value)
        if not cops:
            out[name] = (adv, [])
            continue
        contours = sampled_all(cops)
        keep = [i for i, c in enumerate(contours) if len(c) >= 3]
        cops = [cops[i] for i in keep]
        contours = [contours[i] for i in keep]
        if not cops:
            out[name] = (adv, [])
            continue
        _, polys = _depths(contours)
        is_outer = []
        for i in range(len(contours)):
            d = 0
            if polys[i] is not None:
                for j in range(len(contours)):
                    if j != i and polys[j] is not None and polys[j].covers(polys[i]):
                        d += 1
            is_outer.append(d % 2 == 0)
        cps = cmap_rev.get(name, [])
        skip = (adv == 0) or any(_is_mark_codepoint(cp) for cp in cps)
        final_ops = []
        for idx, (cops_i, pts, outer) in enumerate(zip(cops, contours, is_outer)):
            replaced = None
            if outer and not skip:
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                w, h = max(xs) - min(xs), max(ys) - min(ys)
                bw = w * h
                area = abs(_signed_area(pts))
                contains_other = any(
                    j != idx and polys[j] is not None and polys[idx] is not None
                    and polys[idx].contains(polys[j].representative_point())
                    for j in range(len(contours)))
                if (bw > 0 and not contains_other
                        and w < 0.24 * upm and h < 0.24 * upm
                        and 0.48 <= area / bw
                        and 0.5 <= (w / h if h else 9) <= 2.0):
                    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
                    replaced = rsquare_dot_ops(cx, cy, max(w, h) * DOT_SCALE)
            final_ops.append(replaced if replaced is not None else cops_i)
        # normalize winding: outer CW (negative area), hole CCW
        norm_ops = []
        for c_ops, outer in zip(final_ops, is_outer):
            pts = contours_from_ops(c_ops)
            a = _signed_area(pts[0]) if pts and pts[0] else 0.0
            if (outer and a > 0) or (not outer and a < 0):
                c_ops = reverse_contour_ops(c_ops)
            norm_ops.append(c_ops)
        out[name] = (adv, norm_ops)
    return out


def apply(font, glyphs):
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    for name, (adv, contours) in glyphs.items():
        pen = TTGlyphPen(None)
        for cops_i in contours:
            for op, args in cops_i:
                if op == "moveTo":
                    pen.moveTo(args[0])
                elif op == "lineTo":
                    pen.lineTo(args[0])
                elif op == "qCurveTo":
                    pen.qCurveTo(*args)
                elif op == "curveTo":
                    pen.curveTo(*args)
                elif op == "closePath":
                    pen.closePath()
                elif op == "endPath":
                    pen.endPath()
        g = pen.glyph()
        g.recalcBounds(glyf)
        glyf[name] = g
        lsb = int(round(g.xMin)) if getattr(g, "xMin", None) is not None else 0
        hmtx[name] = (adv, lsb)
    try:
        font["maxp"].recalc(font)
    except Exception:
        pass


def set_modern_names(font):
    """Conservative naming (proven to install everywhere):
    Windows-platform (3,1) records only; keep all other base records,
    update family/full/PS/typographic names + metadata strings."""
    nt = font["name"]
    vals = {
        1: "Behnam Modern",
        2: "Regular",
        4: "Behnam Modern Regular",
        6: "BehnamModern-Regular",
        3: "1.000;    ;BehnamModern-Regular",
        0: "Copyright 2026 The Behnam Project. Based on Vazirmatn by "
           "Saber Rastikerdar, licensed under the SIL Open Font License 1.1. "
           "Dot design by the Behnam Project.",
        5: "Version 1.000",
        9: "The Behnam Project",
        13: "https://openfontlicense.org",
        14: "This Font Software is licensed under the SIL Open Font License, "
            "Version 1.1. Derived from Vazirmatn (SIL OFL 1.1) with "
            "redesigned rounded-square dots.",
    }
    for nid, val in vals.items():
        nt.setName(val, nid, 3, 1, 0x409)
    # achVendID / fsSelection deliberately untouched (base values are
    # proven on Windows); only the version tag is aligned with ID 5.
    try:
        font["head"].fontRevision = 1.0
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.environ.get(
        "BEHNAM_BASE",
        "/tmp/base/static/vazirmatn-master/fonts/ttf/Vazirmatn-Regular.ttf"))
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "BehnamModern.ttf"))
    args = ap.parse_args()

    font = TTFont(args.base)
    glyphs = transform(font)
    apply(font, glyphs)
    set_modern_names(font)
    font.save(args.out)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
