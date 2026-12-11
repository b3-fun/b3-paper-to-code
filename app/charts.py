from __future__ import annotations

import html
import math
import re
import xml.etree.ElementTree as ET
from typing import Any

_ALLOWED_SVG_TAGS = frozenset(
    {
        "svg",
        "g",
        "path",
        "line",
        "rect",
        "circle",
        "ellipse",
        "polyline",
        "polygon",
        "text",
        "tspan",
        "defs",
        "lineargradient",
        "radialgradient",
        "stop",
        "title",
        "desc",
        "clippath",
    }
)

_ALLOWED_ATTR_RE = re.compile(r"^[a-zA-Z_:][a-zA-Z0-9_.:-]*$")
_DANGEROUS_VAL_RE = re.compile(r"(javascript:|data:text/html|expression\s*\(|vbscript:)", re.IGNORECASE)

_SERIES_PALETTE = [
    ("var(--chart-1, #2450ff)", "#2450ff"),
    ("var(--chart-2, #30b878)", "#30b878"),
    ("var(--chart-3, #d89b38)", "#d89b38"),
    ("var(--chart-4, #a78bfa)", "#a78bfa"),
    ("var(--chart-5, #e25563)", "#e25563"),
]


def _strip_ns(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[-1]
    return tag


def sanitize_svg(svg_text: str) -> str:
    """Parse and whitelist SVG markup so untrusted sandbox SVG output cannot inject scripts."""
    raw = (svg_text or "").strip()
    if not raw or "<svg" not in raw.lower():
        return ""
    start = raw.lower().find("<svg")
    end = raw.lower().rfind("</svg>")
    if start == -1 or end == -1:
        return ""
    raw = raw[start : end + 6]

    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return ""

    if _strip_ns(root.tag).lower() != "svg":
        return ""

    def clean_el(el: ET.Element) -> ET.Element | None:
        tag = _strip_ns(el.tag)
        if tag.lower() not in _ALLOWED_SVG_TAGS:
            return None
        new_el = ET.Element(tag)
        for k, v in el.attrib.items():
            attr = _strip_ns(k)
            attr_low = attr.lower()
            if attr_low.startswith("on") or attr_low in {"href", "xlink:href"}:
                continue
            if not _ALLOWED_ATTR_RE.match(attr):
                continue
            if _DANGEROUS_VAL_RE.search(v):
                continue
            new_el.attrib[attr] = v
        if el.text:
            new_el.text = el.text
        for child in list(el):
            cleaned = clean_el(child)
            if cleaned is not None:
                if child.tail:
                    cleaned.tail = child.tail
                new_el.append(cleaned)
        return new_el

    cleaned_root = clean_el(root)
    if cleaned_root is None:
        return ""
    cleaned_root.attrib.setdefault("xmlns", "http://www.w3.org/2000/svg")
    cleaned_root.attrib.setdefault("role", "img")
    return ET.tostring(cleaned_root, encoding="unicode")


def _fmt_num(val: float) -> str:
    if not math.isfinite(val):
        return "0"
    av = abs(val)
    if av == 0:
        return "0"
    if av >= 10000 or av < 0.001:
        return f"{val:.2e}"
    if abs(val - round(val)) < 1e-6 and av < 10000:
        return str(int(round(val)))
    if av >= 100:
        return f"{val:.1f}"
    if av >= 1:
        return f"{val:.2f}"
    return f"{val:.3f}"


def _coerce_series(series_raw: Any) -> list[dict[str, Any]]:
    """Normalize series list into [{label, points: [(x, y), ...]}] or categorical bars."""
    if not isinstance(series_raw, list):
        return []
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(series_raw):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or item.get("name") or f"Series {idx + 1}")
        points: list[tuple[float, float]] = []
        raw_pts = item.get("points")
        if isinstance(raw_pts, list):
            for p_idx, pt in enumerate(raw_pts):
                if isinstance(pt, dict) and "y" in pt:
                    try:
                        x = float(pt.get("x", p_idx))
                        y = float(pt["y"])
                        if math.isfinite(x) and math.isfinite(y):
                            points.append((x, y))
                    except (TypeError, ValueError):
                        continue
                elif isinstance(pt, (list, tuple)) and len(pt) >= 2:
                    try:
                        x, y = float(pt[0]), float(pt[1])
                        if math.isfinite(x) and math.isfinite(y):
                            points.append((x, y))
                    except (TypeError, ValueError):
                        continue
        elif isinstance(item.get("x"), list) and isinstance(item.get("y"), list):
            for xv, yv in zip(item["x"], item["y"]):
                try:
                    x, y = float(xv), float(yv)
                    if math.isfinite(x) and math.isfinite(y):
                        points.append((x, y))
                except (TypeError, ValueError):
                    continue
        if points:
            out.append({"label": label, "points": points})
    return out


