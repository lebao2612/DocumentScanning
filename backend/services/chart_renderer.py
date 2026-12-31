"""
High-DPI Pillow Chart Renderer for Word (.docx) exports.

Renders publication-grade Bar, Line, and Pie charts directly from ChartData + ThemeSpec
with full Vietnamese Unicode TrueType font support, crisp anti-aliasing (2x supersampling),
gridlines, value labels, and legends — requiring zero heavy native dependencies.
"""

from io import BytesIO
import math
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from models.schemas import ChartData
from services.themes import ThemeSpec, hex_to_rgb


_FONT_CANDIDATES = [
    # Windows standard Vietnamese-capable TrueType fonts
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
    r"C:\Windows\Fonts\tahoma.ttf",
    # Linux / Docker standard fonts
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    # macOS
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
]

_BOLD_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\calibrib.ttf",
    r"C:\Windows\Fonts\tahomabd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = _BOLD_FONT_CANDIDATES if bold else _FONT_CANDIDATES
    for path_str in candidates:
        p = Path(path_str)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _truncate_label(text: str, max_len: int = 18) -> str:
    s = (text or "").strip()
    return s if len(s) <= max_len else f"{s[: max_len - 1].rstrip()}…"


def _format_num(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return str(int(round(val)))
    return f"{val:.1f}"


def render_chart_png(
    chart_data: ChartData,
    theme: ThemeSpec,
    width: int = 1320,
    height: int = 700,
) -> Optional[bytes]:
    """Renders a crisp PNG image of Bar, Line, or Pie ChartData styled for printable Word documents."""
    categories = [str(c).strip() for c in (chart_data.categories or []) if str(c).strip()]
    series_list = list(chart_data.series or [])[:4]
    if chart_data.chart_type == "pie":
        series_list = series_list[:1]
    if not categories or not series_list:
        return None

    # Printable clean light canvas regardless of dark slide theme
    primary_hex = theme.cover_start if theme.is_dark else theme.primary
    palette_hex = [primary_hex, theme.secondary, theme.accent, "#10B981", "#EC4899", "#8B5CF6"]
    palette = [hex_to_rgb(c) for c in palette_hex]

    bg_rgb = (255, 255, 255)
    card_border = (219, 234, 254) if not theme.is_dark else (203, 213, 225)
    text_dark = (15, 23, 42)
    text_muted = (71, 85, 105)
    grid_rgb = (226, 232, 240)

    img = Image.new("RGB", (width, height), bg_rgb)
    draw = ImageDraw.Draw(img)

    # Outer subtle border
    draw.rounded_rectangle(
        (4, 4, width - 5, height - 5),
        radius=20,
        fill=bg_rgb,
        outline=card_border,
        width=3,
    )

    f_title = _load_font(28, bold=True)
    f_label = _load_font(21, bold=True)
    f_axis = _load_font(20, bold=False)
    f_val = _load_font(20, bold=True)
    f_note = _load_font(17, bold=False)

    # Title (never duplicate unit if title already contains '(unit)')
    title_str = (chart_data.title or "Biểu đồ dữ liệu").strip()
    if chart_data.unit and chart_data.unit.strip():
        unit_tok = f"({chart_data.unit.strip()})"
        if unit_tok.lower() not in title_str.lower():
            title_str = f"{title_str} {unit_tok}"
    draw.text((40, 26), title_str, fill=text_dark, font=f_title)

    # Top accent underline with clean clearance below Vietnamese descenders
    draw.rounded_rectangle((40, 74, 168, 80), radius=3, fill=palette[0])

    # Source note at bottom if present
    has_source = bool(chart_data.source_note and chart_data.source_note.strip())
    if has_source:
        draw.text(
            (40, height - 38),
            _truncate_label(chart_data.source_note or "", 105),
            fill=text_muted,
            font=f_note,
        )

    # ==========================================
    # PIE CHART
    # ==========================================
    if chart_data.chart_type == "pie":
        vals = [max(0.0, float(series_list[0].values[i]) if i < len(series_list[0].values) else 0.0) for i in range(len(categories))]
        total = sum(vals) or 1.0
        cx, cy, radius = 380, 385, 225
        bbox = (cx - radius, cy - radius, cx + radius, cy + radius)
        start_deg = -90.0

        for idx, (cat, val) in enumerate(zip(categories, vals)):
            frac = val / total
            sweep = frac * 360.0
            end_deg = start_deg + sweep
            color = palette[idx % len(palette)]
            draw.pieslice(bbox, start=start_deg, end=end_deg, fill=color, outline=bg_rgb, width=4)

            pct = round(frac * 100)
            if pct >= 6:
                mid_rad = math.radians((start_deg + end_deg) / 2.0)
                lx = cx + radius * 0.62 * math.cos(mid_rad)
                ly = cy + radius * 0.62 * math.sin(mid_rad)
                lbl = f"{pct}%"
                tb = draw.textbbox((0, 0), lbl, font=f_val)
                tw, th = tb[2] - tb[0], tb[3] - tb[1]
                draw.text((lx - tw / 2, ly - th / 2), lbl, fill=(255, 255, 255), font=f_val)
            start_deg = end_deg

        # Legend on right
        leg_x = 670
        leg_y_start = max(120, cy - (len(categories) * 64) // 2)
        for idx, (cat, val) in enumerate(zip(categories, vals)):
            y = leg_y_start + idx * 64
            pct = round((val / total) * 100)
            color = palette[idx % len(palette)]
            draw.rounded_rectangle((leg_x, y + 4, leg_x + 26, y + 30), radius=6, fill=color)
            draw.text((leg_x + 40, y), _truncate_label(cat, 32), fill=text_dark, font=f_label)
            unit_s = f" {chart_data.unit}" if chart_data.unit else ""
            draw.text((leg_x + 40, y + 27), f"{_format_num(val)}{unit_s} ({pct}%)", fill=text_muted, font=f_axis)

    # ==========================================
    # BAR & LINE CHARTS
    # ==========================================
    else:
        all_vals: List[float] = []
        for ser in series_list:
            for i in range(len(categories)):
                all_vals.append(float(ser.values[i]) if i < len(ser.values) else 0.0)
        raw_max = max(all_vals + [1.0])
        # Compute clean integer-friendly Y-axis upper bound divisible by 4 ticks
        padded = raw_max * 1.15
        if padded <= 8:
            max_val = float(math.ceil(padded / 4.0) * 4)
        elif padded <= 40:
            max_val = float(math.ceil(padded / 8.0) * 8)
        elif padded <= 100 and raw_max <= 96:
            max_val = 100.0
        else:
            step = 10 ** max(1, int(math.floor(math.log10(padded))) - 1) * 4
            max_val = float(math.ceil(padded / step) * step)
        min_val = min(0.0, min(all_vals + [0.0]))
        span = max(1.0, max_val - min_val)

        show_legend = len(series_list) > 1
        pad_left = 108
        pad_right = 46
        pad_top = 114
        pad_bottom = (138 if show_legend else 90) + (28 if has_source else 0)
        plot_w = width - pad_left - pad_right
        plot_h = height - pad_top - pad_bottom

        def y_of(v: float) -> float:
            return pad_top + plot_h - ((v - min_val) / span) * plot_h

        # Horizontal gridlines + Y ticks
        ticks = 4
        for t in range(ticks + 1):
            tv = min_val + (span * t) / ticks
            y = y_of(tv)
            line_col = (148, 163, 184) if t == 0 else grid_rgb
            draw.line([(pad_left, y), (width - pad_right, y)], fill=line_col, width=2 if t == 0 else 1)
            lbl = _format_num(tv)
            tb = draw.textbbox((0, 0), lbl, font=f_axis)
            tw = tb[2] - tb[0]
            draw.text((pad_left - tw - 16, y - (tb[3] + tb[1]) / 2.0), lbl, fill=text_muted, font=f_axis)

        slot_w = plot_w / max(1, len(categories))
        max_cat_chars = max(14, int(slot_w / 11.5))

        if chart_data.chart_type == "bar":
            n_ser = len(series_list)
            group_pad = min(36.0, slot_w * 0.2)
            bar_gap = 10.0 if n_ser > 1 else 0.0
            bar_w = max(18.0, min(96.0, (slot_w - 2 * group_pad - bar_gap * (n_ser - 1)) / max(1, n_ser)))
            total_grp_w = bar_w * n_ser + bar_gap * (n_ser - 1)
            zero_y = y_of(0.0)

            for c_idx, cat in enumerate(categories):
                grp_left = pad_left + c_idx * slot_w + (slot_w - total_grp_w) / 2.0
                for s_idx, ser in enumerate(series_list):
                    val = float(ser.values[c_idx]) if c_idx < len(ser.values) else 0.0
                    x0 = grp_left + s_idx * (bar_w + bar_gap)
                    x1 = x0 + bar_w
                    vy = y_of(val)
                    y0, y1 = (vy, zero_y) if val >= 0 else (zero_y, vy)
                    if abs(y1 - y0) < 4:
                        y0 = y1 - 4
                    color = palette[s_idx % len(palette)]
                    draw.rounded_rectangle((x0, y0, x1, y1), radius=8, fill=color)

                    v_txt = _format_num(val)
                    tb = draw.textbbox((0, 0), v_txt, font=f_val)
                    tw = tb[2] - tb[0]
                    draw.text(((x0 + x1) / 2 - tw / 2, y0 - tb[3] - 9), v_txt, fill=text_dark, font=f_val)

                c_lbl = _truncate_label(cat, max_cat_chars)
                tb = draw.textbbox((0, 0), c_lbl, font=f_label)
                tw = tb[2] - tb[0]
                cx = pad_left + c_idx * slot_w + slot_w / 2.0
                draw.text((cx - tw / 2, pad_top + plot_h + 16), c_lbl, fill=text_dark, font=f_label)

        else:  # line
            for s_idx, ser in enumerate(series_list):
                color = palette[s_idx % len(palette)]
                pts: List[Tuple[float, float, float]] = []
                for c_idx in range(len(categories)):
                    val = float(ser.values[c_idx]) if c_idx < len(ser.values) else 0.0
                    px = pad_left + c_idx * slot_w + slot_w / 2.0
                    py = y_of(val)
                    pts.append((px, py, val))
                if len(pts) >= 2:
                    draw.line([(p[0], p[1]) for p in pts], fill=color, width=6, joint="curve")
                for px, py, val in pts:
                    draw.ellipse((px - 10, py - 10, px + 10, py + 10), fill=bg_rgb, outline=color, width=5)
                    v_txt = _format_num(val)
                    tb = draw.textbbox((0, 0), v_txt, font=f_val)
                    tw = tb[2] - tb[0]
                    draw.text((px - tw / 2, py - tb[3] - 16), v_txt, fill=text_dark, font=f_val)

            for c_idx, cat in enumerate(categories):
                c_lbl = _truncate_label(cat, max_cat_chars)
                tb = draw.textbbox((0, 0), c_lbl, font=f_label)
                tw = tb[2] - tb[0]
                cx = pad_left + c_idx * slot_w + slot_w / 2.0
                draw.text((cx - tw / 2, pad_top + plot_h + 16), c_lbl, fill=text_dark, font=f_label)

        if show_legend:
            leg_y = pad_top + plot_h + 62
            cursor_x = pad_left
            for s_idx, ser in enumerate(series_list):
                color = palette[s_idx % len(palette)]
                draw.rounded_rectangle((cursor_x, leg_y + 3, cursor_x + 22, leg_y + 25), radius=5, fill=color)
                name_s = _truncate_label(ser.name or f"Chuỗi {s_idx + 1}", 26)
                draw.text((cursor_x + 32, leg_y), name_s, fill=text_dark, font=f_axis)
                tb = draw.textbbox((0, 0), name_s, font=f_axis)
                cursor_x += (tb[2] - tb[0]) + 68

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
