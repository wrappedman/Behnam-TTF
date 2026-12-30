#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
بهنام — Behnam: Persian+Latin typeface, concept-sample generator (phase 0).

Four parametric design directions drawn from scratch with a shared
2048-unit grid (same UPM as Vazirmatn, so metrics stay comparable):

  1. modern   — Vazirmatn-inspired monolinear sans, rounded-square dots
  2. soft     — Dorost/Estedad-inspired, rounder terminals & dots, taller x-height
  3. classic  — Naskh-flavoured contrast (thick verticals / thin horizontals),
                diamond dots, sharp mitred joins, taller ascenders
  4. minimal  — geometric monolinear, lighter stroke, wider Latin

Every glyph is built from centre-line strokes buffered with shapely and
unioned into clean outlines, then compiled to TTF (glyf) with FontBuilder.
Arabic contextual forms (init/medi/fina) are wired with an fea string so
HarfBuzz / browsers shape Persian joining correctly.

These are *concept samples* for direction selection, not the final font:
the complete family (weights, full coverage, GPOS marks, proofreading
editions, WOFF/WOFF2 releases) is built after a direction is chosen.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import unary_union

UPM = 2048
EMPTY = Polygon()


# --------------------------------------------------------------------------
# Styles
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Style:
    cid: str                      # concept id
    family_fa: str
    family_en: str                # e.g. "Behnam Modern"
    accent: str                   # hex colour for specimens
    # strokes (2048 UPM)
    stroke: int                   # main stem thickness
    thin: int                     # horizontal stroke (contrast styles)
    dot: int                      # dot size
    dot_shape: str                # 'rsquare' | 'round' | 'diamond' | 'square'
    terminal: str                 # 'flat' | 'round'
    join_style: int               # shapely: 1 round, 2 mitre, 3 bevel
    # Persian metrics
    fa_tooth: int                 # top of teeth/bowls (ب س ...)
    fa_asc: int                   # ascender (ا ل ک ط ...)
    fa_desc: int                  # bottom of deep bowls (negative)
    fa_bearing: int = 115
    # Latin metrics
    cap: int = 1480
    xh: int = 1060
    asc_l: int = 1560
    desc_l: int = 480
    latin_w: float = 1.0          # proportion factor
    digit_w: int = 1240           # tabular figure advance (all scripts)
    fa_digit_h: int = 1080
    res: int = 7                  # buffer resolution (curve smoothness)

    @property
    def conn(self) -> float:
        """Y-centre of the baseline joining stroke (bottom sits on 0)."""
        return self.stroke / 2.0


STYLES = [
    Style(cid="modern", family_fa="بهنام مُدرن", family_en="Behnam Modern",
          accent="#0E7C7B", stroke=182, thin=182, dot=238,
          dot_shape="rsquare", terminal="flat", join_style=1,
          fa_tooth=620, fa_asc=1520, fa_desc=-980,
          cap=1480, xh=1060, asc_l=1580, desc_l=480, latin_w=1.00, res=14),
    Style(cid="soft", family_fa="بهنام نرم", family_en="Behnam Soft",
          accent="#E0704F", stroke=206, thin=206, dot=262,
          dot_shape="round", terminal="round", join_style=1,
          fa_tooth=675, fa_asc=1445, fa_desc=-885,
          cap=1445, xh=1145, asc_l=1520, desc_l=470, latin_w=1.02, res=14),
    Style(cid="classic", family_fa="بهنام اصیل", family_en="Behnam Classic",
          accent="#8A6D2F", stroke=196, thin=108, dot=250,
          dot_shape="diamond", terminal="flat", join_style=2,
          fa_tooth=565, fa_asc=1635, fa_desc=-1060,
          cap=1500, xh=1015, asc_l=1625, desc_l=500, latin_w=0.94,
          res=8),
    Style(cid="minimal", family_fa="بهنام مینیمال", family_en="Behnam Minimal",
          accent="#6C5CE7", stroke=140, thin=140, dot=196,
          dot_shape="square", terminal="flat", join_style=1,
          fa_tooth=600, fa_asc=1505, fa_desc=-930,
          cap=1465, xh=1085, asc_l=1565, desc_l=475, latin_w=1.07, res=14),
]


# --------------------------------------------------------------------------
# Geometry helpers
# --------------------------------------------------------------------------
def catmull(points, per=10, closed=False):
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 3:
        return pts
    if closed:
        ext = [pts[-1]] + pts + [pts[0], pts[1]]
        segs = [(ext[i], ext[i + 1], ext[i + 2], ext[i + 3])
                for i in range(len(pts))]
    else:
        ext = [pts[0]] + pts + [pts[-1]]
        segs = [(ext[i], ext[i + 1], ext[i + 2], ext[i + 3])
                for i in range(len(pts) - 1)]
    out = []
    for p0, p1, p2, p3 in segs:
        for j in range(per):
            t = j / per
            t2, t3 = t * t, t * t * t
            out.append((
                0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3),
                0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3),
            ))
    out.append(pts[0] if closed else pts[-1])
    return out


def ellipse_pts(cx, cy, rx, ry, n=28, a0=0.0, a1=360.0):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def arc_pts(cx, cy, rx, ry, a0, a1, n=16):
    return ellipse_pts(cx, cy, rx, ry, n=n, a0=a0, a1=a1)


def clean(geom):
    if geom is None or geom.is_empty:
        return EMPTY
    g = geom.buffer(0)
    if g.is_valid and g.area > 0:
        # light simplification keeps TrueType point counts sane
        try:
            gs = g.simplify(0.45, preserve_topology=True)
            if not gs.is_empty and gs.area > 0.9 * g.area:
                g = gs
        except Exception:
            pass
    return g


class Builder:
    """Collects shapely parts for one glyph and unions them."""

    def __init__(self, style: Style):
        self.S = style
        self.shapes = []

    def add(self, geom):
        if geom is not None and not geom.is_empty:
            self.shapes.append(geom)
        return self

    def finish(self):
        if not self.shapes:
            return EMPTY
        return clean(unary_union(self.shapes))

    # -- stroke primitives -------------------------------------------------
    def _cap(self, cap):
        if cap is not None:
            return cap
        return 1 if self.S.terminal == "round" else 2  # round | flat

    def stroke(self, pts, w=None, cap=None, join=None, smooth=False,
               closed=False, flat_caps=False):
        S = self.S
        w = S.stroke if w is None else w
        pts = [(float(x), float(y)) for x, y in pts]
        if smooth:
            pts = catmull(pts, closed=closed)
        elif closed:
            pts = pts + [pts[0]]
        if len(pts) < 2:
            return self
        c = 2 if flat_caps else self._cap(cap)
        j = S.join_style if join is None else join
        geom = LineString(pts).buffer(w / 2.0, cap_style=c, join_style=j,
                                      resolution=S.res)
        return self.add(geom)

    def curve(self, pts, w=None, closed=False, **kw):
        return self.stroke(pts, w=w, smooth=True, closed=closed, **kw)

    def seg_h(self, x0, x1, y, w=None, edge=False):
        """Horizontal bar (thin in contrast styles)."""
        w = self.S.thin if w is None else w
        return self.stroke([(x0, y), (x1, y)], w=w, flat_caps=True)

    def seg_v(self, x, y0, y1, w=None):
        w = self.S.stroke if w is None else w
        if self.S.terminal == "round":
            y0, y1 = y0 + w / 2.0, y1 - w / 2.0
        return self.stroke([(x, y0), (x, y1)], w=w, flat_caps=True)

    def rect(self, x0, x1, y0, y1):
        return self.add(Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))

    def fill(self, pts):
        return self.add(Polygon(pts))

    def ellipse(self, cx, cy, rx, ry):
        return self.add(Polygon(ellipse_pts(cx, cy, rx, ry)))

    def ring(self, cx, cy, rx, ry, w=None, n=28):
        w = self.S.stroke if w is None else w
        outer = Polygon(ellipse_pts(cx, cy, rx, ry, n=n))
        inner = Polygon(ellipse_pts(cx, cy, max(rx - w, 10), max(ry - w, 10), n=n))
        return self.add(outer.difference(inner))

    def teardrop(self, cx, top, bottom, rx, ring_w=None):
        """Pointed-top teardrop (ه / ۵). Ring if ring_w given."""
        cy = (top + bottom) / 2.0
        pts = catmull([(cx - rx * 0.25, top), (cx + rx, cy + (top - cy) * 0.25),
                       (cx + rx * 0.55, bottom + (top - bottom) * 0.12),
                       (cx, bottom), (cx - rx * 0.55, bottom + (top - bottom) * 0.12),
                       (cx - rx, cy + (top - cy) * 0.25)], closed=True)
        outer = Polygon(pts)
        if ring_w is None:
            return self.add(outer)
        ix0, iy0, ix1, iy1 = ring_w, ring_w * 0.9, 0, 0
        cx2, cy2 = cx, cy
        pts2 = catmull([(cx2 - (rx - ring_w * 1.15) * 0.25, top - ring_w * 1.25),
                        (cx2 + rx - ring_w, cy2 + (top - cy2) * 0.25),
                        (cx2 + (rx - ring_w) * 0.55, bottom + ring_w),
                        (cx2, bottom + ring_w * 1.1),
                        (cx2 - (rx - ring_w) * 0.55, bottom + ring_w),
                        (cx2 - rx + ring_w, cy2 + (top - cy2) * 0.25)],
                       closed=True)
        return self.add(outer.difference(Polygon(pts2)))

    def dot(self, cx, cy, size=None):
        S = self.S
        s = S.dot if size is None else size
        if S.dot_shape == "round":
            self.ellipse(cx, cy, s / 2.0, s / 2.0)
        elif S.dot_shape == "diamond":
            self.fill([(cx, cy + s * 0.72), (cx + s * 0.5, cy),
                       (cx, cy - s * 0.72), (cx - s * 0.5, cy)])
        elif S.dot_shape == "rsquare":
            k = s * 0.30
            h = s / 2.0
            self.fill([(cx - h + k, cy - h), (cx + h - k, cy - h),
                       (cx + h, cy - h + k), (cx + h, cy + h - k),
                       (cx + h - k, cy + h), (cx - h + k, cy + h),
                       (cx - h, cy + h - k), (cx - h, cy - h + k)])
        else:  # square
            h = s / 2.0
            self.rect(cx - h, cx + h, cy - h, cy + h)
        return self


def dots(b: Builder, cx, cy, count, layout="row", size=None):
    """Place 1/2/3 dots. layout: 'row' (⋯ modern) or 'tri' (traditional)."""
    S = b.S
    s = S.dot if size is None else size
    sp = s * (1.55 if layout == "row" else 1.45)
    if count == 1:
        b.dot(cx, cy, s)
    elif count == 2:
        b.dot(cx - sp / 2, cy, s); b.dot(cx + sp / 2, cy, s)
    elif count == 3:
        if layout == "tri":
            b.dot(cx, cy + s * 0.52, s)
            b.dot(cx - sp / 2, cy - s * 0.52, s)
            b.dot(cx + sp / 2, cy - s * 0.52, s)
        else:
            b.dot(cx - sp, cy, s); b.dot(cx, cy, s); b.dot(cx + sp, cy, s)


def boat(b: Builder, left, right, top, bottom=0.0):
    """Solid shallow boat body of ب پ ت ث (isolated/final)."""
    mid = (left + right) / 2.0
    arc = catmull([(right, top), (right - 26, bottom + (top - bottom) * 0.30),
                   (mid, bottom), (left + 26, bottom + (top - bottom) * 0.30),
                   (left, top)])
    b.fill([(left, top), (right, top)] + arc[1:][::-1][::-1])
    return b


