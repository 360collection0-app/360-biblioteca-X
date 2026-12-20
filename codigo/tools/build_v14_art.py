#!/usr/bin/env python3
"""Coleção 360 v1.4 — arte e sons próprios, 100% gerados por código.

Nada de arte/sons/logos oficiais: fundos, selos, molduras, ícone, splash
e efeitos sonoros são desenhados/sintetizados aqui (PIL + numpy + ffmpeg).

Uso:  python3 tools/build_v14_art.py
Saídas:
  assets/bg/*.webp            8 fundos 1440x2560
  assets/art/selo-*.png       6 selos 256x256 transparentes
  assets/art/moldura-*.png    4 molduras 512x512 transparentes
  res/mipmap-*/ic_launcher.png
  res/drawable/splash.png     1080x1920
  assets/sfx/*.ogg            6 efeitos sintetizados
"""
import math
import os
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_BLACK = "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
FONT_SEMI = "/usr/share/fonts/truetype/noto/NotoSans-SemiBold.ttf"
rng = np.random.default_rng(360)


def path(*parts):
    p = os.path.join(ROOT, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def hx(c):
    c = c.lstrip("#")
    return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


def lerp(a, b, t):
    return a + (b - a) * t


def shade(color, f):
    """color tuple RGB 0-255, f<1 escurece, f>1 clareia."""
    return tuple(max(0, min(255, int(round(v * f)))) for v in color)


def font(p, size):
    return ImageFont.truetype(p, size)


# ---------------------------------------------------------------- fundos
W, H = 1440, 2560
_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
XN, YN = _xx / W, _yy / H


def vgradient(stops, tilt=0.0):
    """stops: [(pos0..1, '#hex'), ...] gradiente vertical (tilt = diagonal)."""
    t = np.clip(YN + tilt * (XN - 0.5), 0, 1)
    img = np.zeros((H, W, 3), dtype=np.float32)
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (t >= p0) & (t <= p1)
        k = np.where(m, (t - p0) / max(p1 - p0, 1e-6), 0)[..., None]
        img = np.where(m[..., None], lerp(hx(c0), hx(c1), k), img)
    img[t < stops[0][0]] = hx(stops[0][1])
    img[t > stops[-1][0]] = hx(stops[-1][1])
    return img


def glow(img, cx, cy, r, color, strength):
    d2 = ((_xx - cx * W) ** 2 + (_yy - cy * H) ** 2) / (r * W) ** 2
    g = np.exp(-d2 * 2.2)[..., None]
    return img + (hx(color) - img) * g * strength


def center_calm(img, amount=0.20, light=False):
    """Centro mais calmo (escuro nos fundos escuros) pra leitura dos cards."""
    d2 = (((XN - 0.5) / 0.62) ** 2 + ((YN - 0.52) / 0.46) ** 2)
    g = np.exp(-d2 * 1.6)[..., None]
    if light:
        return img + (255.0 - img) * g * amount
    return img * (1.0 - amount * g)


def finish(img, overlay, noise=5.5, calm=0.20, light=False, vignette=0.16):
    base = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")
    if overlay is not None:
        base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    arr = np.asarray(base).astype(np.float32)
    arr = center_calm(arr, calm, light)
    if vignette:
        d2 = ((XN - 0.5) * 1.15) ** 2 + ((YN - 0.5) * 0.72) ** 2
        arr *= (1.0 - vignette * np.clip(d2 - 0.18, 0, 1))[..., None]
    n = rng.normal(0, noise, (H, W, 1)).astype(np.float32)
    arr += n  # grão fino: evita banding e dá textura de dashboard
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def ov():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def rings(d, cx, cy, radii, color, alpha, width):
    for r in radii:
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  outline=color + (alpha,), width=width)


def tiles(d, cols, rows, x0, y0, tw, th, gap, color, alpha_fn, radius=26,
          outline_alpha=0, highlight=None, outline_color=(255, 255, 255)):
    for j in range(rows):
        for i in range(cols):
            x, y = x0 + i * (tw + gap), y0 + j * (th + gap)
            a = int(alpha_fn(i, j))
            if a <= 2:
                continue
            fill = color + (a,)
            if highlight and (i, j) in highlight:
                fill = highlight[(i, j)]
            d.rounded_rectangle([x, y, x + tw, y + th], radius=radius, fill=fill)
            if outline_alpha:
                d.rounded_rectangle([x, y, x + tw, y + th], radius=radius,
                                    outline=outline_color + (outline_alpha,), width=3)


def band(d, cx, cy, length, thick, angle_deg, color, alpha):
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    px, py = -dy, dx
    pts = [(cx + dx * s * length / 2 + px * t * thick / 2,
            cy + dy * s * length / 2 + py * t * thick / 2)
           for s, t in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
    d.polygon(pts, fill=color + (alpha,))


def wave_ribbon(d, ybase, amp, period, phase, thick, color, alpha):
    pts = [(x, ybase + amp * math.sin(2 * math.pi * x / period + phase))
           for x in range(-60, W + 61, 24)]
    d.line(pts, fill=color + (alpha,), width=thick, joint="curve")


def dots(d, n, color, alpha, rmin, rmax, ymax=1.0):
    for _ in range(n):
        x, y = rng.uniform(0, W), rng.uniform(0, H * ymax)
        r = rng.uniform(rmin, rmax)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=color + (int(alpha * rng.uniform(0.35, 1.0)),))


