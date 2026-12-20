from dataclasses import dataclass, asdict
from functools import lru_cache
from io import BytesIO
from typing import Dict, List, Literal, Tuple
from PIL import Image, ImageDraw, ImageFilter

RGB = Tuple[int, int, int]
Variant = Literal["cover", "divider", "content", "closing"]


@dataclass(frozen=True)
class ThemeSpec:
    id: str
    name: str
    subtitle: str
    category: str
    is_dark: bool
    # Hex colors for UI & Word
    cover_start: str
    cover_end: str
    primary: str
    secondary: str
    accent: str
    content_bg: str
    content_bg_end: str
    card_bg: str
    card_border: str
    text_primary: str
    text_secondary: str
    cover_text: str
    cover_muted: str
    badge_bg: str
    badge_text: str
    pattern: Literal["geometric", "chalkboard", "aurora", "grid_glow", "editorial", "botanical", "sunset_orbs", "swiss"]

    def to_public_dict(self) -> Dict:
        return asdict(self)


THEMES: Dict[str, ThemeSpec] = {
    "academic_navy": ThemeSpec(
        id="academic_navy",
        name="Học Thuật Navy",
        subtitle="Trang trọng, rõ nét — chuẩn bài giảng đại học & hội thảo",
        category="Học thuật",
        is_dark=False,
        cover_start="#0F2557",
        cover_end="#1E40AF",
        primary="#1E3A8A",
        secondary="#2563EB",
        accent="#F59E0B",
        content_bg="#F8FAFC",
        content_bg_end="#EFF6FF",
        card_bg="#FFFFFF",
        card_border="#DBEAFE",
        text_primary="#0F172A",
        text_secondary="#475569",
        cover_text="#FFFFFF",
        cover_muted="#CBD5E1",
        badge_bg="#DBEAFE",
        badge_text="#1E40AF",
        pattern="geometric",
    ),
    "chalkboard_edu": ThemeSpec(
        id="chalkboard_edu",
        name="Bảng Xanh Giáo Dục",
        subtitle="Phong cách lớp học cổ điển, ấm áp & gần gũi học sinh",
        category="Giáo dục",
        is_dark=False,
        cover_start="#133A2E",
        cover_end="#1F5645",
        primary="#164E3F",
        secondary="#0D9488",
        accent="#EAB308",
        content_bg="#FCFBF7",
        content_bg_end="#F2F7F4",
        card_bg="#FFFFFF",
        card_border="#D1E7DD",
        text_primary="#142820",
        text_secondary="#4A6358",
        cover_text="#F8FAFC",
        cover_muted="#A7F3D0",
        badge_bg="#D1FAE5",
        badge_text="#065F46",
        pattern="chalkboard",
    ),
    "aurora_violet": ThemeSpec(
        id="aurora_violet",
        name="Aurora Hiện Đại",
        subtitle="Chuyển sắc tím – xanh mượt mà, trẻ trung & thu hút",
        category="Hiện đại",
        is_dark=False,
        cover_start="#2E1065",
        cover_end="#4F46E5",
        primary="#4338CA",
        secondary="#7C3AED",
        accent="#06B6D4",
        content_bg="#FAF9FF",
        content_bg_end="#F1F5FF",
        card_bg="#FFFFFF",
        card_border="#E0E7FF",
        text_primary="#1E1B4B",
        text_secondary="#5B5884",
        cover_text="#FFFFFF",
        cover_muted="#DDD6FE",
        badge_bg="#EDE9FE",
        badge_text="#5B21B6",
        pattern="aurora",
    ),
    "midnight_tech": ThemeSpec(
        id="midnight_tech",
        name="Midnight Dark Pro",
        subtitle="Nền tối Keynote sang trọng với ánh sáng xanh công nghệ",
        category="Dark Mode",
        is_dark=True,
        cover_start="#070B19",
        cover_end="#111C3A",
        primary="#38BDF8",
        secondary="#818CF8",
        accent="#22D3EE",
        content_bg="#0B1120",
        content_bg_end="#111827",
        card_bg="#162036",
        card_border="#263554",
        text_primary="#F1F5F9",
        text_secondary="#94A3B8",
        cover_text="#FFFFFF",
        cover_muted="#94A3B8",
        badge_bg="#1E293B",
        badge_text="#38BDF8",
        pattern="grid_glow",
    ),
    "warm_editorial": ThemeSpec(
        id="warm_editorial",
        name="Giấy Cổ Điển",
        subtitle="Tông kem ấm & đỏ đô tinh tế — hợp Văn học, Ngôn ngữ, Sử",
        category="Văn học",
        is_dark=False,
        cover_start="#4A1525",
        cover_end="#7C2438",
        primary="#7C2438",
        secondary="#B45309",
        accent="#D97706",
        content_bg="#FBF8F3",
        content_bg_end="#F5EDE1",
        card_bg="#FFFFFF",
        card_border="#E8DAC6",
        text_primary="#2B1D1A",
        text_secondary="#6B534B",
        cover_text="#FFFBEB",
        cover_muted="#FDE68A",
        badge_bg="#FEF3C7",
        badge_text="#92400E",
        pattern="editorial",
    ),
    "emerald_nature": ThemeSpec(
        id="emerald_nature",
        name="Thiên Nhiên Xanh Ngọc",
        subtitle="Tươi mát, cân bằng & dễ chịu cho mắt khi thuyết trình dài",
        category="Tự nhiên",
        is_dark=False,
        cover_start="#064E3B",
        cover_end="#0F766E",
        primary="#0F766E",
        secondary="#059669",
        accent="#34D399",
        content_bg="#F4FBF8",
        content_bg_end="#ECFDF5",
        card_bg="#FFFFFF",
        card_border="#C6F0DF",
        text_primary="#0F2E26",
        text_secondary="#456B60",
        cover_text="#FFFFFF",
        cover_muted="#A7F3D0",
        badge_bg="#CCFBF1",
        badge_text="#0F766E",
        pattern="botanical",
    ),
    "sunset_creative": ThemeSpec(
        id="sunset_creative",
        name="Hoàng Hôn Sáng Tạo",
        subtitle="Sắc cam san hô – mận nổi bật, giàu năng lượng & cảm hứng",
        category="Sáng tạo",
        is_dark=False,
        cover_start="#7C2D12",
        cover_end="#BE185D",
        primary="#C2410C",
        secondary="#DB2777",
        accent="#F59E0B",
        content_bg="#FFFBF7",
        content_bg_end="#FFF1F2",
        card_bg="#FFFFFF",
        card_border="#FED7AA",
        text_primary="#2C1611",
        text_secondary="#734A40",
        cover_text="#FFFFFF",
        cover_muted="#FDE68A",
        badge_bg="#FFEDD5",
        badge_text="#C2410C",
        pattern="sunset_orbs",
    ),
    "minimal_swiss": ThemeSpec(
        id="minimal_swiss",
        name="Tối Giản Thụy Sĩ",
        subtitle="Trắng tinh gọn, lưới sắc nét & nhấn xanh hiện đại",
        category="Tối giản",
        is_dark=False,
        cover_start="#18181B",
        cover_end="#27272A",
        primary="#18181B",
        secondary="#2563EB",
        accent="#EF4444",
        content_bg="#FFFFFF",
        content_bg_end="#F4F4F5",
        card_bg="#FFFFFF",
        card_border="#E4E4E7",
        text_primary="#09090B",
        text_secondary="#52525B",
        cover_text="#FFFFFF",
        cover_muted="#A1A1AA",
        badge_bg="#F4F4F5",
        badge_text="#18181B",
        pattern="swiss",
    ),
}