def tooth(b: Builder, xr, xl, W, S: Style, entry=False, exit_=False):
    """Medial/initial tooth (ـبـ): stem pair + top bar + baseline connectors.

    entry = connector arrives from the right edge (x=W);
    exit_ = connector leaves to the left edge (x=0)."""
    T, conn = S.fa_tooth, S.conn
    if S.join_style == 2:  # mitred classic: separate bars for contrast
        b.seg_v(xr, conn, T)
        b.seg_v(xl, conn, T)
        b.seg_h(xl, xr, T - S.thin / 2.0)
        if entry:
            b.seg_h(xr, W, conn)
        if exit_:
            b.seg_h(0, xl, conn)
    else:
        pts = []
        if entry:
            pts.append((W, conn))
        pts += [(xr, conn), (xr, T), (xl, T), (xl, conn)]
        if exit_:
            pts.append((0, conn))
        b.stroke(pts, flat_caps=False)
    return b


def connector(b: Builder, x0, x1, y=None):
    return b.seg_h(x0, x1, S_conn(b, y) if y is None else y)


def S_conn(b: Builder, y=None):
    return b.S.conn if y is None else y


# --------------------------------------------------------------------------
# Persian / Arabic letters
# Each form returns (advance_width, Builder).  Visual RTL convention:
# entry connector touches the RIGHT edge (x=W), exit touches LEFT (x=0).
# --------------------------------------------------------------------------
def _alif(S, form):
    b = Builder(S); A, conn = S.fa_asc, S.conn
    if form == "fina":
        W, x = 1020, 350
        b.seg_v(x, 0, A); b.seg_h(x, W, conn)
    else:
        W, x = 640, 320
        b.seg_v(x, 0, A)
    return W, b


def _madda(b, x, y):
    b.curve([(x - 205, y), (x - 60, y + 95), (x + 80, y - 20), (x + 215, y + 80)],
            w=int(b.S.thin * 0.85))


def _hamza(b, cx, cy, scale=1.0):
    S = b.S; r = 185 * scale
    b.ring(cx, cy, r, r * 0.95, w=S.stroke * 0.92)
    b.curve([(cx - r * 0.5, cy - r * 0.65), (cx - r * 0.95, cy - r * 1.15)],
            w=S.stroke * 0.92)


def _beh_family(S, form, ndots, dotpos, dots3="row"):
    """ب پ ت ث — boat (iso/fina) / tooth (init/medi)."""
    b = Builder(S); T, conn, sb = S.fa_tooth, S.conn, S.fa_bearing
    if form in ("iso", "fina"):
        W = 1500 if form == "iso" else 1920
        right = W - sb if form == "iso" else W - 560
        left = sb + 20
        boat(b, left, right, T)
        if form == "fina":
            b.seg_h(right - 120, W, conn)
        cx = (left + right) / 2.0
        if dotpos == "below":
            dots(b, cx, -330, ndots, layout=dots3 if ndots == 3 else "row")
        else:
            dots(b, cx, T + 330, ndots, layout=dots3 if ndots == 3 else "row")
    else:
        W = 1180 if form == "init" else 1500
        xr = W - 340; xl = xr - 450
        tooth(b, xr, xl, W, S, entry=(form == "medi"), exit_=True)
        cx = (xr + xl) / 2.0
        if dotpos == "below":
            dots(b, cx, -330, ndots, layout=dots3 if ndots == 3 else "row")
        else:
            dots(b, cx, T + 330, ndots, layout=dots3 if ndots == 3 else "row")
    return W, b


def _jeem_body(b, S, W, right, left):
    """Deep wide scoop of ج چ ح خ isolated/final: top arm sweeps left to a
    cusp, then the bowl descends and ends pointing right at the baseline."""
    T, D, s = S.fa_tooth, S.fa_desc, S.stroke
    mid = (left + right) / 2.0
    b.curve([(right, T), (mid + 190, T * 0.74), (left + 175, T * 0.40),
             (left + 260, -170), (mid - 300, D + s * 0.5),
             (mid + 300, D + s * 0.5), (right - 340, -360),
             (right - 150, -120), (right - 85, T * 0.05)])


def _jeem_hook(b, S, W, form):
    """Initial/medial hook of ج چ ح خ (small dip below the join line)."""
    T, conn = S.fa_tooth, S.conn
    xr, xl = W - 360, 360
    mid = (xr + xl) / 2.0
    pts = []
    if form == "medi":
        pts += [(W, conn), (xr, conn)]
    pts += [(xr, T * 0.58), (mid + 70, -30), (mid - 50, -200),
            (xl + 40, -130), (xl, conn), (0, conn)]
    b.curve(pts)
    return mid


def _jeem_family(S, form, variant):
    """variant: 'jeem' ج | 'che' چ | 'he' ح | 'khe' خ"""
    b = Builder(S); T = S.fa_tooth
    if form in ("iso", "fina"):
        W = 1580 if form == "iso" else 2020
        sb = S.fa_bearing
        right = W - sb if form == "iso" else W - 560
        left = sb + 25
        _jeem_body(b, S, W, right, left)
        if form == "fina":
            b.seg_h(right - 180, W, S.conn)
        mid = (left + right) / 2.0
        if variant == "jeem":
            b.dot(mid + 60, -210)
        elif variant == "che":
            dots(b, mid + 160, T + 350, 3, layout="row")
        elif variant == "khe":
            b.dot(right - 170, T + 330)
    else:
        W = 1220 if form == "init" else 1560
        mid = _jeem_hook(b, S, W, form)
        if variant == "jeem":
            b.dot(mid + 10, T * 0.42)
        elif variant == "che":
            dots(b, mid + 20, T + 300, 3, layout="row")
        elif variant == "khe":
            b.dot(mid + 20, T + 300)
    return W, b


def _dal(S, form, dotted):
    b = Builder(S); T, conn, sb = S.fa_tooth, S.conn, S.fa_bearing
    W = 1420 if form == "iso" else 1860
    right = W - sb if form == "iso" else W - 540
    left = sb + 25
    mid = (left + right) / 2.0
    b.stroke([(right, T), (left + 330, T), (left + 150, T * 0.52),
              (left + 75, conn + 70)])
    if form == "fina":
        b.seg_h(left + 160, W, conn)
    if dotted:
        b.dot(mid + 110, T + 330)
    return W, b


def _reh_family(S, form, variant):
    """ر ز ژ — descending hook (bottom at ~62% of deep-bowl depth)."""
    b = Builder(S); T, conn, sb = S.fa_tooth, S.conn, S.fa_bearing
    D = S.fa_desc * 0.62
    W = 1180 if form == "iso" else 1620
    right = W - sb if form == "iso" else W - 540
    left = sb + 25
    mid = (left + right) / 2.0
    b.curve([(right, T * 0.95), (right - 90, T * 0.55), (mid + 40, T * 0.10),
             (left + 230, -230), (left + 90, -430),
             (left + 55, D + 70)])
    if form == "fina":
        b.seg_h(mid + 60, W, conn)
    if variant == "zay":
        b.dot(mid + 80, T + 330)
    elif variant == "zhe":
        dots(b, mid + 80, T + 350, 3, layout="row")
    return W, b


def _teeth(b, S, xr, xl, W, entry, exit_, tail=False, n=3):
    """Three vertical teeth of س ش standing on the baseline join bar."""
    T, conn = S.fa_tooth, S.conn
    x0 = 0 if exit_ else xl
    x1 = W if entry else xr
    b.seg_h(x0, x1, conn)
    for i in range(n):
        x = xr - (xr - xl) * i / (n - 1)
        b.seg_v(x, conn, T)
    if tail:
        b.curve([(xl, conn), (xl - 150, -175), (xl - 60, -370)])


def _seen_family(S, form, dotted):
    b = Builder(S); T, sb = S.fa_tooth, S.fa_bearing
    if form == "iso":
        W, xr, xl = 1980, 1980 - sb - 60, 460
        _teeth(b, S, xr, xl, W, False, False, tail=True)
    elif form == "fina":
        W, xr, xl = 1980, 1980 - 620, 460
        _teeth(b, S, xr, xl, W, True, False, tail=True)
    elif form == "init":
        W, xr, xl = 1720, 1720 - sb - 60, 380
        _teeth(b, S, xr, xl, W, False, True)
    else:
        W, xr, xl = 2120, 2120 - sb - 60, 380
        _teeth(b, S, xr, xl, W, True, True)
    if dotted:
        dots(b, (xr + xl) / 2.0, T + 350, 3, layout="tri")
    return W, b


def left_tail_x(W):
    return W * 0.16


def _head_tail(b, S, W, cx, cy, tail_kind, entry):
    """Loop head + tail for ص ض ع غ (tail_kind 'saad'|'ayn')."""
    T, D, conn = S.fa_tooth, S.fa_desc, S.conn
    rx, ry = 275, 255
    b.ring(cx, cy, rx, ry)
    if entry:
        b.seg_h(cx + rx - 90, W, conn)
    if tail_kind == "saad":
        b.curve([(cx - 130, cy - 150), (cx - 370, 40), (cx - 550, -170),
                 (W * 0.20, -420), (W * 0.38, D * 0.82), (W * 0.56, D * 0.66)])
    else:
        b.curve([(cx - 130, cy - 150), (cx - 420, -20), (left_tail_x(W), -260),
                 (W * 0.34, D * 0.95), (W * 0.52, D * 0.72)])


def _saad_family(S, form, variant):
    """ص ض ع غ"""
    b = Builder(S); T = S.fa_tooth
    kind = "saad" if variant in ("saad", "zaad") else "ayn"
    dotted = variant in ("zaad", "ghayn")
    if form in ("iso", "fina"):
        W = 1680 if form == "iso" else 2080
        cx = W - 460 if form == "iso" else W - 760
        cy = T * 0.64
        # tail x-positions are relative to W; keep tail inside advance
        _head_tail(b, S, W, cx, cy, kind, entry=(form == "fina"))
        if dotted:
            b.dot(cx, cy + 500)
    else:
        W = 1120 if form == "init" else 1480
        cx = W - 450 if form == "init" else W / 2.0 + 60
        cy = S.conn + 245
        b.ring(cx, cy, 265, 240)
        b.seg_h(0, cx - 210, S.conn)
        if form == "medi":
            b.seg_h(cx + 210, W, S.conn)
        if dotted:
            b.dot(cx, cy + 470)
    return W, b


def _ta(S, form, variant):
    """ط ظ — tall stem with baseline foot."""
    b = Builder(S); A, conn = S.fa_asc, S.conn
    W = 1460 if form == "iso" else 1960
    if form == "init":
        W = 1360
    elif form == "medi":
        W = 1760
    stem = W - 420 if form in ("iso", "init") else W - 760
    b.seg_v(stem, 0, A)
    # foot: from stem base sweeping left along baseline, slight upturn
    b.curve([(stem, conn + 210), (stem - 250, conn + 15),
             (stem - 480, conn + 10), (stem - 600, conn + 130)])
    if form == "fina":
        b.seg_h(stem, W, conn)
    elif form == "init":
        b.seg_h(0, stem - 520, conn)
    elif form == "medi":
        b.seg_h(stem, W, conn); b.seg_h(0, stem - 520, conn)
    if variant == "za":
        b.dot(stem, A + 300)
    return W, b


def _fa_family(S, form, variant):
    """ف ق — loop on baseline; ق has two dots + descending tail."""
    b = Builder(S); T, conn = S.fa_tooth, S.conn
    tail = (variant == "qaf")
    if form in ("iso", "fina"):
        W = 1220 if form == "iso" else 1660
        cx = W / 2.0 if form == "iso" else W - 640
        cy = T * 0.60
        b.ring(cx, cy, 285, 275)
        if form == "fina":
            b.seg_h(cx + 200, W, conn)
        if tail:
            b.curve([(cx - 170, cy - 180), (cx - 330, -120),
                     (cx - 420, S.fa_desc * 0.55)])
        if variant == "qaf":
            dots(b, cx, cy + 510, 2)
        else:
            b.dot(cx, cy + 500)
    else:
        W = 1120 if form == "init" else 1480
        cx = W - 450 if form == "init" else W / 2.0 + 40
        cy = conn + 250
        b.ring(cx, cy, 265, 245)
        b.seg_h(0, cx - 210, conn)
        if form == "medi":
            b.seg_h(cx + 210, W, conn)
        if variant == "qaf":
            dots(b, cx, cy + 480, 2)
        else:
            b.dot(cx, cy + 470)
    return W, b