def bg_verde():
    img = vgradient([(0, "#1d5c14"), (0.35, "#123d10"), (0.72, "#0a2410"),
                     (1, "#06150b")], tilt=0.18)
    img = glow(img, 0.86, 0.10, 0.75, "#7ac142", 0.55)
    img = glow(img, 0.05, 0.88, 0.65, "#2e7d1e", 0.40)
    o = ov(); d = ImageDraw.Draw(o)
    rings(d, 1290, 300, [210, 340, 480, 640], (190, 240, 150), 52, 10)
    rings(d, 90, 2380, [180, 300, 440], (150, 220, 120), 34, 9)
    tiles(d, 4, 3, -90, 1780, 350, 250, 26, (210, 255, 190),
          lambda i, j: 16 + 26 * max(0, j - 0.4) + (14 if i == 3 else 0),
          outline_alpha=26, highlight={(3, 2): (122, 193, 66, 92)})
    tiles(d, 3, 2, 880, -80, 300, 210, 24, (255, 255, 255),
          lambda i, j: 20 - 8 * j, outline_alpha=30)
    band(d, 720, 620, 2200, 130, -24, (200, 255, 170), 20)
    o = o.filter(ImageFilter.GaussianBlur(2))
    return finish(img, o, noise=6.0)


def bg_aurora():
    img = vgradient([(0, "#060b26"), (0.45, "#0a1a3d"), (0.8, "#071528"),
                     (1, "#040a18")], tilt=0.10)
    img = glow(img, 0.5, 0.16, 0.85, "#1d6f6a", 0.45)
    img = glow(img, 0.9, 0.55, 0.55, "#3b2a7a", 0.35)
    o = ov(); d = ImageDraw.Draw(o)
    for k, (col, a) in enumerate([((64, 255, 190), 66), ((80, 200, 255), 52),
                                  ((150, 110, 255), 44), ((64, 255, 190), 34)]):
        wave_ribbon(d, 300 + k * 150, 130 - k * 14, 1500, k * 0.9,
                    120 - k * 18, col, a)
    wave_ribbon(d, 2260, 90, 1300, 2.0, 90, (80, 220, 200), 30)
    dots(d, 420, (255, 255, 255), 150, 1.2, 3.4, ymax=0.75)
    rings(d, 180, 2480, [200, 330], (140, 220, 255), 30, 8)
    o = o.filter(ImageFilter.GaussianBlur(26))
    # estrelas nítidas por cima do borrão
    d = ImageDraw.Draw(o)
    dots(d, 160, (255, 255, 255), 190, 1.0, 2.6, ymax=0.8)
    return finish(img, o, noise=5.0)


def bg_grade():
    img = vgradient([(0, "#161c1a"), (0.5, "#101614"), (1, "#090d0c")],
                    tilt=0.06)
    img = glow(img, 0.5, 0.02, 0.9, "#2c5a24", 0.35)
    img = glow(img, 0.95, 0.98, 0.6, "#1d4d33", 0.30)
    o = ov(); d = ImageDraw.Draw(o)
    hl = {(3, 0): (122, 193, 66, 105), (0, 6): (70, 160, 90, 80),
          (3, 9): (122, 193, 66, 70), (1, 3): (90, 190, 160, 55)}
    def alpha(i, j):
        edge = max(abs(i - 1.5) / 1.5, abs(j - 4.5) / 4.5)  # centro calmo
        return 9 + 38 * edge ** 1.6 + rng.uniform(0, 8)
    tiles(d, 4, 10, 56, 64, 302, 218, 26, (235, 245, 235), alpha,
          radius=30, outline_alpha=20, highlight=hl)
    o = o.filter(ImageFilter.GaussianBlur(1.2))
    return finish(img, o, noise=6.5, calm=0.13)


def bg_neon():
    img = vgradient([(0, "#1b0633"), (0.5, "#120826"), (1, "#070313")],
                    tilt=0.22)
    img = glow(img, 0.12, 0.14, 0.62, "#7b2ff7", 0.50)
    img = glow(img, 0.92, 0.86, 0.62, "#00b7c9", 0.42)
    o = ov(); d = ImageDraw.Draw(o)
    rings(d, 240, 360, [170, 270, 390], (255, 80, 220), 70, 9)
    rings(d, 1260, 2240, [190, 310, 450], (60, 230, 255), 66, 9)
    for k in range(5):
        band(d, 720, 420 + k * 430, 2300, 26, -32,
             (255, 80, 220) if k % 2 else (60, 230, 255), 44)
    # grade fina em perspectiva simples na base
    for i in range(13):
        x = i * 120
        d.line([(720 + (x - 720) * 0.25, 2050), (x * 1.35 - 250, 2560)],
               fill=(60, 230, 255, 42), width=4)
    for k in range(6):
        y = 2050 + int(510 * (k / 5) ** 1.8)
        d.line([(0, y), (W, y)], fill=(255, 80, 220, 36), width=4)
    glow_o = o.filter(ImageFilter.GaussianBlur(18))
    o = Image.alpha_composite(glow_o, o)
    return finish(img, o, noise=5.5)