def get_theme(theme_id: str) -> ThemeSpec:
    return THEMES.get(theme_id, THEMES["academic_navy"])


def list_themes() -> List[Dict]:
    return [t.to_public_dict() for t in THEMES.values()]


def hex_to_rgb(hex_color: str) -> RGB:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _create_gradient(width: int, height: int, c1: RGB, c2: RGB, diagonal: bool = True) -> Image.Image:
    """Fast vectorized-style gradient via 2D interpolation scaled up smoothly."""
    small_w, small_h = 160, 90
    base = Image.new("RGB", (small_w, small_h))
    px = base.load()
    if px is not None:
        for y in range(small_h):
            ty = y / (small_h - 1)
            for x in range(small_w):
                tx = x / (small_w - 1)
                t = (tx * 0.65 + ty * 0.35) if diagonal else ty
                r = int(c1[0] + (c2[0] - c1[0]) * t)
                g = int(c1[1] + (c2[1] - c1[1]) * t)
                b = int(c1[2] + (c2[2] - c1[2]) * t)
                px[x, y] = (r, g, b)
    return base.resize((width, height), Image.Resampling.BICUBIC)


def _draw_soft_orb(
    canvas: Image.Image,
    cx: int,
    cy: int,
    radius: int,
    color: RGB,
    alpha: int,
    blur: int = 70,
) -> None:
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.ellipse(
        (cx - radius, cy - radius, cx + radius, cy + radius),
        fill=(color[0], color[1], color[2], alpha),
    )
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=blur))
    canvas.alpha_composite(overlay)