def _kaf(S, form, gapped):
    b = Builder(S); T, A, conn, sb = S.fa_tooth, S.fa_asc, S.conn, S.fa_bearing
    if form == "iso":
        W, stem = 1560, 1560 - 330
    elif form == "fina":
        W, stem = 1980, 1980 - 680
    elif form == "init":
        W, stem = 1460, 1460 - 330
    else:
        W, stem = 1860, 1860 - 680
    left = sb + 15
    b.seg_v(stem, 0, A)
    # upper hook arm branching left from the top of the stem
    b.curve([(stem, A * 0.98), (stem - 200, A * 0.86), (stem - 305, A * 0.70)],
            w=int(S.stroke * 0.85))
    # main diagonal arm sweeping down-left, ending mid-height at the left
    b.curve([(stem - 30, A * 0.68), (stem - 330, T * 1.08),
             (left + 220, T * 0.78), (left + 185, T * 0.48)])
    if gapped:  # گ horn above the upper arm
        b.curve([(stem - 350, A * 1.02), (stem - 175, A * 1.13),
                 (stem + 30, A * 1.04)], w=int(S.stroke * 0.8))
    if form == "fina":
        b.seg_h(stem, W, conn)
    elif form == "init":
        b.seg_h(0, left + 150, conn)
    elif form == "medi":
        b.seg_h(stem, W, conn); b.seg_h(0, left + 150, conn)
    return W, b


def _lam(S, form):
    b = Builder(S); A, conn = S.fa_asc, S.conn
    if form == "iso":
        W, stem = 1180, 1180 - 330
    elif form == "fina":
        W, stem = 1600, 1600 - 680
    elif form == "init":
        W, stem = 1380, 1380 - 330
    else:
        W, stem = 1780, 1780 - 680
    b.seg_v(stem, 0, A)
    b.curve([(stem, conn + 190), (stem - 270, conn), (stem - 470, conn + 20),
             (stem - 560, conn + 140)])
    if form == "fina":
        b.seg_h(stem, W, conn)
    elif form == "init":
        b.seg_h(0, stem - 460, conn)
    elif form == "medi":
        b.seg_h(stem, W, conn); b.seg_h(0, stem - 460, conn)
    return W, b


def _meem(S, form):
    b = Builder(S); T, D, conn = S.fa_tooth, S.fa_desc, S.conn
    if form in ("iso", "fina"):
        W = 1300 if form == "iso" else 1740
        cx = W - 400 if form == "iso" else W - 740
        cy = T * 0.60
        b.ring(cx, cy, 275, 255)
        b.curve([(cx - 245, cy - 90), (cx - 330, -160),
                 (cx - 365, D * 0.66), (cx - 575, D * 0.62)])
        if form == "fina":
            b.seg_h(cx + 190, W, conn)
    else:
        W = 1120 if form == "init" else 1480
        cx = W - 450 if form == "init" else W / 2.0 + 50
        cy = conn + 245
        b.ring(cx, cy, 260, 240)
        b.seg_h(0, cx - 205, conn)
        if form == "medi":
            b.seg_h(cx + 205, W, conn)
    return W, b


def _noon(S, form, dots_below=0):
    b = Builder(S); T, D, conn, sb = S.fa_tooth, S.fa_desc, S.conn, S.fa_bearing
    if form in ("iso", "fina"):
        W = 1560 if form == "iso" else 2000
        right = W - sb if form == "iso" else W - 560
        left = sb + 25
        mid = (left + right) / 2.0
        depth = D * (0.62 if dots_below == 0 else 0.55)
        by = depth + S.stroke * 0.5
        b.curve([(right, T), (right - 170, T * 0.80), (mid + 310, -40),
                 (mid + 320, by), (mid - 320, by), (mid - 310, -40),
                 (left + 170, T * 0.80), (left, T)])
        if form == "fina":
            b.seg_h(right - 140, W, conn)
        if dots_below:
            dots(b, mid, depth - 300, 2)
    else:  # ن init/medi: shallow dip under the join line
        W = 1260 if form == "init" else 1620
        xr, xl = W - 380, 380
        mid = (xr + xl) / 2.0
        pts = []
        if form == "medi":
            pts.append((W, conn))
        pts += [(xr, conn), (xr - 80, -120), (mid, -265), (xl + 80, -120),
                (xl, conn), (0, conn)]
        b.curve(pts)
        if dots_below:
            dots(b, mid, -560, 2)
    return W, b


def _heh(S, form, dotted=False):
    b = Builder(S); T, conn = S.fa_tooth, S.conn
    if form in ("iso", "fina"):
        W = 1150 if form == "iso" else 1580
        cx = W / 2.0 if form == "iso" else W - 610
        top = T * 1.18; bottom = -10
        b.teardrop(cx, top, bottom, 345, ring_w=S.stroke)
        if form == "fina":
            b.seg_h(cx + 250, W, conn)
            b.curve([(cx - 210, 140), (cx - 340, -30), (cx - 370, -195)])
        if dotted:
            dots(b, cx, top + 300, 2)
    else:
        W = 1180 if form == "init" else 1540
        cx = W - 470 if form == "init" else W / 2.0 + 40
        cy = conn + 215
        b.ring(cx, cy, 335, 218)
        b.seg_h(0, cx - 280, conn)
        if form == "medi":
            b.seg_h(cx + 280, W, conn)
        if dotted:
            dots(b, cx, cy + 450, 2)
    return W, b


def _waw_body(b, S, W, cx, with_hamza=False):
    T, conn = S.fa_tooth, S.conn
    cy = T * 0.62
    b.ring(cx, cy, 255, 240)
    b.curve([(cx - 160, cy - 160), (cx - 330, cy - 330), (cx - 435, -90),
             (cx - 415, -305)])
    if with_hamza:
        _hamza(b, cx + 30, cy + 480, scale=0.9)
    return b


def _waw(S, form, hamza=False):
    b = Builder(S)
    W = 1240 if form == "iso" else 1680
    cx = W - 410 if form == "iso" else W - 720
    _waw_body(b, S, W, cx, with_hamza=hamza)
    if form == "fina":
        b.seg_h(cx + 180, W, S.conn)
    return W, b


def _yeh(S, form, arabic=False):
    """ی (06CC) and ي (064A): bowl isolated/final, tooth medial/initial."""
    if form in ("iso", "fina"):
        return _noon(S, form, dots_below=2)
    b = Builder(S)
    W = 1180 if form == "init" else 1500
    xr, xl = W - 340, W - 790
    tooth(b, xr, xl, W, S, entry=(form == "medi"), exit_=True)
    dots(b, (xr + xl) / 2.0, -330, 2)
    return W, b


def _alef_madda(S, form):
    W, b = _alif(S, form)
    x = 350 if form == "fina" else 320
    _madda(b, x, S.fa_asc + 190)
    return W, b


def _alef_hamza(S, form, below=False):
    W, b = _alif(S, form)
    x = 350 if form == "fina" else 320
    if below:
        _hamza(b, x, -330, scale=0.85)
    else:
        _hamza(b, x, S.fa_asc + 320, scale=0.95)
    return W, b


def _hamza_letter(S, form):
    b = Builder(S)
    W, cx, cy = 860, 430, S.fa_tooth * 0.72
    b.ring(cx, cy, 200, 190, w=S.stroke * 0.9)
    b.curve([(cx - 110, cy - 120), (cx - 240, cy - 260)], w=S.stroke * 0.9)
    return W, b


def _yeh_hamza(S, form):
    """ئ — yeh tooth/bowl carrying a hamza instead of dots."""
    b = Builder(S); T, conn = S.fa_tooth, S.conn
    if form in ("iso", "fina"):
        W, b2 = _noon(S, form, dots_below=0)
        # rebuild with hamza on top of the bowl's right arm
        _hamza(b2, W - 560, T + 330, scale=0.9)
        return W, b2
    W = 1180 if form == "init" else 1500
    xr, xl = W - 340, W - 790
    tooth(b, xr, xl, W, S, entry=(form == "medi"), exit_=True)
    _hamza(b, (xr + xl) / 2.0, T + 340, scale=0.92)
    return W, b


def _alef_maksura(S, form):
    """ى — bowl without dots (isolated/final only)."""
    return _noon(S, form if form in ("iso", "fina") else "fina", dots_below=0)


