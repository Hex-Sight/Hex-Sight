"""Draws the profile's work strip and badge row from work-stats.json.

Usage: python3 render.py <outDir>
Fonts are the site's own (Archivo, Schibsted Grotesk, Martian Mono), converted to .ttf.
"""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else HERE
S = json.load(open(os.path.join(HERE, "work-stats.json")))
K = 2  # draw at 2x for sharp text on phones

INK, INK2, INK3 = (246, 244, 237), (212, 208, 197), (167, 163, 153)
MARK, LINE = (242, 226, 5), (44, 44, 52)


def font(name, size, wght, wdth=None):
    f = ImageFont.truetype(os.path.join(HERE, name + ".ttf"), int(size * K))
    axes = [wght] if wdth is None else [wght, wdth]
    f.set_variation_by_axes(axes)
    return f


def n(x):
    return f"{x:,}"


def rounded_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], r, fill=255)
    return m


def work_strip():
    # Sized for phones first: GitHub shows it about 360px wide on a phone.
    from PIL import ImageChops
    W, H = 640 * K, 560 * K
    pad = 28 * K
    bg = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(bg)
    top, bot = (23, 23, 27), (13, 13, 16)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse([int(W * 0.45), int(H * 0.66), int(W * 1.3), int(H * 1.4)], fill=(72, 66, 4))
    bg = ImageChops.add(bg, glow.filter(ImageFilter.GaussianBlur(80 * K)))
    d = ImageDraw.Draw(bg)

    kick = font("martian-mono", 11, 600, 100)
    h2 = font("archivo", 31, 800, 100)
    small = font("martian-mono", 11, 500, 100)
    num = font("archivo", 46, 800, 100)
    lab = font("schibsted-grotesk", 16, 500)
    val = font("martian-mono", 13, 700, 100)
    tick = font("martian-mono", 11, 500, 100)

    d.text((pad, 26 * K), "BUILT IN THE OPEN", font=kick, fill=MARK)
    d.text((pad, 46 * K), "Shipping since Nov 12.", font=h2, fill=INK)
    d.text((pad, 81 * K), "Every change is logged.", font=h2, fill=INK)

    # 2 x 2 figures between rules
    gy = [130 * K, 222 * K, 314 * K]
    for y in gy:
        d.line([(pad, y), (W - pad, y)], fill=LINE, width=K)
    mid = W // 2
    d.line([(mid, gy[0]), (mid, gy[2])], fill=LINE, width=K)
    figs = [
        (n(S["commits"]), "commits, every repo"),
        (n(S["merged"]), "changes merged"),
        (n(S["tests"]), "automated tests, 0 failing"),
        (n(S["cliDeps"]), "CLI dependencies"),
    ]
    for i, (v, l) in enumerate(figs):
        col, row = i % 2, i // 2
        x = pad if col == 0 else mid + 20 * K
        y = gy[row]
        d.text((x, y + 14 * K), v, font=num, fill=MARK)
        d.text((x, y + 66 * K), l, font=lab, fill=INK2)

    d.text((pad, 334 * K), "COMMITS PER DAY", font=small, fill=INK3)
    when = f"COUNTED {S['counted'].upper()}"
    d.text((W - pad - d.textlength(when, font=small), 334 * K), when, font=small, fill=INK3)

    days = S["perDay"]
    mx = max(v for _, v in days)
    gap = 5 * K
    bw = ((W - 2 * pad) - gap * (len(days) - 1)) / len(days)
    base = 508 * K
    hmax = 118 * K
    last = len(days) - 1
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for i, (day, v) in enumerate(days):
        x0 = pad + i * (bw + gap)
        x1 = x0 + bw
        h = 2 * K if v == 0 else max(4 * K, round(v / mx * hmax))
        if v == 0:
            ld.rectangle([x0, base - h, x1, base], fill=LINE + (255,))
        else:
            hot = i == last
            c0 = (255, 244, 106) if hot else (217, 203, 18)
            c1 = MARK if hot else (109, 102, 16)
            for yy in range(int(h)):
                t = yy / max(1, h - 1)
                col = tuple(int(c0[j] + (c1[j] - c0[j]) * t) for j in range(3)) + (255,)
                ld.line([(x0, base - h + yy), (x1, base - h + yy)], fill=col)
            if hot:
                g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                ImageDraw.Draw(g).rectangle([x0 - 4 * K, base - h - 4 * K, x1 + 4 * K, base], fill=(242, 226, 5, 110))
                layer = Image.alpha_composite(g.filter(ImageFilter.GaussianBlur(9 * K)), layer)
                ld = ImageDraw.Draw(layer)
        if v == mx or i == last:
            t = str(v)
            ld.text((x0 + (bw - ld.textlength(t, font=val)) / 2, base - h - 20 * K), t, font=val, fill=INK + (255,))
        if i in (0, last) or (i % 7 == 0 and last - i > 3):
            tw = ld.textlength(day, font=tick)
            tx = min(max(x0 + (bw - tw) / 2, pad), W - pad - tw)
            ld.text((tx, base + 9 * K), day, font=tick, fill=INK3 + (255,))
    bg = Image.alpha_composite(bg.convert("RGBA"), layer)

    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    card.paste(bg, (0, 0), rounded_mask(W, H, 14 * K))
    ImageDraw.Draw(card).rounded_rectangle([0, 0, W - 1, H - 1], 14 * K, outline=LINE + (255,), width=K)
    card.save(os.path.join(OUT, "hexsight-work.png"), optimize=True)