def bg_carbono():
    img = vgradient([(0, "#2a2d30"), (0.5, "#1b1e20"), (1, "#101213")],
                    tilt=0.12)
    # trama de carbono: xadrez diagonal com sombreamento
    cell = 34
    cx = (_xx // cell).astype(np.int32)
    cy = (_yy // cell).astype(np.int32)
    checker = ((cx + cy) % 2).astype(np.float32)
    fx = (_xx % cell) / cell
    fy = (_yy % cell) / cell
    weave = np.where(checker > 0, np.sin(fx * math.pi), np.sin(fy * math.pi))
    img *= (0.90 + 0.16 * weave)[..., None]
    img = glow(img, 0.85, 0.08, 0.7, "#4a5054", 0.35)
    o = ov(); d = ImageDraw.Draw(o)
    rings(d, 1170, 250, [250, 258], (122, 193, 66), 120, 7)
    d.arc([1170 - 250, 250 - 250, 1170 + 250, 250 + 250], start=200, end=330,
          fill=(170, 230, 130, 190), width=12)
    band(d, 720, 2400, 2200, 10, -14, (122, 193, 66), 130)
    band(d, 720, 2452, 2200, 4, -14, (255, 255, 255), 60)
    tiles(d, 3, 2, -70, 1960, 330, 230, 24, (255, 255, 255),
          lambda i, j: 10 + 8 * j, outline_alpha=16)
    o = o.filter(ImageFilter.GaussianBlur(1.5))
    return finish(img, o, noise=4.5, calm=0.16)


def bg_por_do_sol():
    img = vgradient([(0, "#2a1052"), (0.34, "#7a1e5e"), (0.62, "#c73e54"),
                     (0.84, "#ef7d3c"), (1, "#f7a83c")], tilt=0.05)
    img = glow(img, 0.5, 0.70, 0.62, "#ffd76a", 0.75)
    o = ov(); d = ImageDraw.Draw(o)
    # sol baixo com faixas recortadas
    sun = ov(); sd = ImageDraw.Draw(sun)
    sd.ellipse([720 - 380, 1790 - 380, 720 + 380, 1790 + 380],
               fill=(255, 214, 110, 235))
    for k in range(5):
        y = 1830 + k * 74
        sd.rectangle([300, y, 1140, y + 14 + k * 7], fill=(0, 0, 0, 0))
    o = Image.alpha_composite(o, sun)
    d = ImageDraw.Draw(o)
    for k in range(7):  # nuvens/faixas horizontais
        y = 240 + k * 190 + rng.uniform(-30, 30)
        x0 = rng.uniform(-200, 500)
        d.rounded_rectangle([x0, y, x0 + rng.uniform(700, 1300), y + 34],
                            radius=17, fill=(255, 170, 160, 32))
    rings(d, 720, 1790, [470, 600], (255, 220, 170), 60, 8)
    dots(d, 200, (255, 255, 255), 130, 1.0, 2.6, ymax=0.34)
    o = o.filter(ImageFilter.GaussianBlur(3))
    return finish(img, o, noise=6.0, calm=0.24)


def bg_oceano():
    img = vgradient([(0, "#073a63"), (0.42, "#052c50"), (0.78, "#041e3a"),
                     (1, "#031426")], tilt=0.14)
    img = glow(img, 0.5, 0.04, 0.85, "#1e90c9", 0.50)
    img = glow(img, 0.08, 0.92, 0.55, "#0e6e8c", 0.35)
    o = ov(); d = ImageDraw.Draw(o)
    for k in range(6):
        wave_ribbon(d, 260 + k * 380, 70, 1150, k * 1.15, 64 - k * 5,
                    (90, 200, 240), 40 - k * 3)
    for _ in range(90):  # bolhas
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        r = rng.uniform(6, 42)
        d.ellipse([x - r, y - r, x + r, y + r],
                  outline=(180, 235, 255, int(rng.uniform(26, 80))), width=4)
        d.ellipse([x - r * 0.45, y - r * 0.55, x - r * 0.1, y - r * 0.2],
                  fill=(255, 255, 255, 60))
    rings(d, 1330, 240, [180, 290], (150, 225, 255), 44, 9)
    o = o.filter(ImageFilter.GaussianBlur(7))
    return finish(img, o, noise=5.5)


def bg_claro():
    img = vgradient([(0, "#f2f7ec"), (0.5, "#e2eed8"), (1, "#cbdfba")],
                    tilt=0.14)
    img = glow(img, 0.88, 0.08, 0.7, "#bfe39a", 0.55)
    img = glow(img, 0.05, 0.9, 0.6, "#cfe8c8", 0.5)
    o = ov(); d = ImageDraw.Draw(o)
    rings(d, 1300, 320, [210, 340, 490], (110, 180, 80), 66, 11)
    rings(d, 110, 2360, [190, 320], (110, 180, 80), 48, 10)
    tiles(d, 4, 3, -90, 1820, 350, 250, 26, (255, 255, 255),
          lambda i, j: 90 + 40 * j, outline_alpha=95,
          outline_color=(110, 170, 85),
          highlight={(3, 2): (150, 210, 110, 150)})
    tiles(d, 3, 2, 900, -70, 300, 210, 24, (255, 255, 255),
          lambda i, j: 110 - 30 * j, outline_alpha=95,
          outline_color=(110, 170, 85))
    band(d, 720, 640, 2200, 120, -24, (255, 255, 255), 70)
    o = o.filter(ImageFilter.GaussianBlur(2))
    return finish(img, o, noise=3.5, calm=0.35, light=True, vignette=0.05)


BACKGROUNDS = {
    "verde": bg_verde, "aurora": bg_aurora, "grade": bg_grade,
    "neon": bg_neon, "carbono": bg_carbono, "por-do-sol": bg_por_do_sol,
    "oceano": bg_oceano, "claro": bg_claro,
}


def build_backgrounds():
    for name, fn in BACKGROUNDS.items():
        img = fn()
        out = path("assets", "bg", name + ".webp")
        img.save(out, "WEBP", quality=88, method=6)
        print("bg", name, os.path.getsize(out))


# ---------------------------------------------------------------- formas
def star_points(cx, cy, r_out, r_in, n=5, rot=-math.pi / 2):
    pts = []
    for i in range(2 * n):
        r = r_out if i % 2 == 0 else r_in
        a = rot + i * math.pi / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def vgrad_img(w, h, top, bottom):
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    arr = lerp(hx(top), hx(bottom), np.broadcast_to(t, (h, w, 1)))
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def masked_gradient(size, mask, top, bottom):
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(vgrad_img(size[0], size[1], top, bottom), (0, 0), mask)
    return out


def disc_layer(size, cx, cy, r, top, bottom, scallop=0):
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    if scallop:
        pts = []
        for i in range(360):
            a = math.radians(i)
            rr = r * (1 + 0.045 * math.cos(scallop * a))
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        d.polygon(pts, fill=255)
    else:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return masked_gradient(size, mask, top, bottom)


def gloss(img, cx, cy, rx, ry, alpha=64):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(255, 255, 255, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(rx * 0.45))
    # recorta o brilho pra dentro do que já foi desenhado
    a = np.asarray(img)[:, :, 3]
    la = np.asarray(layer).copy()
    la[:, :, 3] = (la[:, :, 3].astype(np.float32) * (a / 255.0)).astype(np.uint8)
    return Image.alpha_composite(img, Image.fromarray(la, "RGBA"))


def controller(width, body_top, body_bottom, dark, accent="#7ac142"):
    """Controle genérico desenhado por formas (sem logo). Retorna RGBA."""
    w = width
    h = int(width * 0.70)
    s = w / 800.0
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    for side, ang in [(-1, 26), (1, -26)]:  # pegadas laterais
        grip = Image.new("L", (int(280 * s), int(430 * s)), 0)
        gd = ImageDraw.Draw(grip)
        gd.rounded_rectangle([0, 0, grip.width, grip.height],
                             radius=int(135 * s), fill=255)
        grip = grip.rotate(ang, expand=True, resample=Image.BILINEAR)
        gx = int((400 + side * 255) * s - grip.width / 2)
        gy = int(300 * s - grip.height / 2)
        mask.paste(grip, (gx, gy), grip)
    d.rounded_rectangle([95 * s, 55 * s, 705 * s, 385 * s],
                        radius=155 * s, fill=255)
    img = masked_gradient((w, h), mask, body_top, body_bottom)
    d = ImageDraw.Draw(img)
    dk = tuple(int(v) for v in hx(dark))
    ac = tuple(int(v) for v in hx(accent))

    def circle(cx, cy, r, fill, outline=None, ow=0):
        d.ellipse([(cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s],
                  fill=fill, outline=outline, width=int(ow * s))

    def stick(cx, cy, r):
        circle(cx, cy, r, shade(dk, 0.72))
        circle(cx, cy, r * 0.72, dk)
        circle(cx, cy, r * 0.72, None, outline=shade(dk, 1.5), ow=7)
        circle(cx - r * 0.22, cy - r * 0.26, r * 0.20, (255, 255, 255, 90))

    stick(232, 185, 60)          # analógico esquerdo
    stick(495, 335, 54)          # analógico direito
    # D-pad (cruz)
    cx, cy, arm, ln = 330, 315, 28, 78
    d.rounded_rectangle([(cx - arm) * s, (cy - ln) * s, (cx + arm) * s,
                         (cy + ln) * s], radius=14 * s, fill=dk)
    d.rounded_rectangle([(cx - ln) * s, (cy - arm) * s, (cx + ln) * s,
                         (cy + arm) * s], radius=14 * s, fill=dk)
    circle(cx, cy, 17, shade(dk, 1.45))
    # botões de ação coloridos
    bx, by, off, br = 578, 188, 60, 31
    for (dx, dy), col in [((0, -off), "#57b93c"), ((off, 0), "#e0483e"),
                          ((0, off), "#f2b63c"), ((-off, 0), "#3e7fe0")]:
        c = tuple(int(v) for v in hx(col))
        circle(bx + dx, by + dy, br, shade(c, 0.78))
        circle(bx + dx, by + dy - 4, br - 5, c)
        circle(bx + dx - 9, by + dy - 13, 8, (255, 255, 255, 110))
    # botão central: anel simples (sem logo)
    circle(400, 178, 27, shade(dk, 0.8))
    circle(400, 178, 27, None, outline=ac, ow=8)
    circle(400, 178, 8, ac)
    # start/select
    for dx in (-88, 88):
        circle(400 + dx, 178, 14, shade(dk, 1.15))
    return gloss(img, w * 0.36, h * 0.16, w * 0.34, h * 0.16, alpha=52)


# ---------------------------------------------------------------- selos
SS = 4  # supersampling: desenha em 1024, entrega 256


def medal(pal, symbol):
    S = 256 * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    light, mid, dark, deep = pal
    # fitas
    for side in (-1, 1):
        cx = 128 * SS + side * 44 * SS
        pts = [(cx - 30 * SS, 150 * SS), (cx + 30 * SS, 150 * SS),
               (cx + 38 * SS, 246 * SS), (cx, 224 * SS), (cx - 38 * SS, 246 * SS)]
        d.polygon(pts, fill=tuple(int(v) for v in hx(deep)) + (255,))
        stripe = [(cx - 9 * SS, 156 * SS), (cx + 9 * SS, 156 * SS),
                  (cx + 12 * SS, 232 * SS), (cx, 220 * SS), (cx - 12 * SS, 232 * SS)]
        d.polygon(stripe, fill=tuple(int(v) for v in hx(mid)) + (255,))
    cx = cy = 128 * SS
    cy = 112 * SS
    img.alpha_composite(disc_layer((S, S), cx, cy, 92 * SS, light, dark,
                                   scallop=24))
    img.alpha_composite(disc_layer((S, S), cx, cy, 74 * SS, mid, dark))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - 74 * SS, cy - 74 * SS, cx + 74 * SS, cy + 74 * SS],
              outline=tuple(int(v) for v in hx(deep)) + (255,), width=5 * SS)
    d.ellipse([cx - 62 * SS, cy - 62 * SS, cx + 62 * SS, cy + 62 * SS],
              outline=(255, 255, 255, 130), width=3 * SS)
    deep_t = tuple(int(v) for v in hx(deep)) + (255,)
    if symbol == "star":
        d.polygon(star_points(cx, cy + 2 * SS, 46 * SS, 19 * SS),
                  fill=deep_t)
        d.polygon(star_points(cx, cy - 2 * SS, 42 * SS, 17 * SS),
                  fill=(255, 255, 255, 235))
    elif symbol == "shield":
        pts = [(cx, cy - 44 * SS), (cx + 38 * SS, cy - 30 * SS),
               (cx + 38 * SS, cy + 8 * SS), (cx, cy + 48 * SS),
               (cx - 38 * SS, cy + 8 * SS), (cx - 38 * SS, cy - 30 * SS)]
        d.polygon(pts, fill=deep_t)
        inner = [(cx, cy - 34 * SS), (cx + 29 * SS, cy - 23 * SS),
                 (cx + 29 * SS, cy + 6 * SS), (cx, cy + 37 * SS),
                 (cx - 29 * SS, cy + 6 * SS), (cx - 29 * SS, cy - 23 * SS)]
        d.polygon(inner, fill=(255, 255, 255, 235))
        # check de conquista
        d.line([(cx - 17 * SS, cy + 1 * SS), (cx - 5 * SS, cy + 14 * SS),
                (cx + 19 * SS, cy - 16 * SS)], fill=deep_t, width=11 * SS,
               joint="curve")
    return gloss(img, cx - 40 * SS, cy - 52 * SS, 62 * SS, 30 * SS, alpha=70)


def trophy(pal):
    S = 256 * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    light, mid, dark, deep = pal
    deep_t = tuple(int(v) for v in hx(deep)) + (255,)
    d = ImageDraw.Draw(img)
    # alças
    for side in (-1, 1):
        box = [128 * SS + side * 70 * SS - 42 * SS, 52 * SS,
               128 * SS + side * 70 * SS + 42 * SS, 138 * SS]
        d.arc(box, start=270 if side > 0 else 90, end=90 if side > 0 else 270,
              fill=tuple(int(v) for v in hx(dark)) + (255,), width=17 * SS)
    # taça
    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.polygon([(58 * SS, 34 * SS), (198 * SS, 34 * SS), (188 * SS, 108 * SS),
                (68 * SS, 108 * SS)], fill=255)
    md.pieslice([58 * SS, 30 * SS, 198 * SS, 178 * SS], start=0, end=180,
                fill=255)
    img.alpha_composite(masked_gradient((S, S), mask, light, dark))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([50 * SS, 24 * SS, 206 * SS, 46 * SS],
                        radius=11 * SS, fill=tuple(int(v) for v in hx(mid)) + (255,),
                        outline=deep_t, width=4 * SS)
    d.polygon(star_points(128 * SS, 92 * SS, 34 * SS, 14 * SS), fill=deep_t)
    d.polygon(star_points(128 * SS, 89 * SS, 31 * SS, 13 * SS),
              fill=(255, 255, 255, 240))
    # haste e base
    d.polygon([(112 * SS, 150 * SS), (144 * SS, 150 * SS), (152 * SS, 196 * SS),
               (104 * SS, 196 * SS)],
              fill=tuple(int(v) for v in hx(dark)) + (255,))
    d.rounded_rectangle([76 * SS, 196 * SS, 180 * SS, 220 * SS],
                        radius=9 * SS, fill=tuple(int(v) for v in hx(mid)) + (255,),
                        outline=deep_t, width=4 * SS)
    d.rounded_rectangle([64 * SS, 220 * SS, 192 * SS, 242 * SS],
                        radius=9 * SS, fill=deep_t)
    return gloss(img, 96 * SS, 70 * SS, 44 * SS, 52 * SS, alpha=66)


def crown():
    S = 256 * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.polygon([(34 * SS, 196 * SS), (26 * SS, 76 * SS), (82 * SS, 138 * SS),
                (128 * SS, 52 * SS), (174 * SS, 138 * SS), (230 * SS, 76 * SS),
                (222 * SS, 196 * SS)], fill=255)
    img.alpha_composite(masked_gradient((S, S), mask, "#b388ff", "#5e35b1"))
    d = ImageDraw.Draw(img)
    deep = (49, 27, 105, 255)
    d.line([(34 * SS, 196 * SS), (26 * SS, 76 * SS), (82 * SS, 138 * SS),
            (128 * SS, 52 * SS), (174 * SS, 138 * SS), (230 * SS, 76 * SS),
            (222 * SS, 196 * SS)], fill=deep, width=6 * SS, joint="curve")
    for (x, y) in [(26, 66), (128, 42), (230, 66)]:
        d.ellipse([(x - 17) * SS, (y - 17) * SS, (x + 17) * SS, (y + 17) * SS],
                  fill=(255, 213, 79, 255), outline=(138, 97, 8, 255),
                  width=4 * SS)
        d.ellipse([(x - 7) * SS, (y - 9) * SS, (x + 1) * SS, (y - 1) * SS],
                  fill=(255, 255, 255, 200))
    # faixa dourada da base + gemas
    d.rounded_rectangle([30 * SS, 188 * SS, 226 * SS, 228 * SS],
                        radius=14 * SS, fill=(245, 197, 66, 255),
                        outline=(138, 97, 8, 255), width=5 * SS)
    for x, col in [(72, "#29b6f6"), (128, "#ef5350"), (184, "#66bb6a")]:
        d.polygon([(x * SS, 196 * SS), ((x + 13) * SS, 208 * SS),
                   (x * SS, 220 * SS), ((x - 13) * SS, 208 * SS)],
                  fill=tuple(int(v) for v in hx(col)) + (255,),
                  outline=(255, 255, 255, 200), width=2 * SS)
    for x, col in [(82, "#4dd0e1"), (128, "#ff8a80"), (174, "#aed581")]:
        d.ellipse([(x - 11) * SS, 148 * SS, (x + 11) * SS, 170 * SS],
                  fill=tuple(int(v) for v in hx(col)) + (255,),
                  outline=deep, width=3 * SS)
    return gloss(img, 84 * SS, 96 * SS, 52 * SS, 60 * SS, alpha=54)


def badge_controller():
    S = 256 * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cx = cy = 128 * SS
    img.alpha_composite(disc_layer((S, S), cx, cy, 116 * SS, "#2e7d1e",
                                   "#0d3312", scallop=0))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - 116 * SS, cy - 116 * SS, cx + 116 * SS, cy + 116 * SS],
              outline=(122, 193, 66, 255), width=7 * SS)
    d.ellipse([cx - 102 * SS, cy - 102 * SS, cx + 102 * SS, cy + 102 * SS],
              outline=(255, 255, 255, 90), width=3 * SS)
    ctrl = controller(196 * SS, "#ffffff", "#cfd8dc", "#263238")
    img.alpha_composite(ctrl, (cx - ctrl.width // 2, cy - ctrl.height // 2 + 4 * SS))
    return gloss(img, cx - 48 * SS, cy - 74 * SS, 66 * SS, 34 * SS, alpha=58)


def badge_360():
    S = 256 * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cx = cy = 128 * SS
    img.alpha_composite(disc_layer((S, S), cx, cy, 116 * SS, "#e3f2fd",
                                   "#90caf9"))
    d = ImageDraw.Draw(img)
    # anel orbital azul com esfera
    d.arc([cx - 100 * SS, cy - 100 * SS, cx + 100 * SS, cy + 100 * SS],
          start=38, end=352, fill=(21, 101, 192, 255), width=20 * SS)
    d.arc([cx - 100 * SS, cy - 100 * SS, cx + 100 * SS, cy + 100 * SS],
          start=190, end=320, fill=(100, 181, 246, 255), width=20 * SS)
    a = math.radians(24)
    ox, oy = cx + 100 * SS * math.cos(a), cy + 100 * SS * math.sin(a)
    d.ellipse([ox - 19 * SS, oy - 19 * SS, ox + 19 * SS, oy + 19 * SS],
              fill=(66, 165, 245, 255), outline=(13, 71, 161, 255), width=4 * SS)
    d.ellipse([ox - 8 * SS, oy - 11 * SS, ox + 1 * SS, oy - 2 * SS],
              fill=(255, 255, 255, 210))
    f = font(FONT_BLACK, 88 * SS)
    d.text((cx, cy + 2 * SS), "360", font=f, anchor="mm",
           fill=(13, 71, 161, 255))
    d.polygon(star_points(cx - 58 * SS, cy - 56 * SS, 13 * SS, 5.5 * SS),
              fill=(21, 101, 192, 255))
    d.polygon(star_points(cx + 62 * SS, cy + 58 * SS, 11 * SS, 4.5 * SS),
              fill=(21, 101, 192, 255))
    return gloss(img, cx - 46 * SS, cy - 72 * SS, 64 * SS, 32 * SS, alpha=66)


SEALS = {
    "selo-ouro": lambda: medal(("#ffe9a3", "#f5c542", "#c9930a", "#8a6108"),
                               "star"),
    "selo-prata": lambda: trophy(("#ffffff", "#d7dde3", "#9aa7b1", "#5f6d78")),
    "selo-bronze": lambda: medal(("#ffd9b0", "#d08a4e", "#a35d2c", "#6e3c1a"),
                                 "shield"),
    "selo-verde": badge_controller,
    "selo-roxo": crown,
    "selo-azul": badge_360,
}


def build_seals():
    for name, fn in SEALS.items():
        img = fn().resize((256, 256), Image.LANCZOS)
        out = path("assets", "art", name + ".png")
        img.save(out, optimize=True)
        print("selo", name, os.path.getsize(out))


# ---------------------------------------------------------------- molduras
def ring_gradient(size, colors, r_out, r_in):
    """Anel com gradiente angular cíclico; centro transparente."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    c = size / 2
    dist = np.sqrt((xx - c) ** 2 + (yy - c) ** 2)
    t = (np.arctan2(yy - c, xx - c) + math.pi) / (2 * math.pi)  # 0..1
    cols = [hx(col) for col in colors]
    n = len(cols)
    pos = t * n
    idx = np.floor(pos).astype(np.int32) % n
    frac = (pos - np.floor(pos))[..., None]
    col_arr = np.stack(cols)
    rgb = lerp(col_arr[idx], col_arr[(idx + 1) % n], frac)
    edge = 3.0
    alpha = (np.clip((dist - (r_in - edge)) / (2 * edge), 0, 1) *
             np.clip(((r_out + edge) - dist) / (2 * edge), 0, 1))
    # sombreamento radial: borda externa mais escura, miolo brilhante
    rel = np.clip((dist - r_in) / max(r_out - r_in, 1), 0, 1)
    shade_f = 0.78 + 0.38 * np.sin(rel * math.pi)
    rgb *= shade_f[..., None]
    out = np.dstack([rgb, alpha * 255]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def frame(kind):
    S = 512 * SS
    c = S // 2
    r_out, r_in = 246 * SS, 202 * SS
    if kind == "verde":
        img = ring_gradient(S, ["#a5d66d", "#57a639", "#1e6b12", "#57a639"],
                            r_out, r_in)
        d = ImageDraw.Draw(img)
        d.arc([c - 224 * SS, c - 224 * SS, c + 224 * SS, c + 224 * SS],
              start=195, end=315, fill=(255, 255, 255, 170), width=13 * SS)
        for dx in (-46, 0, 46):
            d.ellipse([c + dx * SS - 11 * SS, c + 213 * SS,
                       c + dx * SS + 11 * SS, c + 235 * SS],
                      fill=(220, 245, 190, 255), outline=(20, 80, 14, 255),
                      width=3 * SS)
    elif kind == "ouro":
        img = ring_gradient(S, ["#ffe9a3", "#f5c542", "#b57f06", "#f5c542"],
                            r_out, r_in)
        d = ImageDraw.Draw(img)
        d.ellipse([c - 210 * SS, c - 210 * SS, c + 210 * SS, c + 210 * SS],
                  outline=(122, 84, 4, 255), width=5 * SS)
        d.ellipse([c - 238 * SS, c - 238 * SS, c + 238 * SS, c + 238 * SS],
                  outline=(122, 84, 4, 200), width=4 * SS)
        for ang in (45, 135, 225, 315):
            a = math.radians(ang)
            x, y = c + 224 * SS * math.cos(a), c + 224 * SS * math.sin(a)
            d.polygon([(x, y - 17 * SS), (x + 12 * SS, y), (x, y + 17 * SS),
                       (x - 12 * SS, y)], fill=(239, 83, 80, 255),
                      outline=(255, 255, 255, 230), width=3 * SS)
        d.polygon(star_points(c, c - 224 * SS, 20 * SS, 8.5 * SS),
                  fill=(255, 248, 220, 255), outline=(138, 97, 8, 255),
                  width=3 * SS)
    elif kind == "neon":
        ring = ring_gradient(S, ["#00e5ff", "#7b2ff7", "#ff2fb3", "#7b2ff7"],
                             r_out, r_in)
        glow_img = ring.filter(ImageFilter.GaussianBlur(16 * SS // 2))
        img = Image.alpha_composite(glow_img, ring)
        d = ImageDraw.Draw(img)
        d.arc([c - 224 * SS, c - 224 * SS, c + 224 * SS, c + 224 * SS],
              start=200, end=300, fill=(255, 255, 255, 190), width=9 * SS)
        for ang, r in [(18, 15), (160, 11), (262, 13)]:
            a = math.radians(ang)
            x, y = c + 224 * SS * math.cos(a), c + 224 * SS * math.sin(a)
            d.polygon(star_points(x, y, r * SS, r * 0.38 * SS, n=4),
                      fill=(255, 255, 255, 235))
    else:  # carbono
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # PIL desenha o arco pra dentro da caixa: raio 246 - largura 44
        # = anel entre 202 e 246, igual às outras molduras
        box = [c - 246 * SS, c - 246 * SS, c + 246 * SS, c + 246 * SS]
        for i in range(36):
            col = (58, 63, 68, 255) if i % 2 else (32, 35, 38, 255)
            d.arc(box, start=i * 10, end=i * 10 + 10.6, fill=col,
                  width=44 * SS)
        d.ellipse([c - 204 * SS, c - 204 * SS, c + 204 * SS, c + 204 * SS],
                  outline=(140, 150, 158, 255), width=4 * SS)
        d.ellipse([c - 244 * SS, c - 244 * SS, c + 244 * SS, c + 244 * SS],
                  outline=(90, 98, 105, 255), width=4 * SS)
        inner = [c - 238 * SS, c - 238 * SS, c + 238 * SS, c + 238 * SS]
        d.arc(inner, start=38, end=142, fill=(122, 193, 66, 255), width=15 * SS)
        d.arc(inner, start=205, end=300, fill=(255, 255, 255, 90), width=10 * SS)
    return img.resize((512, 512), Image.LANCZOS)


def build_frames():
    for kind in ["verde", "ouro", "neon", "carbono"]:
        img = frame(kind)
        out = path("assets", "art", "moldura-%s.png" % kind)
        img.save(out, optimize=True)
        print("moldura", kind, os.path.getsize(out))


# ---------------------------------------------------------------- ícone/splash
def app_icon_master():
    S = 1024
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([8, 8, S - 8, S - 8],
                                           radius=228, fill=255)
    img = masked_gradient((S, S), mask, "#8fd14f", "#1c6410")
    deco = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    rings(d, 900, 110, [150, 250, 360], (255, 255, 255), 46, 14)
    band(d, 512, 210, 1500, 190, -22, (255, 255, 255), 42)
    tiles(d, 3, 1, 96, 806, 250, 150, 30, (255, 255, 255),
          lambda i, j: 26, radius=34, outline_alpha=40)
    deco.putalpha(Image.fromarray(
        np.minimum(np.asarray(deco)[:, :, 3], np.asarray(mask)).astype(np.uint8),
        "L"))
    img.alpha_composite(deco)
    ctrl = controller(640, "#ffffff", "#d7e3d0", "#22301f")
    img.alpha_composite(ctrl, ((S - ctrl.width) // 2, 118))
    d = ImageDraw.Draw(img)
    f = font(FONT_BLACK, 308)
    d.text((S // 2, 778), "360", font=f, anchor="mm", fill=(13, 51, 10, 160))
    d.text((S // 2, 764), "360", font=f, anchor="mm", fill=(255, 255, 255, 255))
    return gloss(img, 360, 150, 380, 130, alpha=44)


def build_icon():
    master = app_icon_master()
    for folder, size in [("mipmap-mdpi", 48), ("mipmap-hdpi", 72),
                         ("mipmap-xhdpi", 96), ("mipmap-xxhdpi", 144),
                         ("mipmap-xxxhdpi", 192)]:
        out = path("res", folder, "ic_launcher.png")
        master.resize((size, size), Image.LANCZOS).save(out, optimize=True)
        print("icone", folder, size, os.path.getsize(out))
    return master


def build_splash(icon):
    w, h = 1080, 1920
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.clip(yy / h + 0.12 * (xx / w - 0.5), 0, 1)[..., None]
    arr = lerp(hx("#173d12"), hx("#07160a"), t)
    d2 = ((xx - w / 2) ** 2 + (yy - h * 0.44) ** 2) / (620.0 ** 2)
    arr += (hx("#3f7d27") - arr) * np.exp(-d2 * 2.0)[..., None] * 0.55
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    img = img.convert("RGBA")
    deco = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    rings(d, 980, 180, [170, 290, 430], (190, 240, 150), 40, 9)
    rings(d, 60, 1820, [160, 280], (150, 220, 120), 30, 8)
    tiles(d, 3, 2, -60, 1560, 360, 240, 26, (210, 255, 190),
          lambda i, j: 14 + 16 * j, outline_alpha=22,
          highlight={(2, 1): (122, 193, 66, 70)})
    band(d, 540, 430, 1700, 110, -22, (200, 255, 170), 18)
    img.alpha_composite(deco.filter(ImageFilter.GaussianBlur(2)))
    icon_small = icon.resize((420, 420), Image.LANCZOS)
    img.alpha_composite(icon_small, ((w - 420) // 2, 520))
    d = ImageDraw.Draw(img)
    d.text((w // 2, 1064), "Coleção 360", font=font(FONT_BLACK, 104),
           anchor="mm", fill=(255, 255, 255, 255))
    d.rounded_rectangle([w // 2 - 90, 1148, w // 2 + 90, 1162], radius=7,
                        fill=(122, 193, 66, 255))
    tag = "S U A   C O L E Ç Ã O  •  S E U   D A S H B O A R D"
    d.text((w // 2, 1232), tag, font=font(FONT_SEMI, 33), anchor="mm",
           fill=(169, 199, 155, 255))
    out = path("res", "drawable", "splash.png")
    img.convert("RGB").save(out, optimize=True)
    print("splash", os.path.getsize(out))


# ---------------------------------------------------------------- sons
SR = 44100


def tone(freq, dur, harmonics=((1, 1.0), (2, 0.28), (3, 0.10)),
         glide_to=None, decay=4.5, attack=0.005):
    n = int(SR * dur)
    t = np.arange(n) / SR
    if glide_to:
        f = freq * (glide_to / freq) ** (t / dur)
        phase = 2 * math.pi * np.cumsum(f) / SR
    else:
        phase = 2 * math.pi * freq * t
    sig = sum(a * np.sin(phase * k) for k, a in harmonics)
    env = np.exp(-decay * t / dur)
    env[:int(SR * attack)] *= np.linspace(0, 1, int(SR * attack))
    return (sig * env).astype(np.float64)


def sequence(notes, total, echo=0.0):
    """notes: [(inicio_s, sinal)] mistura, normaliza e aplica eco leve."""
    out = np.zeros(int(SR * total))
    for start, sig in notes:
        i = int(SR * start)
        end = min(len(out), i + len(sig))
        out[i:end] += sig[:end - i]
    if echo:
        d = int(SR * 0.13)
        out[d:] += echo * out[:-d].copy()
    peak = np.max(np.abs(out)) or 1.0
    out = out / peak * 0.45  # volume discreto, sem clipping (~-7 dBFS)
    fade = int(SR * 0.012)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out


def build_sfx():
    soft = ((1, 1.0), (2, 0.22), (3, 0.06))
    bright = ((1, 1.0), (2, 0.38), (3, 0.16), (4, 0.06))
    sounds = {
        # blip curto de navegação
        "nav": sequence([(0, tone(740, 0.08, soft, glide_to=990, decay=5))],
                        0.09),
        # dois tons subindo
        "confirm": sequence([(0, tone(659.25, 0.14, soft)),
                             (0.09, tone(880.0, 0.17, soft))], 0.27),
        # tom descendo
        "back": sequence([(0, tone(540, 0.16, soft, glide_to=330, decay=3.5))],
                         0.17),
        # fanfarra curta de conquista: C5 E5 G5 C6
        "achievement": sequence(
            [(0.00, tone(523.25, 0.20, bright)),
             (0.11, tone(659.25, 0.20, bright)),
             (0.22, tone(783.99, 0.22, bright)),
             (0.34, tone(1046.5, 0.38, bright, decay=3.0))],
            0.74, echo=0.16),
        # clique de roleta
        "tick": sequence([(0, tone(1650, 0.04, ((1, 1.0), (2, 0.3)),
                                   decay=9))], 0.045),
        # arpejo de vitória: C5 E5 G5 C6 E6
        "win": sequence(
            [(i * 0.09, tone(f, 0.26, bright, decay=3.6))
             for i, f in enumerate([523.25, 659.25, 783.99, 1046.5, 1318.5])],
            0.64, echo=0.14),
    }
    for name, sig in sounds.items():
        wav_path = "/tmp/colecao360_%s.wav" % name
        with wave.open(wav_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SR)
            wf.writeframes((sig * 32767).astype(np.int16).tobytes())
        out = path("assets", "sfx", name + ".ogg")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", wav_path,
             "-c:a", "libvorbis", "-q:a", "4", out], check=True)
        os.remove(wav_path)
        print("sfx", name, os.path.getsize(out))


def main():
    import sys
    only = sys.argv[1:]  # ex.: python3 tools/build_v14_art.py icon splash sfx
    if not only or "bg" in only:
        build_backgrounds()
    if not only or "selos" in only:
        build_seals()
    if not only or "molduras" in only:
        build_frames()
    if not only or "icon" in only or "splash" in only:
        icon = build_icon()
        build_splash(icon)
    if not only or "sfx" in only:
        build_sfx()


if __name__ == "__main__":
    main()