# Letter registry: (codepoint, glyph-name, join class, {form: fn})
# join: 'D' dual-joining, 'R' right-joining (fina+iso only), 'U' non-joining
def letter_specs():
    S = None  # placeholder; builders receive style at call time
    return [
        (0x0627, "uni0627", "R", {"iso": lambda s, f: _alif(s, f),
                                  "fina": lambda s, f: _alif(s, f)}),
        (0x0622, "uni0622", "R", {"iso": lambda s, f: _alef_madda(s, f),
                                  "fina": lambda s, f: _alef_madda(s, f)}),
        (0x0623, "uni0623", "R", {"iso": lambda s, f: _alef_hamza(s, f),
                                  "fina": lambda s, f: _alef_hamza(s, f)}),
        (0x0625, "uni0625", "R", {"iso": lambda s, f: _alef_hamza(s, f, below=True),
                                  "fina": lambda s, f: _alef_hamza(s, f, below=True)}),
        (0x0621, "uni0621", "U", {"iso": lambda s, f: _hamza_letter(s, f)}),
        (0x0624, "uni0624", "R", {"iso": lambda s, f: _waw(s, f, hamza=True),
                                  "fina": lambda s, f: _waw(s, f, hamza=True)}),
        (0x0626, "uni0626", "D", {"iso": lambda s, f: _yeh_hamza(s, f),
                                  "fina": lambda s, f: _yeh_hamza(s, f),
                                  "init": lambda s, f: _yeh_hamza(s, f),
                                  "medi": lambda s, f: _yeh_hamza(s, f)}),
        (0x0628, "uni0628", "D", {"iso": lambda s, f: _beh_family(s, f, 1, "below"),
                                  "fina": lambda s, f: _beh_family(s, f, 1, "below"),
                                  "init": lambda s, f: _beh_family(s, f, 1, "below"),
                                  "medi": lambda s, f: _beh_family(s, f, 1, "below")}),
        (0x067E, "uni067E", "D", {"iso": lambda s, f: _beh_family(s, f, 3, "below", "row"),
                                  "fina": lambda s, f: _beh_family(s, f, 3, "below", "row"),
                                  "init": lambda s, f: _beh_family(s, f, 3, "below", "row"),
                                  "medi": lambda s, f: _beh_family(s, f, 3, "below", "row")}),
        (0x062A, "uni062A", "D", {"iso": lambda s, f: _beh_family(s, f, 2, "above"),
                                  "fina": lambda s, f: _beh_family(s, f, 2, "above"),
                                  "init": lambda s, f: _beh_family(s, f, 2, "above"),
                                  "medi": lambda s, f: _beh_family(s, f, 2, "above")}),
        (0x062B, "uni062B", "D", {"iso": lambda s, f: _beh_family(s, f, 3, "above", "tri"),
                                  "fina": lambda s, f: _beh_family(s, f, 3, "above", "tri"),
                                  "init": lambda s, f: _beh_family(s, f, 3, "above", "tri"),
                                  "medi": lambda s, f: _beh_family(s, f, 3, "above", "tri")}),
        (0x062C, "uni062C", "D", {"iso": lambda s, f: _jeem_family(s, f, "jeem"),
                                  "fina": lambda s, f: _jeem_family(s, f, "jeem"),
                                  "init": lambda s, f: _jeem_family(s, f, "jeem"),
                                  "medi": lambda s, f: _jeem_family(s, f, "jeem")}),
        (0x0686, "uni0686", "D", {"iso": lambda s, f: _jeem_family(s, f, "che"),
                                  "fina": lambda s, f: _jeem_family(s, f, "che"),
                                  "init": lambda s, f: _jeem_family(s, f, "che"),
                                  "medi": lambda s, f: _jeem_family(s, f, "che")}),
        (0x062D, "uni062D", "D", {"iso": lambda s, f: _jeem_family(s, f, "he"),
                                  "fina": lambda s, f: _jeem_family(s, f, "he"),
                                  "init": lambda s, f: _jeem_family(s, f, "he"),
                                  "medi": lambda s, f: _jeem_family(s, f, "he")}),
        (0x062E, "uni062E", "D", {"iso": lambda s, f: _jeem_family(s, f, "khe"),
                                  "fina": lambda s, f: _jeem_family(s, f, "khe"),
                                  "init": lambda s, f: _jeem_family(s, f, "khe"),
                                  "medi": lambda s, f: _jeem_family(s, f, "khe")}),
        (0x062F, "uni062F", "R", {"iso": lambda s, f: _dal(s, f, False),
                                  "fina": lambda s, f: _dal(s, f, False)}),
        (0x0630, "uni0630", "R", {"iso": lambda s, f: _dal(s, f, True),
                                  "fina": lambda s, f: _dal(s, f, True)}),
        (0x0631, "uni0631", "R", {"iso": lambda s, f: _reh_family(s, f, "reh"),
                                  "fina": lambda s, f: _reh_family(s, f, "reh")}),
        (0x0632, "uni0632", "R", {"iso": lambda s, f: _reh_family(s, f, "zay"),
                                  "fina": lambda s, f: _reh_family(s, f, "zay")}),
        (0x0698, "uni0698", "R", {"iso": lambda s, f: _reh_family(s, f, "zhe"),
                                  "fina": lambda s, f: _reh_family(s, f, "zhe")}),
        (0x0633, "uni0633", "D", {"iso": lambda s, f: _seen_family(s, f, False),
                                  "fina": lambda s, f: _seen_family(s, f, False),
                                  "init": lambda s, f: _seen_family(s, f, False),
                                  "medi": lambda s, f: _seen_family(s, f, False)}),
        (0x0634, "uni0634", "D", {"iso": lambda s, f: _seen_family(s, f, True),
                                  "fina": lambda s, f: _seen_family(s, f, True),
                                  "init": lambda s, f: _seen_family(s, f, True),
                                  "medi": lambda s, f: _seen_family(s, f, True)}),
        (0x0635, "uni0635", "D", {"iso": lambda s, f: _saad_family(s, f, "saad"),
                                  "fina": lambda s, f: _saad_family(s, f, "saad"),
                                  "init": lambda s, f: _saad_family(s, f, "saad"),
                                  "medi": lambda s, f: _saad_family(s, f, "saad")}),
        (0x0636, "uni0636", "D", {"iso": lambda s, f: _saad_family(s, f, "zaad"),
                                  "fina": lambda s, f: _saad_family(s, f, "zaad"),
                                  "init": lambda s, f: _saad_family(s, f, "zaad"),
                                  "medi": lambda s, f: _saad_family(s, f, "zaad")}),
        (0x0637, "uni0637", "D", {"iso": lambda s, f: _ta(s, f, "ta"),
                                  "fina": lambda s, f: _ta(s, f, "ta"),
                                  "init": lambda s, f: _ta(s, f, "ta"),
                                  "medi": lambda s, f: _ta(s, f, "ta")}),
        (0x0638, "uni0638", "D", {"iso": lambda s, f: _ta(s, f, "za"),
                                  "fina": lambda s, f: _ta(s, f, "za"),
                                  "init": lambda s, f: _ta(s, f, "za"),
                                  "medi": lambda s, f: _ta(s, f, "za")}),
        (0x0639, "uni0639", "D", {"iso": lambda s, f: _saad_family(s, f, "ayn"),
                                  "fina": lambda s, f: _saad_family(s, f, "ayn"),
                                  "init": lambda s, f: _saad_family(s, f, "ayn"),
                                  "medi": lambda s, f: _saad_family(s, f, "ayn")}),
        (0x063A, "uni063A", "D", {"iso": lambda s, f: _saad_family(s, f, "ghayn"),
                                  "fina": lambda s, f: _saad_family(s, f, "ghayn"),
                                  "init": lambda s, f: _saad_family(s, f, "ghayn"),
                                  "medi": lambda s, f: _saad_family(s, f, "ghayn")}),
        (0x0641, "uni0641", "D", {"iso": lambda s, f: _fa_family(s, f, "fa"),
                                  "fina": lambda s, f: _fa_family(s, f, "fa"),
                                  "init": lambda s, f: _fa_family(s, f, "fa"),
                                  "medi": lambda s, f: _fa_family(s, f, "fa")}),
        (0x0642, "uni0642", "D", {"iso": lambda s, f: _fa_family(s, f, "qaf"),
                                  "fina": lambda s, f: _fa_family(s, f, "qaf"),
                                  "init": lambda s, f: _fa_family(s, f, "qaf"),
                                  "medi": lambda s, f: _fa_family(s, f, "qaf")}),
        (0x06A9, "uni06A9", "D", {"iso": lambda s, f: _kaf(s, f, False),
                                  "fina": lambda s, f: _kaf(s, f, False),
                                  "init": lambda s, f: _kaf(s, f, False),
                                  "medi": lambda s, f: _kaf(s, f, False)}),
        (0x0643, "uni0643", "D", {"iso": lambda s, f: _kaf(s, f, False),
                                  "fina": lambda s, f: _kaf(s, f, False),
                                  "init": lambda s, f: _kaf(s, f, False),
                                  "medi": lambda s, f: _kaf(s, f, False)}),
        (0x06AF, "uni06AF", "D", {"iso": lambda s, f: _kaf(s, f, True),
                                  "fina": lambda s, f: _kaf(s, f, True),
                                  "init": lambda s, f: _kaf(s, f, True),
                                  "medi": lambda s, f: _kaf(s, f, True)}),
        (0x0644, "uni0644", "D", {"iso": lambda s, f: _lam(s, f),
                                  "fina": lambda s, f: _lam(s, f),
                                  "init": lambda s, f: _lam(s, f),
                                  "medi": lambda s, f: _lam(s, f)}),
        (0x0645, "uni0645", "D", {"iso": lambda s, f: _meem(s, f),
                                  "fina": lambda s, f: _meem(s, f),
                                  "init": lambda s, f: _meem(s, f),
                                  "medi": lambda s, f: _meem(s, f)}),
        (0x0646, "uni0646", "D", {"iso": lambda s, f: _noon(s, f, 0),
                                  "fina": lambda s, f: _noon(s, f, 0),
                                  "init": lambda s, f: _noon(s, f, 0),
                                  "medi": lambda s, f: _noon(s, f, 0)}),
        (0x0647, "uni0647", "D", {"iso": lambda s, f: _heh(s, f, False),
                                  "fina": lambda s, f: _heh(s, f, False),
                                  "init": lambda s, f: _heh(s, f, False),
                                  "medi": lambda s, f: _heh(s, f, False)}),
        (0x0629, "uni0629", "D", {"iso": lambda s, f: _heh(s, f, True),
                                  "fina": lambda s, f: _heh(s, f, True),
                                  "init": lambda s, f: _heh(s, f, True),
                                  "medi": lambda s, f: _heh(s, f, True)}),
        (0x0648, "uni0648", "R", {"iso": lambda s, f: _waw(s, f, False),
                                  "fina": lambda s, f: _waw(s, f, False)}),
        (0x06CC, "uni06CC", "D", {"iso": lambda s, f: _yeh(s, f),
                                  "fina": lambda s, f: _yeh(s, f),
                                  "init": lambda s, f: _yeh(s, f),
                                  "medi": lambda s, f: _yeh(s, f)}),
        (0x064A, "uni064A", "D", {"iso": lambda s, f: _yeh(s, f, arabic=True),
                                  "fina": lambda s, f: _yeh(s, f, arabic=True),
                                  "init": lambda s, f: _yeh(s, f, arabic=True),
                                  "medi": lambda s, f: _yeh(s, f, arabic=True)}),
        (0x0649, "uni0649", "R", {"iso": lambda s, f: _alef_maksura(s, f),
                                  "fina": lambda s, f: _alef_maksura(s, f)}),
    ]


# --------------------------------------------------------------------------
# Latin letters (humanist sans skeletons, buffered)
# --------------------------------------------------------------------------
_LATIN_W = {
    'A': 1280, 'B': 1220, 'C': 1280, 'D': 1340, 'E': 1140, 'F': 1080,
    'G': 1360, 'H': 1380, 'I': 620, 'J': 880, 'K': 1280, 'L': 1100,
    'M': 1640, 'N': 1420, 'O': 1380, 'P': 1200, 'Q': 1400, 'R': 1260,
    'S': 1180, 'T': 1220, 'U': 1360, 'V': 1280, 'W': 1780, 'X': 1260,
    'Y': 1240, 'Z': 1200,
    'a': 1180, 'b': 1200, 'c': 1060, 'd': 1200, 'e': 1140, 'f': 680,
    'g': 1200, 'h': 1240, 'i': 560, 'j': 560, 'k': 1140, 'l': 560,
    'm': 1780, 'n': 1240, 'o': 1180, 'p': 1200, 'q': 1200, 'r': 820,
    's': 1020, 't': 780, 'u': 1240, 'v': 1140, 'w': 1560, 'x': 1120,
    'y': 1140, 'z': 1040,
    '0': 1240, '1': 1240, '2': 1240, '3': 1240, '4': 1240, '5': 1240,
    '6': 1240, '7': 1240, '8': 1240, '9': 1240,
}