def _draw_dot_grid(
    canvas: Image.Image,
    x0: int,
    y0: int,
    cols: int,
    rows: int,
    step: int,
    dot_r: int,
    color: RGB,
    alpha: int,
) -> None:
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    rgba = (color[0], color[1], color[2], alpha)
    for r in range(rows):
        for c in range(cols):
            cx = x0 + c * step
            cy = y0 + r * step
            draw.ellipse((cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r), fill=rgba)
    canvas.alpha_composite(overlay)


@lru_cache(maxsize=64)
def render_slide_background(theme_id: str, variant: Variant = "content") -> bytes:
    """
    Renders a crisp 1600x900 (16:9) PNG slide background tailored to the selected sample theme
    and slide variant ('cover', 'divider', 'content', 'closing').
    """
    theme = get_theme(theme_id)
    W, H = 1600, 900

    c_start = hex_to_rgb(theme.cover_start)
    c_end = hex_to_rgb(theme.cover_end)
    c_prim = hex_to_rgb(theme.primary)
    c_sec = hex_to_rgb(theme.secondary)
    c_acc = hex_to_rgb(theme.accent)
    c_bg1 = hex_to_rgb(theme.content_bg)
    c_bg2 = hex_to_rgb(theme.content_bg_end)

    is_hero = variant in ("cover", "divider", "closing")

    if is_hero:
        img = _create_gradient(W, H, c_start, c_end, diagonal=True).convert("RGBA")
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        if theme.pattern == "geometric":
            _draw_soft_orb(img, int(W * 0.88), int(H * 0.16), 340, c_sec, 95, blur=80)
            _draw_soft_orb(img, int(W * 0.12), int(H * 0.92), 260, c_acc, 45, blur=90)
            # Crisp geometric diagonal ribbons
            draw.polygon([(W - 420, 0), (W, 0), (W, 480)], fill=(255, 255, 255, 22))
            draw.polygon([(W - 220, 0), (W, 0), (W, 260)], fill=(c_acc[0], c_acc[1], c_acc[2], 42))
            draw.ellipse((W - 520, H - 360, W + 120, H + 280), outline=(255, 255, 255, 32), width=3)
            _draw_dot_grid(img, W - 260, H - 220, 7, 5, 28, 3, (255, 255, 255), 55)

        elif theme.pattern == "chalkboard":
            # Subtle chalkboard grid + warm wooden border frame
            for x in range(80, W, 64):
                draw.line([(x, 0), (x, H)], fill=(255, 255, 255, 14), width=1)
            for y in range(60, H, 64):
                draw.line([(0, y), (W, y)], fill=(255, 255, 255, 14), width=1)
            _draw_soft_orb(img, int(W * 0.5), int(H * 0.45), 480, (255, 255, 255), 24, blur=110)
            draw.rounded_rectangle((36, 36, W - 36, H - 36), radius=24, outline=(c_acc[0], c_acc[1], c_acc[2], 125), width=4)
            draw.rounded_rectangle((50, 50, W - 50, H - 50), radius=18, outline=(255, 255, 255, 42), width=2)

        elif theme.pattern == "aurora":
            _draw_soft_orb(img, int(W * 0.82), int(H * 0.22), 380, c_acc, 110, blur=100)
            _draw_soft_orb(img, int(W * 0.18), int(H * 0.80), 360, c_sec, 120, blur=110)
            _draw_soft_orb(img, int(W * 0.55), int(H * 0.90), 260, (236, 72, 153), 75, blur=100)
            draw.ellipse((W - 460, -140, W + 160, 480), outline=(255, 255, 255, 42), width=2)
            _draw_dot_grid(img, 80, H - 180, 6, 4, 24, 2, (255, 255, 255), 55)

        elif theme.pattern == "grid_glow":
            # Sleek tech grid + glowing cyan orbs
            for x in range(0, W, 72):
                draw.line([(x, 0), (x, H)], fill=(56, 189, 248, 22), width=1)
            for y in range(0, H, 72):
                draw.line([(0, y), (W, y)], fill=(56, 189, 248, 22), width=1)
            _draw_soft_orb(img, int(W * 0.84), int(H * 0.24), 340, c_prim, 90, blur=110)
            _draw_soft_orb(img, int(W * 0.14), int(H * 0.85), 320, c_sec, 85, blur=110)
            draw.line([(72, 72), (320, 72)], fill=(c_acc[0], c_acc[1], c_acc[2], 185), width=4)

        elif theme.pattern == "editorial":
            _draw_soft_orb(img, int(W * 0.85), int(H * 0.20), 320, c_acc, 55, blur=100)
            draw.rectangle((48, 48, W - 48, H - 48), outline=(253, 230, 138, 115), width=2)
            draw.rectangle((60, 60, W - 60, H - 60), outline=(255, 255, 255, 42), width=1)
            for cx, cy in [(48, 48), (W - 48, 48), (48, H - 48), (W - 48, H - 48)]:
                draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=(253, 230, 138, 180))

        elif theme.pattern == "botanical":
            _draw_soft_orb(img, int(W * 0.88), int(H * 0.18), 360, c_acc, 85, blur=95)
            _draw_soft_orb(img, int(W * 0.10), int(H * 0.88), 300, c_sec, 80, blur=95)
            draw.arc((W - 620, -180, W + 220, 660), start=90, end=270, fill=(255, 255, 255, 48), width=4)
            draw.arc((W - 520, -120, W + 180, 580), start=90, end=270, fill=(c_acc[0], c_acc[1], c_acc[2], 78), width=3)
            draw.arc((-240, H - 440, 440, H + 240), start=270, end=90, fill=(255, 255, 255, 36), width=3)

        elif theme.pattern == "sunset_orbs":
            _draw_soft_orb(img, int(W * 0.84), int(H * 0.25), 360, c_acc, 115, blur=95)
            _draw_soft_orb(img, int(W * 0.22), int(H * 0.86), 340, (244, 114, 182), 95, blur=100)
            draw.ellipse((W - 360, 90, W - 120, 330), fill=(255, 255, 255, 28))
            draw.ellipse((W - 240, 210, W - 40, 410), outline=(255, 255, 255, 58), width=3)

        else:  # swiss
            _draw_dot_grid(img, W - 380, 90, 10, 8, 30, 3, (255, 255, 255), 40)
            draw.rectangle((0, 0, 28, H), fill=(c_sec[0], c_sec[1], c_sec[2], 235))
            draw.rectangle((28, 0, 38, H), fill=(c_acc[0], c_acc[1], c_acc[2], 220))
            draw.line([(96, H - 96), (W - 96, H - 96)], fill=(255, 255, 255, 45), width=2)

        if variant == "divider":
            draw.rectangle((0, 0, 18, H), fill=(c_acc[0], c_acc[1], c_acc[2], 235))

        img.alpha_composite(overlay)
    else:
        # Clean, readable content canvas with subtle tasteful visual framing
        img = _create_gradient(W, H, c_bg1, c_bg2, diagonal=False).convert("RGBA")
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        if theme.is_dark:
            for x in range(0, W, 96):
                draw.line([(x, 0), (x, H)], fill=(56, 189, 248, 16), width=1)
            for y in range(0, H, 96):
                draw.line([(0, y), (W, y)], fill=(56, 189, 248, 16), width=1)
            _draw_soft_orb(img, int(W * 0.94), int(H * 0.08), 260, c_prim, 45, blur=100)
            _draw_soft_orb(img, int(W * 0.06), int(H * 0.95), 240, c_sec, 40, blur=100)
            draw.rectangle((0, 0, W, 8), fill=(c_prim[0], c_prim[1], c_prim[2], 220))
            draw.line([(64, H - 62), (W - 64, H - 62)], fill=(255, 255, 255, 28), width=1)
        else:
            _draw_soft_orb(img, int(W * 0.95), int(H * 0.06), 280, c_sec, 24, blur=95)
            _draw_soft_orb(img, int(W * 0.04), int(H * 0.96), 220, c_acc, 20, blur=90)

            draw.rectangle((0, 0, W, 10), fill=(c_prim[0], c_prim[1], c_prim[2], 255))
            draw.rectangle((0, 10, int(W * 0.28), 14), fill=(c_acc[0], c_acc[1], c_acc[2], 235))

            if theme.pattern == "editorial":
                draw.rectangle((28, 28, W - 28, H - 28), outline=(c_prim[0], c_prim[1], c_prim[2], 36), width=2)
            elif theme.pattern == "swiss":
                _draw_dot_grid(img, W - 220, 48, 6, 4, 24, 2, c_prim, 28)
                draw.rectangle((0, 0, 12, H), fill=(c_sec[0], c_sec[1], c_sec[2], 230))
            elif theme.pattern == "chalkboard":
                draw.line([(64, H - 62), (W - 64, H - 62)], fill=(c_prim[0], c_prim[1], c_prim[2], 45), width=2)
            else:
                _draw_dot_grid(img, W - 210, H - 140, 6, 3, 24, 2, c_prim, 25)
                draw.line([(64, H - 62), (W - 64, H - 62)], fill=(c_prim[0], c_prim[1], c_prim[2], 32), width=1)

        img.alpha_composite(overlay)

    buf = BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()