def render_benchmark_svg(
    *,
    title: str = "Empirical Benchmark",
    x_label: str = "Parameter",
    y_label: str = "Metric",
    series: Any = None,
    metrics: dict[str, Any] | None = None,
    baseline_metrics: dict[str, Any] | None = None,
) -> str:
    """Render a crisp, dark/light-adaptive SVG chart from numeric benchmark series or scalar metrics."""
    parsed_series = _coerce_series(series)
    if parsed_series:
        return _render_line_chart_svg(
            title=title,
            x_label=x_label,
            y_label=y_label,
            series=parsed_series,
        )
    return _render_bar_chart_svg(
        title=title,
        metrics=metrics or {},
        baseline_metrics=baseline_metrics,
    )


def _render_line_chart_svg(
    *,
    title: str,
    x_label: str,
    y_label: str,
    series: list[dict[str, Any]],
) -> str:
    width, height = 720, 320
    pad_l, pad_r, pad_t, pad_b = 68, 28, 44, 54
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    all_x = [pt[0] for s in series for pt in s["points"]]
    all_y = [pt[1] for s in series for pt in s["points"]]
    x_min, x_max = min(all_x), max(all_x)
    y_min, y_max = min(all_y), max(all_y)

    if math.isclose(x_min, x_max):
        x_min -= 1.0
        x_max += 1.0
    if math.isclose(y_min, y_max):
        span = abs(y_min) * 0.2 if y_min != 0 else 1.0
        y_min -= span
        y_max += span
    else:
        margin = (y_max - y_min) * 0.1
        y_min = min(0.0, y_min - margin) if y_min >= 0 and y_min <= (y_max - y_min) * 0.25 else y_min - margin
        y_max += margin

    def sx(x: float) -> float:
        return pad_l + ((x - x_min) / (x_max - x_min)) * plot_w

    def sy(y: float) -> float:
        return pad_t + plot_h - ((y - y_min) / (y_max - y_min)) * plot_h

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="100%" height="100%" role="img" aria-label="{html.escape(title)}">',
        f"<title>{html.escape(title)}</title>",
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="8" fill="var(--bg-code, #080c18)" />',
        f'<text x="{pad_l}" y="26" fill="var(--text-primary, #eceef5)" '
        f'font-family="ui-monospace, SF Mono, Menlo, monospace" font-size="13" font-weight="600">'
        f"{html.escape(title[:76])}</text>",
    ]

    # Horizontal gridlines & Y ticks
    y_ticks = 5
    for i in range(y_ticks):
        frac = i / (y_ticks - 1)
        val = y_min + frac * (y_max - y_min)
        py = sy(val)
        parts.append(
            f'<line x1="{pad_l}" y1="{py:.1f}" x2="{width - pad_r}" y2="{py:.1f}" '
            f'stroke="var(--border, #202a4d)" stroke-width="1" stroke-dasharray="3 3" />'
        )
        parts.append(
            f'<text x="{pad_l - 10}" y="{py + 4:.1f}" text-anchor="end" '
            f'fill="var(--text-muted, #8489a3)" font-family="ui-monospace, SF Mono, Menlo, monospace" '
            f'font-size="10.5">{html.escape(_fmt_num(val))}</text>'
        )

    # X ticks (use unique sorted x points if small count, otherwise 5 evenly spaced)
    unique_x = sorted(set(all_x))
    x_tick_vals = unique_x if 2 <= len(unique_x) <= 7 else [
        x_min + (i / 4) * (x_max - x_min) for i in range(5)
    ]
    for xv in x_tick_vals:
        px = sx(xv)
        parts.append(
            f'<line x1="{px:.1f}" y1="{pad_t}" x2="{px:.1f}" y2="{pad_t + plot_h}" '
            f'stroke="var(--border, #202a4d)" stroke-width="1" stroke-opacity="0.45" />'
        )
        parts.append(
            f'<text x="{px:.1f}" y="{pad_t + plot_h + 18}" text-anchor="middle" '
            f'fill="var(--text-muted, #8489a3)" font-family="ui-monospace, SF Mono, Menlo, monospace" '
            f'font-size="10.5">{html.escape(_fmt_num(xv))}</text>'
        )

    # Axes border
    parts.append(
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + plot_h}" '
        f'stroke="var(--border-strong, #2f3d6e)" stroke-width="1.2" />'
    )
    parts.append(
        f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" y2="{pad_t + plot_h}" '
        f'stroke="var(--border-strong, #2f3d6e)" stroke-width="1.2" />'
    )

    # Series paths & markers
    for idx, s in enumerate(series):
        color_css, _ = _SERIES_PALETTE[idx % len(_SERIES_PALETTE)]
        pts = sorted(s["points"], key=lambda item: item[0])
        path_cmds = " ".join(
            f"{'M' if i == 0 else 'L'} {sx(px):.2f} {sy(py):.2f}" for i, (px, py) in enumerate(pts)
        )
        parts.append(
            f'<path d="{path_cmds}" fill="none" stroke="{color_css}" stroke-width="2.2" '
            f'stroke-linejoin="round" stroke-linecap="round" />'
        )
        for px, py in pts:
            cx, cy = sx(px), sy(py)
            parts.append(
                f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="3.6" fill="{color_css}" '
                f'stroke="var(--bg-code, #080c18)" stroke-width="1.4">'
                f"<title>{html.escape(s['label'])}: ({_fmt_num(px)}, {_fmt_num(py)})</title></circle>"
            )

    # Legend (top right)
    legend_x = width - pad_r
    for idx in range(len(series) - 1, -1, -1):
        s = series[idx]
        color_css, _ = _SERIES_PALETTE[idx % len(_SERIES_PALETTE)]
        lbl = s["label"][:22]
        est_w = max(72, len(lbl) * 6.8 + 22)
        legend_x -= est_w
        parts.append(
            f'<rect x="{legend_x:.1f}" y="17" width="10" height="3" rx="1.5" fill="{color_css}" />'
        )
        parts.append(
            f'<text x="{legend_x + 14:.1f}" y="22" fill="var(--text-secondary, #b6bacb)" '
            f'font-family="ui-monospace, SF Mono, Menlo, monospace" font-size="10.5">{html.escape(lbl)}</text>'
        )

    # Axis labels
    parts.append(
        f'<text x="{pad_l + plot_w / 2:.1f}" y="{height - 12}" text-anchor="middle" '
        f'fill="var(--text-secondary, #b6bacb)" font-family="ui-monospace, SF Mono, Menlo, monospace" '
        f'font-size="11">{html.escape(x_label[:48])}</text>'
    )
    parts.append(
        f'<text x="16" y="{pad_t + plot_h / 2:.1f}" text-anchor="middle" '
        f'transform="rotate(-90 16 {pad_t + plot_h / 2:.1f})" '
        f'fill="var(--text-secondary, #b6bacb)" font-family="ui-monospace, SF Mono, Menlo, monospace" '
        f'font-size="11">{html.escape(y_label[:36])}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def _render_bar_chart_svg(
    *,
    title: str,
    metrics: dict[str, Any],
    baseline_metrics: dict[str, Any] | None = None,
) -> str:
    numeric: list[tuple[str, float]] = []
    for k, v in metrics.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)):
            numeric.append((k, float(v)))
    numeric = numeric[:8]

    width, height = 720, 300
    pad_l, pad_r, pad_t, pad_b = 58, 28, 46, 56
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="100%" height="100%" role="img" aria-label="{html.escape(title)}">',
        f"<title>{html.escape(title)}</title>",
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="8" fill="var(--bg-code, #080c18)" />',
        f'<text x="{pad_l}" y="26" fill="var(--text-primary, #eceef5)" '
        f'font-family="ui-monospace, SF Mono, Menlo, monospace" font-size="13" font-weight="600">'
        f"{html.escape(title[:76])}</text>",
    ]

    if not numeric:
        parts.append(
            f'<text x="{width / 2:.1f}" y="{height / 2:.1f}" text-anchor="middle" '
            f'fill="var(--text-muted, #8489a3)" font-family="ui-monospace, SF Mono, Menlo, monospace" '
            f'font-size="12">No numeric benchmark metrics recorded yet.</text>'
        )
        parts.append("</svg>")
        return "\n".join(parts)

    vals = [abs(v) for _, v in numeric]
    if baseline_metrics:
        for k, _ in numeric:
            bv = baseline_metrics.get(k)
            if isinstance(bv, (int, float)) and not isinstance(bv, bool) and math.isfinite(float(bv)):
                vals.append(abs(float(bv)))
    max_v = max(vals) if vals and max(vals) > 0 else 1.0

    for i in range(4):
        frac = i / 3
        py = pad_t + plot_h - frac * plot_h
        parts.append(
            f'<line x1="{pad_l}" y1="{py:.1f}" x2="{width - pad_r}" y2="{py:.1f}" '
            f'stroke="var(--border, #202a4d)" stroke-width="1" stroke-dasharray="3 3" />'
        )
        parts.append(
            f'<text x="{pad_l - 8}" y="{py + 4:.1f}" text-anchor="end" '
            f'fill="var(--text-muted, #8489a3)" font-family="ui-monospace, SF Mono, Menlo, monospace" '
            f'font-size="10">{html.escape(_fmt_num(frac * max_v))}</text>'
        )

    slot_w = plot_w / len(numeric)
    for idx, (k, v) in enumerate(numeric):
        cx = pad_l + idx * slot_w + slot_w / 2
        bar_w = min(44.0, slot_w * 0.45)
        bh = (abs(v) / max_v) * plot_h
        by = pad_t + plot_h - bh
        color_css, _ = _SERIES_PALETTE[idx % len(_SERIES_PALETTE)]
        parts.append(
            f'<rect x="{cx - bar_w / 2:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{max(2.0, bh):.1f}" '
            f'rx="3" fill="{color_css}" />'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{max(pad_t + 10, by - 6):.1f}" text-anchor="middle" '
            f'fill="var(--text-primary, #eceef5)" font-family="ui-monospace, SF Mono, Menlo, monospace" '
            f'font-size="10.5">{html.escape(_fmt_num(v))}</text>'
        )
        short_k = k if len(k) <= 14 else k[:13] + "…"
        parts.append(
            f'<text x="{cx:.1f}" y="{pad_t + plot_h + 18}" text-anchor="middle" '
            f'fill="var(--text-secondary, #b6bacb)" font-family="ui-monospace, SF Mono, Menlo, monospace" '
            f'font-size="10">{html.escape(short_k)}</text>'
        )

    parts.append(
        f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" y2="{pad_t + plot_h}" '
        f'stroke="var(--border-strong, #2f3d6e)" stroke-width="1.2" />'
    )
    parts.append("</svg>")
    return "\n".join(parts)