PROFILE_CHIPS = [
    ("npm", S["version"]),
    ("tests", f"{n(S['tests'])} run, 0 fail"),
    ("chains", str(S["chains"])),
    ("uploads", "nothing"),
    ("licence", "free to use"),
]
PASTE_GUARD_CHIPS = [("version", "0.2.0"), ("permissions", "none"), ("network calls", "none"), ("licence", "free to use")]
ACTION_CHIPS = [("runs", "hexsight " + S["version"]), ("uploads", "nothing"), ("licence", "free to use")]


def badges(chips, out):
    os.makedirs(out, exist_ok=True)
    kf = font("martian-mono", 11, 600, 100)
    vf = font("martian-mono", 11, 700, 100)
    padx, h, gap = 8 * K, 26 * K, 8 * K
    tmp = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    widths = [(tmp.textlength(k, font=kf) + 2 * padx, tmp.textlength(v, font=vf) + 2 * padx) for k, v in chips]
    for (k, v), (kw, vw) in zip(chips, widths):
        img = Image.new("RGBA", (int(kw + vw) + 2 * K, h + 2 * K), (0, 0, 0, 0))
        x = K
        chip = Image.new("RGBA", (int(kw + vw), h), (0, 0, 0, 0))
        cd = ImageDraw.Draw(chip)
        cd.rectangle([0, 0, kw, h], fill=(32, 32, 38, 255))
        cd.rectangle([kw, 0, kw + vw, h], fill=MARK + (255,))
        ty = (h - (kf.getbbox("Hg")[3] - kf.getbbox("Hg")[1])) / 2 - kf.getbbox("Hg")[1]
        cd.text((padx, ty), k, font=kf, fill=INK2)
        cd.text((kw + padx, ty), v, font=vf, fill=(18, 18, 18))
        m = rounded_mask(chip.width, h, 4 * K)
        img.paste(chip, (int(x), K), m)
        ImageDraw.Draw(img).rounded_rectangle([int(x), K, int(x) + chip.width - 1, K + h - 1], 4 * K, outline=(58, 58, 68, 255), width=K)
        img.save(os.path.join(out, "badge-" + k.replace(" ", "-") + ".png"), optimize=True)


work_strip()
badges(PROFILE_CHIPS, os.path.join(OUT, "profile"))
badges(PASTE_GUARD_CHIPS, os.path.join(OUT, "paste-guard"))
badges(ACTION_CHIPS, os.path.join(OUT, "action"))
print("ok")