def _lat(S, ch):
    """Return (advance, geom) for a basic Latin letter/digit."""
    b = Builder(S)
    f = S.latin_w
    W = int(_LATIN_W[ch] * f)
    bear = 105 * f
    l, r = bear, W - bear
    m = (l + r) / 2.0
    C, X, A, Dd = S.cap, S.xh, S.asc_l, -S.desc_l
    s = S.stroke
    if ch.isupper():
        top = C
    elif ch in "bdfhklt":
        top = A
    elif ch in "gjpqy":
        top = X
    else:
        top = X

    def bowl(x0, x1, y0, y1):
        b.ring((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2)

    if ch == 'A':
        b.stroke([(l, 0), (m, C), (r, 0)])
        b.seg_h(m - (r - l) * 0.21, m + (r - l) * 0.21, C * 0.34)
    elif ch == 'B':
        b.seg_v(l + s / 2, 0, C)
        b.curve([(l, C), (r - 90, C * 0.88), (r - 60, C * 0.66), (l, C * 0.52)])
        b.curve([(l, C * 0.52), (r - 30, C * 0.40), (r - 70, C * 0.13), (l, 0)])
    elif ch == 'C':
        b.stroke(arc_pts(m, C / 2, (r - l) / 2, C / 2, 48, 312, n=20), smooth=True)
    elif ch == 'D':
        b.seg_v(l + s / 2, 0, C)
        b.curve([(l, C), (r - 140, C * 0.84), (r - 40, C * 0.5),
                 (r - 140, C * 0.16), (l, 0)])
    elif ch == 'E':
        b.seg_v(l + s / 2, 0, C); b.seg_h(l, r, C - S.thin / 2); b.seg_h(l, m + (r - l) * 0.22, C * 0.5)
        b.seg_h(l, r, S.thin / 2)
    elif ch == 'F':
        b.seg_v(l + s / 2, 0, C); b.seg_h(l, r, C - S.thin / 2); b.seg_h(l, m + (r - l) * 0.2, C * 0.5)
    elif ch == 'G':
        b.stroke(arc_pts(m, C / 2, (r - l) / 2, C / 2, 48, 312, n=20), smooth=True)
        b.seg_h(m + 30, r, C * 0.46); b.seg_v(r - s / 2, C * 0.46, C * 0.12)
    elif ch == 'H':
        b.seg_v(l + s / 2, 0, C); b.seg_v(r - s / 2, 0, C); b.seg_h(l, r, C * 0.5)
    elif ch == 'I':
        b.seg_v(m, 0, C); b.seg_h(l, r, C - S.thin / 2); b.seg_h(l, r, S.thin / 2)
    elif ch == 'J':
        b.curve([(r - s / 2, C), (r - s / 2, C * 0.28), (m + 60, 30),
                 (l + 140, C * 0.10)])
        b.seg_h(l, m + 90, C - S.thin / 2)
    elif ch == 'K':
        b.seg_v(l + s / 2, 0, C)
        b.stroke([(m + 40, C * 0.52), (r, C)])
        b.stroke([(m + 10, C * 0.60), (r, 0)])
    elif ch == 'L':
        b.seg_v(l + s / 2, 0, C); b.seg_h(l, r, S.thin / 2)
    elif ch == 'M':
        b.seg_v(l + s / 2, 0, C); b.seg_v(r - s / 2, 0, C)
        b.stroke([(l + s / 2, C), (m, C * 0.42), (r - s / 2, C)])
    elif ch == 'N':
        b.seg_v(l + s / 2, 0, C); b.seg_v(r - s / 2, 0, C)
        b.stroke([(l + s / 2, C), (r - s / 2, 0)])
    elif ch == 'O':
        bowl(l, r, 0, C)
    elif ch == 'P':
        b.seg_v(l + s / 2, 0, C)
        b.curve([(l, C), (r - 80, C * 0.9), (r - 50, C * 0.62), (l, C * 0.46)])
    elif ch == 'Q':
        bowl(l, r, 0, C)
        b.stroke([(m + 60, C * 0.30), (r + 30, -60)])
    elif ch == 'R':
        b.seg_v(l + s / 2, 0, C)
        b.curve([(l, C), (r - 80, C * 0.9), (r - 50, C * 0.62), (l, C * 0.46)])
        b.stroke([(m + 30, C * 0.48), (r, 0)])
    elif ch == 'S':
        b.curve([(r - 130, C * 0.88), (m, C),
                 (l + 150, C * 0.80), (l + 120, C * 0.60), (m, C * 0.47),
                 (r - 120, C * 0.34), (r - 150, C * 0.14), (m, 0), (l + 150, C * 0.10)])
    elif ch == 'T':
        b.seg_h(l, r, C - S.thin / 2); b.seg_v(m, 0, C)
    elif ch == 'U':
        b.stroke([(l + s / 2, C), (l + s / 2, C * 0.3), (m, 0),
                  (r - s / 2, C * 0.3), (r - s / 2, C)])
    elif ch == 'V':
        b.stroke([(l, C), (m, 0), (r, C)])
    elif ch == 'W':
        b.stroke([(l, C), (l + (r - l) * 0.26, 0), (m, C * 0.55),
                  (r - (r - l) * 0.26, 0), (r, C)])
    elif ch == 'X':
        b.stroke([(l, 0), (r, C)]); b.stroke([(l, C), (r, 0)])
    elif ch == 'Y':
        b.stroke([(l, C), (m, C * 0.48), (r, C)]); b.seg_v(m, 0, C * 0.48)
    elif ch == 'Z':
        b.stroke([(l, C), (r, C), (l, 0), (r, 0)])
    # ---- lowercase -------------------------------------------------------
    elif ch == 'a':
        bowl(l, m + (r - l) * 0.22, 0, X * 0.86)
        b.seg_v(r - s / 2, 0, X * 0.92)
        b.curve([(l + 60, X * 0.80), (m, X), (r - s / 2, X * 0.96)])
    elif ch == 'b':
        b.seg_v(l + s / 2, 0, A)
        bowl(l + s / 2, r, 0, X * 0.88)
    elif ch == 'c':
        b.stroke(arc_pts(m, X / 2, (r - l) / 2, X / 2, 48, 312, n=18), smooth=True)
    elif ch == 'd':
        bowl(l, r - s / 2, 0, X * 0.88)
        b.seg_v(r - s / 2, 0, A)
    elif ch == 'e':
        b.stroke(arc_pts(m, X / 2, (r - l) / 2, X / 2, 35, 325, n=18), smooth=True)
        b.seg_h(l + 30, r - 60, X * 0.56)
    elif ch == 'f':
        b.curve([(l + 170, 0), (l + 170, A * 0.76), (l + 260, A),
                 (r - 40, A * 0.92)])
        b.seg_h(l + 30, r - 20, X * 0.74)
    elif ch == 'g':
        bowl(l, r - s / 2, 0, X * 0.88)
        b.curve([(r - s / 2, X * 0.95), (r - s / 2, Dd * 0.55),
                 (m + 40, Dd), (l + 190, Dd * 0.78)])
        b.ring((l + r) / 2 - 30, Dd * 0.52, (r - l) * 0.30, abs(Dd) * 0.40,
               w=s * 0.9)
    elif ch == 'h':
        b.seg_v(l + s / 2, 0, A)
        b.stroke([(l + s / 2, X), (l + s / 2, X * 0.88), (m, X),
                  (r - s / 2, X * 0.92), (r - s / 2, 0)], smooth=True)
    elif ch == 'i':
        b.seg_v(m, 0, X)
        b.dot(m, X + 330, size=int(S.dot * 0.95))
    elif ch == 'j':
        b.curve([(r - s / 2, X), (r - s / 2, Dd * 0.6), (m - 20, Dd),
                 (l + 130, Dd * 0.85)])
        b.dot(r - s / 2, X + 330, size=int(S.dot * 0.95))
    elif ch == 'k':
        b.seg_v(l + s / 2, 0, A)
        b.stroke([(l + 150, X * 0.55), (r, X)])
        b.stroke([(l + 180, X * 0.48), (r, 0)])
    elif ch == 'l':
        b.seg_v(m, 0, A)
    elif ch == 'm':
        b.seg_v(l + s / 2, 0, X)
        x1 = l + (r - l) * 0.48
        b.stroke([(l + s / 2, X), (l + s / 2, X * 0.86), (x1, X),
                  (x1, 0)], smooth=True)
        b.stroke([(x1, X), (x1, X * 0.86), (r - s / 2, X), (r - s / 2, 0)],
                 smooth=True)
    elif ch == 'n':
        b.seg_v(l + s / 2, 0, X)
        b.stroke([(l + s / 2, X), (l + s / 2, X * 0.88), (m, X),
                  (r - s / 2, X * 0.94), (r - s / 2, 0)], smooth=True)
    elif ch == 'o':
        bowl(l, r, 0, X)
    elif ch == 'p':
        b.seg_v(l + s / 2, Dd, X * 0.52)
        bowl(l + s / 2, r, X * 0.06, X)
    elif ch == 'q':
        bowl(l, r - s / 2, X * 0.06, X)
        b.seg_v(r - s / 2, Dd, X)
    elif ch == 'r':
        b.seg_v(l + s / 2, 0, X)
        b.curve([(l + s / 2, X), (l + s / 2, X * 0.88), (m + 60, X),
                 (r - 60, X * 0.84)])
    elif ch == 's':
        b.curve([(r - 110, X * 0.88), (m, X), (l + 130, X * 0.80),
                 (l + 110, X * 0.60), (m, X * 0.47), (r - 110, X * 0.34),
                 (r - 130, X * 0.14), (m, 0), (l + 130, X * 0.10)])
    elif ch == 't':
        b.curve([(m, A * 0.94), (m, 130), (m + 110, 30), (r - 50, 70)])
        b.seg_h(l + 60, r - 40, X * 0.80)
    elif ch == 'u':
        b.stroke([(l + s / 2, X), (l + s / 2, X * 0.3), (m, 0),
                  (r - s / 2, X * 0.3), (r - s / 2, X)], smooth=True)
    elif ch == 'v':
        b.stroke([(l, X), (m, 0), (r, X)])
    elif ch == 'w':
        b.stroke([(l, X), (l + (r - l) * 0.26, 0), (m, X * 0.5),
                  (r - (r - l) * 0.26, 0), (r, X)])
    elif ch == 'x':
        b.stroke([(l, 0), (r, X)]); b.stroke([(l, X), (r, 0)])
    elif ch == 'y':
        b.stroke([(l + s / 2, X), (l + s / 2, X * 0.3), (m, 0),
                  (r - s / 2, X * 0.3)], smooth=True)
        b.stroke([(r - s / 2, X * 0.3), (m - 60, Dd * 0.4), (l + 130, Dd)])
    elif ch == 'z':
        b.stroke([(l + 40, X), (r - 40, X), (l + 40, 0), (r - 40, 0)])
    # ---- Latin digits (tabular, lining) ----------------------------------
    elif ch == '0':
        bowl(l, r, 0, C)
    elif ch == '1':
        b.stroke([(m - 250, C * 0.76), (m, C), (m, 0)])
        b.seg_h(l + 120, r - 120, S.thin / 2)
    elif ch == '2':
        b.curve([(l + 130, C * 0.84), (m + 40, C), (r - 110, C * 0.80),
                 (r - 150, C * 0.42), (l + 90, 60), (r - 110, S.thin / 2)])
    elif ch == '3':
        b.curve([(l + 150, C * 0.86), (m + 90, C), (r - 60, C * 0.82),
                 (r - 40, C * 0.60), (m, C * 0.52), (r - 40, C * 0.30),
                 (r - 90, C * 0.10), (m - 30, 0), (l + 170, C * 0.10)])
    elif ch == '4':
        b.seg_v(r - s / 2, 0, C)
        b.stroke([(m + 10, C), (l + 60, C * 0.42), (r - s / 2, C * 0.42)])
    elif ch == '5':
        b.stroke([(r - 110, C), (l + 150, C), (l + 150, C * 0.56),
                  (m + 70, C * 0.58), (r - 60, C * 0.40), (r - 90, C * 0.12),
                  (m, 0), (l + 150, C * 0.10)])
    elif ch == '6':
        b.curve([(r - 130, C * 0.90), (m, C * 0.99), (l + 170, C * 0.70),
                 (l + 120, C * 0.26), (m, 0), (r - 130, C * 0.12),
                 (r - 80, C * 0.36), (m, C * 0.44), (l + 210, C * 0.42)])
    elif ch == '7':
        b.stroke([(l + 70, C), (r - 70, C), (m + 90, 0)])
    elif ch == '8':
        bowl(l + 60, r - 60, C * 0.54, C)
        bowl(l + 30, r - 30, 0, C * 0.56)
    elif ch == '9':
        bowl(l + 40, r - 40, C * 0.52, C)
        b.curve([(r - 150, C * 0.66), (r - 165, C * 0.28), (m + 30, 0),
                 (l + 190, C * 0.12)])
    return W, b.finish()


def quality(a, b):
    return a  # (unused helper kept for the S skeleton expression above)


# ---- Persian & Arabic-Indic digits (tabular advance, shared with Latin) --
def _fa_digit(S, n):
    b = Builder(S)
    W = S.digit_w
    bear = 150
    l, r = bear, W - bear
    m = (l + r) / 2.0
    H = S.fa_digit_h
    s = S.stroke
    if n == 0:
        if S.dot_shape == "diamond":
            b.fill([(m, H * 0.62), (m + 135, H * 0.38), (m, H * 0.14),
                    (m - 135, H * 0.38)])
        else:
            b.ellipse(m, H * 0.38, 138, 172)
    elif n == 1:
        b.seg_v(m, 0, H)
    elif n == 2:
        x = r - 130
        b.seg_v(x, 40, H * 0.72)
        b.curve([(x, 70), (m + 60, 0), (l + 130, 10), (l + 110, 250)])
    elif n == 3:
        xs = [r - 130, m, l + 130]
        hs = [H * 0.72, H * 0.55, H * 0.72]
        for x, h in zip(xs, hs):
            b.seg_v(x, 40, h)
        b.seg_h(l + 130, r - 130, 55)
    elif n == 4:
        x = r - 170
        b.seg_v(x, 0, H * 0.92)
        b.curve([(l + 90, H * 0.80), (m, H * 0.32), (x, H * 0.20)])
    elif n == 5:
        b.teardrop(m, H * 0.82, 15, 265, ring_w=s)
    elif n == 6:
        x = r - 180
        b.seg_v(x, 240, H)
        b.ring(m - 50, 300, 265, 290)
    elif n == 7:
        b.stroke([(l + 140, 30), (m, H * 0.80), (r - 140, 30)])
    elif n == 8:
        b.stroke([(l + 140, 30), (m, H * 0.88), (r - 140, 30)])
        y = H * 0.30
        b.seg_h(l + 195, r - 195, y)
    elif n == 9:
        b.ring(m, H * 0.34, 245, 275)
        b.curve([(m + 185, H * 0.48), (m + 210, H * 0.95), (m - 30, H * 1.04)])
    return W, b.finish()


# --------------------------------------------------------------------------
# Punctuation & symbols
# --------------------------------------------------------------------------
def _punct(S, name):
    b = Builder(S)
    C, X, s = S.cap, S.xh, S.stroke
    W = 620
    if name == "space":
        return 520, b.finish()
    if name == "zwnj":
        return 330, b.finish()
    if name == "zwj":
        return 0, b.finish()
    if name == "nbsp":
        return 520, b.finish()
    if name == "gravedbl":
        return 0, b.finish()
    m = W / 2.0
    if name == "period":
        b.dot(m, S.dot / 2.0); return W, b.finish()
    if name == "comma":
        b.dot(m + 70, 150, size=int(S.dot * 0.9))
        b.curve([(m + 40, 60), (m - 60, -150), (m - 210, -210)])
        return W, b.finish()
    if name == "arabic_comma":
        b.dot(m + 70, 150, size=int(S.dot * 0.9))
        b.curve([(m + 40, 60), (m - 40, -140), (m - 190, -200)])
        return W, b.finish()
    if name == "colon":
        b.dot(m, 180, size=int(S.dot * 0.9)); b.dot(m, X * 0.62, size=int(S.dot * 0.9))
        return W, b.finish()
    if name == "semicolon":
        b.dot(m, X * 0.70, size=int(S.dot * 0.9))
        b.dot(m + 70, 200, size=int(S.dot * 0.9))
        b.curve([(m + 40, 110), (m - 120, -120)])
        return W, b.finish()
    if name == "arabic_semicolon":
        b.dot(m, X * 0.72, size=int(S.dot * 0.9))
        b.dot(m + 70, 200, size=int(S.dot * 0.9))
        b.curve([(m + 40, 110), (m - 120, -120)])
        return W, b.finish()
    if name == "exclam":
        b.seg_v(m, 360, C * 0.95); b.dot(m, 150, size=int(S.dot * 0.95))
        return W, b.finish()
    if name == "question":
        b.curve([(150, C * 0.86), (m, C), (470, C * 0.82), (450, C * 0.52),
                 (m, C * 0.44), (m, C * 0.34)])
        b.dot(m, 150, size=int(S.dot * 0.95)); return W, b.finish()
    if name == "arabic_question":
        b.curve([(150, C * 0.90), (m, C), (470, C * 0.86), (470, C * 0.55)])
        b.stroke([(440, C * 0.55), (m, C * 0.40)])
        b.dot(m, 150, size=int(S.dot * 0.95)); return W, b.finish()
    if name == "quoteleft":
        b.curve([(m + 110, C * 0.95), (m - 90, C * 0.78), (m - 60, C * 0.55)])
        return W, b.finish()
    if name == "quoteright":
        b.curve([(m - 110, C * 0.95), (m + 90, C * 0.78), (m + 60, C * 0.55)])
        return W, b.finish()
    if name == "quotedblleft":
        for dx in (-120, 40):
            b.curve([(m + dx + 90, C * 0.95), (m + dx - 80, C * 0.76),
                     (m + dx - 50, C * 0.52)])
        return W, b.finish()
    if name == "quotedblright":
        for dx in (-40, 120):
            b.curve([(m + dx - 90, C * 0.95), (m + dx + 80, C * 0.76),
                     (m + dx + 50, C * 0.52)])
        return W, b.finish()
    if name == "guilsinglleft":  # «
        b.stroke([(430, C * 0.82), (190, C * 0.55), (430, C * 0.28)])
        b.stroke([(560, C * 0.82), (330, C * 0.55), (560, C * 0.28)])
        return 760, b.finish()
    if name == "guilsinglright":  # »
        b.stroke([(190, C * 0.82), (430, C * 0.55), (190, C * 0.28)])
        b.stroke([(330, C * 0.82), (570, C * 0.55), (330, C * 0.28)])
        return 760, b.finish()
    if name == "parenleft":
        b.curve([(420, C * 1.02), (170, C * 0.6), (170, C * 0.28), (420, -120)])
        return 560, b.finish()
    if name == "parenright":
        b.curve([(140, C * 1.02), (390, C * 0.6), (390, C * 0.28), (140, -120)])
        return 560, b.finish()
    if name == "bracketleft":
        b.stroke([(430, C), (180, C), (180, 0), (430, 0)])
        return 560, b.finish()
    if name == "bracketright":
        b.stroke([(130, C), (380, C), (380, 0), (130, 0)])
        return 560, b.finish()
    if name == "hyphen":
        b.seg_h(90, W - 90, X * 0.42); return W, b.finish()
    if name == "endash":
        b.seg_h(40, W + 160, X * 0.42); return W + 260, b.finish()
    if name == "emdash":
        b.seg_h(-320, W + 420, X * 0.42); return W + 640, b.finish()
    if name == "underscore":
        b.seg_h(30, W - 30, -280); return W, b.finish()
    if name == "slash":
        b.stroke([(480, -80), (120, C + 60)]); return W, b.finish()
    if name == "backslash":
        b.stroke([(120, C + 60), (480, -80)]); return W, b.finish()
    if name == "bar":
        b.seg_v(m, -60, C + 60); return 420, b.finish()
    if name == "percent":
        b.ring(180, C * 0.72, 130, 165); b.ring(440, C * 0.26, 130, 165)
        b.stroke([(470, -40), (150, C + 40)]); return 620, b.finish()
    if name == "arabic_percent":
        # ٪ small ring + slash + ring (mirrored reading order)
        b.ring(440, C * 0.72, 130, 165); b.ring(180, C * 0.26, 130, 165)
        b.stroke([(150, -40), (470, C + 40)]); return 620, b.finish()
    if name == "ampersand":
        b.curve([(330, C * 0.15), (170, C * 0.35), (200, C * 0.62),
                 (400, C * 0.85), (470, C * 0.66), (350, C * 0.45),
                 (240, C * 0.30), (430, -10)])
        return 900, b.finish()
    if name == "asterisk":
        cy = C * 0.72
        for a in (90, 30, 150):
            rad = math.radians(a)
            dx, dy = 230 * math.cos(rad), 230 * math.sin(rad)
            b.stroke([(m - dx, cy - dy), (m + dx, cy + dy)])
        return W, b.finish()
    if name == "plus":
        b.seg_h(120, W - 120, X * 0.5); b.seg_v(m, X * 0.18, X * 0.82)
        return W, b.finish()
    if name == "equals":
        b.seg_h(110, W - 110, X * 0.62); b.seg_h(110, W - 110, X * 0.36)
        return W, b.finish()
    if name == "less":
        b.stroke([(450, C * 0.8), (160, C * 0.5), (450, C * 0.2)])
        return W, b.finish()
    if name == "greater":
        b.stroke([(160, C * 0.8), (450, C * 0.5), (160, C * 0.2)])
        return W, b.finish()
    if name == "at":
        b.ring(m, C * 0.48, 215, 265)
        b.ring(m - 25, C * 0.46, 115, 140, w=int(s * 0.85))
        b.curve([(m + 200, C * 0.30), (m + 330, C * 0.34), (m + 360, C * 0.05)])
        return 860, b.finish()
    if name == "number":
        for x in (210, 400):
            b.stroke([(x - 70, -60), (x + 70, C + 60)])
        b.seg_h(60, W - 60, C * 0.72); b.seg_h(60, W - 60, C * 0.34)
        return W, b.finish()
    if name == "dollar":
        b.curve([(430, C * 0.86), (m, C), (170, C * 0.82), (190, C * 0.55),
                 (430, C * 0.45), (450, C * 0.18), (m, 0), (170, C * 0.12)])
        b.seg_v(m, -110, C + 110, w=int(s * 0.55)); return 760, b.finish()
    if name == "euro":
        b.stroke(arc_pts(m + 30, C / 2, 215, C / 2, 40, 320, n=18), smooth=True)
        b.seg_h(90, m + 40, C * 0.62); b.seg_h(90, m + 40, C * 0.40)
        return 760, b.finish()
    if name == "sterling":
        b.curve([(420, C * 0.88), (m, C), (180, C * 0.80), (230, C * 0.52),
                 (m, C * 0.40), (m, S.thin / 2)])
        b.seg_h(150, 470, C * 0.44); b.seg_h(160, 460, S.thin / 2)
        return 740, b.finish()
    if name == "yen":
        b.stroke([(140, C), (m, C * 0.5), (470, C)])
        b.stroke([(m, C * 0.5), (m + 30, 0)])
        b.seg_h(190, 420, C * 0.38); b.seg_h(200, 410, C * 0.22)
        return 740, b.finish()
    if name == "multiply":
        b.stroke([(170, C * 0.78), (450, C * 0.28)])
        b.stroke([(170, C * 0.28), (450, C * 0.78)])
        return W, b.finish()
    if name == "divide":
        b.seg_h(110, W - 110, X * 0.5)
        b.dot(m, X * 0.78, size=int(S.dot * 0.9))
        b.dot(m, X * 0.24, size=int(S.dot * 0.9))
        return W, b.finish()
    if name == "minus":
        b.seg_h(110, W - 110, X * 0.5); return W, b.finish()
    if name == "plusminus":
        b.seg_h(190, 430, X * 0.78); b.seg_v(m, X * 0.58, C * 0.98)
        b.seg_h(190, 430, X * 0.30); return W, b.finish()
    if name == "bullet":
        b.dot(m, X * 0.48, size=int(S.dot * 1.15)); return W, b.finish()
    if name == "middot":
        b.dot(m, X * 0.48, size=int(S.dot * 0.8)); return W, b.finish()
    if name == "ellipsis":
        for dx in (-215, 0, 215):
            b.dot(m + dx, 140, size=int(S.dot * 0.75))
        return 900, b.finish()
    if name == "degree":
        b.ring(m, C * 0.82, 115, 145); return 560, b.finish()
    if name == "tilde":
        b.curve([(90, X * 0.52), (m - 80, X * 0.68), (m + 80, X * 0.34),
                 (W - 90, X * 0.50)])
        return W, b.finish()
    if name == "asciicircum":
        b.stroke([(140, C * 0.55), (m, C * 0.82), (470, C * 0.55)])
        return W, b.finish()
    if name == "grave":
        b.stroke([(200, C * 0.92), (400, C * 0.68)]); return W, b.finish()
    if name == "quotesingle":
        b.stroke([(400, C * 0.95), (230, C * 0.70)]); return 420, b.finish()
    if name == "quotedbl":
        for dx in (-80, 80):
            b.stroke([(m + dx + 80, C * 0.98), (m + dx - 60, C * 0.72)])
        return 560, b.finish()
    if name == "section":
        b.ring(215, C * 0.72, 110, 140); b.ring(400, C * 0.32, 110, 140)
        b.curve([(320, C * 0.85), (290, C * 0.55), (330, C * 0.20)])
        return 620, b.finish()
    if name == "paragraph":
        b.stroke([(170, 0), (170, C * 0.85), (270, C), (470, C * 0.88),
                  (500, C * 0.55), (330, C * 0.42), (330, 0)])
        b.seg_h(170, 330, C * 0.42); return 700, b.finish()
    if name == "copyright":
        b.ring(m, C * 0.5, 230, 280)
        return 900, b.finish()
    if name == "registered":
        b.ring(m, C * 0.5, 230, 280); return 900, b.finish()
    if name == "trademark":
        b.seg_h(60, W + 200, C * 0.92); return 920, b.finish()
    if name == "arreve":  # placeholder never used
        return W, b.finish()
    # default: empty box handled by caller (.notdef) — return blank
    return W, b.finish()


PUNCT_MAP = [
    (0x0020, "space"), (0x00A0, "nbsp"), (0x200C, "zwnj"), (0x200D, "zwj"),
    (0x200E, "zwj"), (0x200F, "zwj"),
    (0x002E, "period"), (0x002C, "comma"), (0x066C, "arabic_comma"),
    (0x003A, "colon"), (0x061B, "arabic_semicolon"), (0x003B, "semicolon"),
    (0x0021, "exclam"), (0x003F, "question"), (0x061F, "arabic_question"),
    (0x00AB, "guilsinglleft"), (0x00BB, "guilsinglright"),
    (0x201A, "quotesingle"), (0x2018, "quoteleft"), (0x2019, "quoteright"),
    (0x201C, "quotedblleft"), (0x201D, "quotedblright"),
    (0x0027, "quotesingle"), (0x0022, "quotedbl"), (0x0060, "grave"),
    (0x0028, "parenleft"), (0x0029, "parenright"),
    (0x005B, "bracketleft"), (0x005D, "bracketright"),
    (0x002D, "hyphen"), (0x2013, "endash"), (0x2014, "emdash"),
    (0x005F, "underscore"), (0x002F, "slash"), (0x005C, "backslash"),
    (0x007C, "bar"), (0x0025, "percent"), (0x066A, "arabic_percent"),
    (0x0026, "ampersand"), (0x002A, "asterisk"), (0x002B, "plus"),
    (0x003D, "equals"), (0x003C, "less"), (0x003E, "greater"),
    (0x0040, "at"), (0x0023, "number"), (0x0024, "dollar"),
    (0x20AC, "euro"), (0x00A3, "sterling"), (0x00A5, "yen"),
    (0x00D7, "multiply"), (0x00F7, "divide"), (0x2212, "minus"),
    (0x00B1, "plusminus"), (0x2022, "bullet"), (0x00B7, "middot"),
    (0x2026, "ellipsis"), (0x00B0, "degree"), (0x007E, "tilde"),
    (0x005E, "asciicircum"), (0x00A7, "section"), (0x00B6, "paragraph"),
    (0x00A9, "copyright"), (0x00AE, "registered"), (0x2122, "trademark"),
    (0x0640, "tatweel"),
]


def _tatweel(S):
    b = Builder(S)
    b.seg_h(0, 640, S.conn)
    return 640, b.finish()


# --------------------------------------------------------------------------
# Latin accented letters (base + accent mark, unioned)
# --------------------------------------------------------------------------
_ACCENTED = {
    0x00C0: ('A', 'grave'), 0x00C1: ('A', 'acute'), 0x00C2: ('A', 'circ'),
    0x00C3: ('A', 'tilde'), 0x00C4: ('A', 'dier'), 0x00C5: ('A', 'ring'),
    0x00C6: ('AE', None), 0x00C7: ('C', 'cedilla'),
    0x00C8: ('E', 'grave'), 0x00C9: ('E', 'acute'), 0x00CA: ('E', 'circ'),
    0x00CB: ('E', 'dier'), 0x00CC: ('I', 'grave'), 0x00CD: ('I', 'acute'),
    0x00CE: ('I', 'circ'), 0x00CF: ('I', 'dier'), 0x00D1: ('N', 'tilde'),
    0x00D2: ('O', 'grave'), 0x00D3: ('O', 'acute'), 0x00D4: ('O', 'circ'),
    0x00D5: ('O', 'tilde'), 0x00D6: ('O', 'dier'), 0x00D8: ('O', 'slash'),
    0x00D9: ('U', 'grave'), 0x00DA: ('U', 'acute'), 0x00DB: ('U', 'circ'),
    0x00DC: ('U', 'dier'), 0x00DD: ('Y', 'acute'), 0x00DE: ('THORN', None),
    0x00DF: ('szlig', None),
    0x00E0: ('a', 'grave'), 0x00E1: ('a', 'acute'), 0x00E2: ('a', 'circ'),
    0x00E3: ('a', 'tilde'), 0x00E4: ('a', 'dier'), 0x00E5: ('a', 'ring'),
    0x00E6: ('ae', None), 0x00E7: ('c', 'cedilla'),
    0x00E8: ('e', 'grave'), 0x00E9: ('e', 'acute'), 0x00EA: ('e', 'circ'),
    0x00EB: ('e', 'dier'), 0x00EC: ('i', 'grave'), 0x00ED: ('i', 'acute'),
    0x00EE: ('i', 'circ'), 0x00EF: ('i', 'dier'),
    0x00F1: ('n', 'tilde'),
    0x00F2: ('o', 'grave'), 0x00F3: ('o', 'acute'), 0x00F4: ('o', 'circ'),
    0x00F5: ('o', 'tilde'), 0x00F6: ('o', 'dier'), 0x00F8: ('o', 'slash'),
    0x00F9: ('u', 'grave'), 0x00FA: ('u', 'acute'), 0x00FB: ('u', 'circ'),
    0x00FC: ('u', 'dier'), 0x00FD: ('y', 'acute'), 0x00FE: ('thorn', None),
    0x00FF: ('y', 'dier'),
    0x0152: ('OE', None), 0x0153: ('oe', None),
    0x0160: ('S', 'caron'), 0x0161: ('s', 'caron'),
    0x017D: ('Z', 'caron'), 0x017E: ('z', 'caron'),
    0x010C: ('C', 'caron'), 0x010D: ('c', 'caron'),
    0x011E: ('G', 'breve'), 0x011F: ('g', 'breve'),
    0x0130: ('I', 'dotabove'), 0x0131: ('dotlessi', None),
    0x011F: ('g', 'breve'),
}


def _accented(S, base, kind):
    """Return (advance, geom). base may be a single char or a special ligature."""
    from shapely.ops import unary_union as _uu
    if base == 'AE':
        W1, g1 = _lat(S, 'A'); W2, g2 = _lat(S, 'E')
        from shapely.affinity import translate
        return W1 + W2 - 160, _uu([g1, translate(g2, xoff=W1 - 160)])
    if base == 'ae':
        W1, g1 = _lat(S, 'a'); W2, g2 = _lat(S, 'e')
        from shapely.affinity import translate
        return W1 + W2 - 160, _uu([g1, translate(g2, xoff=W1 - 160)])
    if base == 'OE':
        W1, g1 = _lat(S, 'O'); W2, g2 = _lat(S, 'E')
        from shapely.affinity import translate
        return W1 + W2 - 140, _uu([g1, translate(g2, xoff=W1 - 140)])
    if base == 'oe':
        W1, g1 = _lat(S, 'o'); W2, g2 = _lat(S, 'e')
        from shapely.affinity import translate
        return W1 + W2 - 140, _uu([g1, translate(g2, xoff=W1 - 140)])
    if base == 'szlig':
        b = Builder(S); C = S.cap
        W = int(1180 * S.latin_w)
        b.curve([(W - 330, C), (300, C * 0.86), (430, C * 0.5),
                 (300, C * 0.16), (W - 330, 0)])
        b.seg_h(280, W - 330, C * 0.5)
        return W, b.finish()
    if base in ('THORN', 'thorn'):
        up = base.isupper()
        W, g = _lat(S, 'P' if up else 'p')
        b = Builder(S)
        b.seg_v(300 * S.latin_w, -S.desc_l if not up else 0,
                S.cap if up else S.xh * 0.95)
        from shapely.ops import unary_union as _uu2
        return W, _uu2([g, b.finish()])
    if base == 'dotlessi':
        b = Builder(S); W = int(560 * S.latin_w)
        b.seg_v(W / 2, 0, S.xh)
        return W, b.finish()

    W, g = _lat(S, base)
    if kind is None:
        return W, g
    b = Builder(S)
    is_up = base.isupper()
    top = S.cap if is_up else (S.asc_l if base in "bdfhklt" else S.xh)
    cx = W / 2.0
    ay = top + 300
    s = S.stroke
    if kind == 'acute':
        b.stroke([(cx - 80, ay - 60), (cx + 110, ay + 140)], w=int(s * 0.8))
    elif kind == 'grave':
        b.stroke([(cx + 80, ay - 60), (cx - 110, ay + 140)], w=int(s * 0.8))
    elif kind == 'circ':
        b.stroke([(cx - 130, ay - 40), (cx, ay + 120), (cx + 130, ay - 40)],
                 w=int(s * 0.8))
    elif kind == 'tilde':
        b.curve([(cx - 150, ay + 40), (cx - 40, ay + 130), (cx + 60, ay + 10),
                 (cx + 170, ay + 90)], w=int(s * 0.75))
    elif kind == 'dier':
        b.dot(cx - 95, ay + 60, size=int(S.dot * 0.85))
        b.dot(cx + 95, ay + 60, size=int(S.dot * 0.85))
    elif kind == 'ring':
        b.ring(cx, ay + 60, 105, 125, w=int(s * 0.75))
    elif kind == 'cedilla':
        b.curve([(cx + 40, -140), (cx - 60, -290), (cx - 160, -260)],
                w=int(s * 0.75))
    elif kind == 'slash':
        b.stroke([(cx - 190, -140), (cx + 210, top + 160)], w=int(s * 0.8))
    elif kind == 'caron':
        b.stroke([(cx - 140, ay - 30), (cx - 30, ay + 90), (cx + 60, ay - 50),
                  (cx + 150, ay + 80)], w=int(s * 0.75))
    elif kind == 'breve':
        b.curve([(cx - 130, ay + 90), (cx, ay - 50), (cx + 130, ay + 90)],
                w=int(s * 0.8))
    elif kind == 'dotabove':
        b.dot(cx, ay + 40, size=int(S.dot * 0.9))
    from shapely.ops import unary_union as _uu3
    return W, _uu3([g, b.finish()])


# --------------------------------------------------------------------------
# Assembly & compilation
# --------------------------------------------------------------------------
ARABIC_ERROR_CHARS = {0x064A, 0x0643, 0x0629, 0x0649}  # ي ك ة ى in proof ed.


def _proof_underline(geom, adv, style):
    """Add a solid underline below the glyph body (proofing edition)."""
    if geom.is_empty:
        return geom
    minx, miny, maxx, maxy = geom.bounds
    y1 = miny - 150
    y0 = y1 - 78
    from shapely.geometry import Polygon as _P
    bar = _P([(max(minx, 30), y0), (min(maxx, adv - 10), y0),
              (min(maxx, adv - 10), y1), (max(minx, 30), y1)])
    from shapely.ops import unary_union as _uu
    return _uu([geom, bar])


def build_glyphs(style: Style, proof=False):
    """Return (glyphs, cmap, feature_str).

    glyphs: name -> (advance, shapely geom)
    cmap:   codepoint -> base glyph name
    """
    glyphs = {}
    cmap = {}

    def add(name, adv, geom):
        glyphs[name] = (int(round(adv)), geom)

    # .notdef — hollow rectangle
    b = Builder(style)
    b.rect(130, 470, -40, style.cap)
    # cut counter by building ring manually
    nd = Polygon([(130, -40), (470, -40), (470, style.cap), (130, style.cap)]) \
        .difference(Polygon([(235, 160), (365, 160), (365, style.cap - 200),
                             (235, style.cap - 200)]))
    add(".notdef", 600, nd)
    add("NULL", 0, EMPTY)

    # Persian/Arabic letters with contextual forms
    for cp, base, join, forms in letter_specs():
        for form, fn in forms.items():
            adv, bld = fn(style, form)
            geom = bld.finish()
            if proof and cp in ARABIC_ERROR_CHARS:
                geom = _proof_underline(geom, adv, style)
            gname = base if form == "iso" else f"{base}.{form}"
            add(gname, adv, geom)
            if form == "iso":
                cmap[cp] = base

    # Latin basic + digits
    lat_names = {}
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789":
        adv, geom = _lat(style, ch)
        if ch.isdigit():
            nm = {"0": "zero", "1": "one", "2": "two", "3": "three",
                  "4": "four", "5": "five", "6": "six", "7": "seven",
                  "8": "eight", "9": "nine"}[ch]
        elif ch.isupper():
            nm = ch
        else:
            nm = ch
        add(nm, adv, geom)
        cmap[ord(ch)] = nm

    # Persian digits ۰-۹ (06F0-06F9) and Arabic-Indic ٠-٩ (0660-0669)
    for n in range(10):
        adv, geom = _fa_digit(style, n)
        add(f"uni{0x06F0 + n:04X}", adv, geom)
        cmap[0x06F0 + n] = f"uni{0x06F0 + n:04X}"
        add(f"uni{0x0660 + n:04X}", adv, geom)
        cmap[0x0660 + n] = f"uni{0x0660 + n:04X}"

    # Punctuation & symbols
    seen_names = set()
    for cp, nm in PUNCT_MAP:
        if nm in seen_names and nm not in glyphs:
            pass
        if nm == "tatweel":
            adv, geom = _tatweel(style)
        elif nm in ("guilsinglleft", "guilsinglright"):
            adv, geom = _punct(style, nm)
        else:
            adv, geom = _punct(style, nm)
        if nm not in glyphs:
            add(nm, adv, geom)
        cmap[cp] = nm
        seen_names.add(nm)

    # Accented Latin
    acc_names = {
        0x00C0: "Agrave", 0x00C1: "Aacute", 0x00C2: "Acircumflex",
        0x00C3: "Atilde", 0x00C4: "Adieresis", 0x00C5: "Aring",
        0x00C6: "AE", 0x00C7: "Ccedilla", 0x00C8: "Egrave",
        0x00C9: "Eacute", 0x00CA: "Ecircumflex", 0x00CB: "Edieresis",
        0x00CC: "Igrave", 0x00CD: "Iacute", 0x00CE: "Icircumflex",
        0x00CF: "Idieresis", 0x00D1: "Ntilde", 0x00D2: "Ograve",
        0x00D3: "Oacute", 0x00D4: "Ocircumflex", 0x00D5: "Otilde",
        0x00D6: "Odieresis", 0x00D8: "Oslash", 0x00D9: "Ugrave",
        0x00DA: "Uacute", 0x00DB: "Ucircumflex", 0x00DC: "Udieresis",
        0x00DD: "Yacute", 0x00DE: "Thorn", 0x00DF: "germandbls",
        0x00E0: "agrave", 0x00E1: "aacute", 0x00E2: "acircumflex",
        0x00E3: "atilde", 0x00E4: "adieresis", 0x00E5: "aring",
        0x00E6: "ae", 0x00E7: "ccedilla", 0x00E8: "egrave",
        0x00E9: "eacute", 0x00EA: "ecircumflex", 0x00EB: "edieresis",
        0x00EC: "igrave", 0x00ED: "iacute", 0x00EE: "icircumflex",
        0x00EF: "idieresis", 0x00F1: "ntilde", 0x00F2: "ograve",
        0x00F3: "oacute", 0x00F4: "ocircumflex", 0x00F5: "otilde",
        0x00F6: "odieresis", 0x00F8: "oslash", 0x00F9: "ugrave",
        0x00FA: "uacute", 0x00FB: "ucircumflex", 0x00FC: "udieresis",
        0x00FD: "yacute", 0x00FE: "thorn", 0x00FF: "ydieresis",
        0x0152: "OE", 0x0153: "oe", 0x0160: "Scaron", 0x0161: "scaron",
        0x017D: "Zcaron", 0x017E: "zcaron", 0x010C: "Ccaron",
        0x010D: "ccaron", 0x011E: "Gbreve", 0x011F: "gbreve",
        0x0130: "Idotaccent", 0x0131: "dotlessi",
    }
    for cp, (base, kind) in _ACCENTED.items():
        nm = acc_names.get(cp, f"uni{cp:04X}")
        if nm in glyphs:
            cmap[cp] = nm
            continue
        adv, geom = _accented(style, base, kind)
        add(nm, adv, geom)
        cmap[cp] = nm

    # Arabic diacritics (zero-width marks; positioning refined in final GPOS)
    for cp, nm, kind in [
            (0x064B, "fathatan", "above2"), (0x064C, "dammatan", "above2"),
            (0x064D, "kasratan", "below2"), (0x064E, "fatha", "above"),
            (0x064F, "damma", "above"), (0x0650, "kasra", "below"),
            (0x0651, "shadda", "above"), (0x0652, "sukun", "above")]:
        b = Builder(style)
        if kind == "above":
            b.stroke([(180, 820), (330, 980)], w=int(style.stroke * 0.62))
        elif kind == "above2":
            b.stroke([(150, 800), (300, 940)], w=int(style.stroke * 0.55))
            b.stroke([(240, 880), (390, 1020)], w=int(style.stroke * 0.55))
        elif kind == "below":
            b.stroke([(180, -300), (330, -460)], w=int(style.stroke * 0.62))
        else:
            b.stroke([(150, -330), (300, -480)], w=int(style.stroke * 0.55))
            b.stroke([(240, -420), (390, -560)], w=int(style.stroke * 0.55))
        if nm == "damma":
            b2 = Builder(style)
            b2.ring(255, 900, 95, 115, w=int(style.stroke * 0.6))
            geom = b2.finish()
        elif nm == "shadda":
            b2 = Builder(style)
            b2.curve([(170, 900), (260, 1060), (350, 900)], w=int(style.stroke * 0.6))
            geom = b2.finish()
        elif nm == "sukun":
            b2 = Builder(style)
            b2.ring(255, 920, 95, 110, w=int(style.stroke * 0.6))
            geom = b2.finish()
        else:
            geom = b.finish()
        add(nm, 0, geom)
        cmap[cp] = nm

    # ZWNJ visible tick only in proof edition (sample mock of the final
    # proofing mechanism, where wrong ZWNJ *omissions* are underlined).
    if proof:
        b = Builder(style)
        adv, _g = glyphs["zwnj"]
        b.seg_v(adv / 2.0, style.conn, style.fa_tooth * 0.75,
                w=int(style.stroke * 0.55))
        add("zwnj", adv, b.finish())

    # ---- OpenType features: Arabic joining -------------------------------
    init_subs, medi_subs, fina_subs = [], [], []
    for cp, base, join, forms in letter_specs():
        if "fina" in forms:
            fina_subs.append(f"sub {base} by {base}.fina;")
        if join == "D":
            if "init" in forms:
                init_subs.append(f"sub {base} by {base}.init;")
            if "medi" in forms:
                medi_subs.append(f"sub {base} by {base}.medi;")
    # feaLib: script/language statements live INSIDE the feature block.
    # The same substitutions are registered for DFLT/dflt, arab/dflt and
    # arab/FAR so every shaper (HarfBuzz, browsers, DirectWrite) applies
    # Arabic joining regardless of the language tag it picks.
    def _block(tag, subs):
        lines = [f"feature {tag} {{"]
        for script, lang in (("DFLT", "dflt"), ("arab", "dflt"), ("arab", "FAR")):
            if lang == "FAR":
                lines.append("  language FAR;")
            else:
                lines.append(f"  script {script};")
                lines.append(f"  language {lang};")
            lines += ["  " + s for s in subs]
        lines.append(f"}} {tag};")
        return lines

    fea = ["languagesystem DFLT dflt;", "languagesystem arab arab;", ""]
    if init_subs:
        fea += _block("init", init_subs)
    if medi_subs:
        fea += _block("medi", medi_subs)
    if fina_subs:
        fea += _block("fina", fina_subs)
    return glyphs, cmap, "\n".join(fea)


def _geom_to_glyph(geom):
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    pen = TTGlyphPen(None)
    if geom is None or geom.is_empty:
        return pen.glyph()
    parts = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
    for part in parts:
        contours = [(list(part.exterior.coords), True)]
        contours += [(list(r.coords), False) for r in part.interiors]
        for coords, is_outer in contours:
            if len(coords) < 4:
                continue
            pts = coords[:-1] if coords[0] == coords[-1] else coords
            # signed area (shoelace): TrueType wants outer CW (area<0),
            # holes CCW (area>0) in y-up coordinates.
            area = 0.0
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                area += x1 * y2 - x2 * y1
            if is_outer and area > 0:
                pts = pts[::-1]
            elif not is_outer and area < 0:
                pts = pts[::-1]
            pen.moveTo(pts[0])
            for p in pts[1:]:
                pen.lineTo(p)
            pen.closePath()
        # end contour handled by pen
    return pen.glyph()


def compile_font(style: Style, proof=False, out_ttf=None, out_woff2=None,
                 dump_geoms=None):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.feaLib.builder import addOpenTypeFeaturesFromString

    glyphs, cmap, fea = build_glyphs(style, proof=proof)
    if dump_geoms:
        import pickle
        with open(dump_geoms, "wb") as fh:
            pickle.dump({n: (a, g) for n, (a, g) in glyphs.items()}, fh)

    order = [".notdef"] + [n for n in glyphs if n != ".notdef"]
    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    glyf = {n: _geom_to_glyph(g) for n, (a, g) in glyphs.items()}
    fb.setupGlyf(glyf)
    hmtx = {}
    for n, (a, g) in glyphs.items():
        lsb = 0
        if g is not None and not g.is_empty:
            lsb = int(round(g.bounds[0]))
        hmtx[n] = (int(a), lsb)
    fb.setupHorizontalMetrics(hmtx)
    fb.setupHorizontalHeader(ascent=2350, descent=-1550)
    fam = style.family_en + (" Proof" if proof else "")
    fb.setupNameTable({
        "familyName": fam,
        "styleName": "Regular",
        "uniqueFontIdentifier": f"{style.cid}-proof;1.000" if proof else f"{style.cid};1.000",
        "fullName": f"{fam} Regular",
        "psName": f"Behnam{style.family_en.split()[1]}{'Proof' if proof else ''}-Regular",
        "version": "Version 1.000 (concept sample)",
        "manufacturer": "Behnam Project",
        "designer": "Behnam Project",
        "description": "Persian+Latin concept sample font (direction selection).",
        "copyright": "Copyright 2026 Behnam Project. Concept sample - not for release.",
        "licenseDescription": "Concept sample. License to be decided for final release.",
    })
    fb.setupOS2()
    os2 = fb.font["OS/2"]
    os2.sTypoAscender = 2100
    os2.sTypoDescender = -1100
    os2.sTypoLineGap = 0
    os2.usWinAscent = 2350
    os2.usWinDescent = 1550
    os2.sCapHeight = style.cap
    os2.sxHeight = style.xh
    os2.achVendID = "BHNM"
    os2.fsSelection = (1 << 6)  # REGULAR bit
    fb.setupPost()
    fb.setupMaxp()
    font = fb.font
    addOpenTypeFeaturesFromString(font, fea)
    if out_ttf:
        font.save(out_ttf)
        print(f"wrote {out_ttf}")
    if out_woff2:
        font.flavor = "woff2"
        font.save(out_woff2)
        print(f"wrote {out_woff2}")
        font.flavor = None
    return glyphs


def main():
    import os
    base = os.path.join(os.path.dirname(__file__), "..", "samples")
    concepts_dir = os.path.join(base, "concepts")
    cache_dir = os.path.join(base, ".cache")
    os.makedirs(concepts_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)
    for st in STYLES:
        suffix = st.family_en.split()[1]
        compile_font(
            st, proof=False,
            out_ttf=os.path.join(concepts_dir, f"Behnam{suffix}.ttf"),
            out_woff2=os.path.join(concepts_dir, f"Behnam{suffix}.woff2"),
            dump_geoms=os.path.join(cache_dir, f"geoms_{st.cid}.pkl"))
        compile_font(
            st, proof=True,
            out_ttf=os.path.join(concepts_dir, f"Behnam{suffix}Proof.ttf"),
            out_woff2=os.path.join(concepts_dir, f"Behnam{suffix}Proof.woff2"),
            dump_geoms=os.path.join(cache_dir, f"geoms_{st.cid}_proof.pkl"))


if __name__ == "__main__":
    main()




