"""Render the generated page layouts to PNG so the design can be reviewed
without opening Power BI Desktop.

    python3 tools/preview.py            # docs/preview-<page>.png + docs/preview.png

This is a schematic, not a pixel-exact render: it draws each visual's frame,
its title and a simple glyph for the visual type, using the same theme tokens
as the report.
"""

import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import theme

T = theme.TOKENS
REPORT = os.path.join(ROOT, "G3 Dashboard.Report", "definition", "pages")

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
REGULAR = FONT_CANDIDATES[0]
BOLD = FONT_CANDIDATES[1] if os.path.exists(FONT_CANDIDATES[1]) else REGULAR


def font(size, bold=False):
    path = BOLD if bold else REGULAR
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def title_of(visual):
    co = visual.get("visual", {}).get("visualContainerObjects", {})
    try:
        raw = co["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"]
        return raw.strip("'")
    except Exception:
        return None


def paragraphs_of(visual):
    try:
        paras = visual["visual"]["objects"]["general"][0]["properties"]["paragraphs"]
    except Exception:
        return []
    out = []
    for p in paras:
        for run in p.get("textRuns", []):
            style = run.get("textStyle", {})
            size = style.get("fontSize", "10pt").replace("pt", "")
            out.append((run.get("value", ""), int(float(size)), style.get("color", T["text"])))
    return out


def draw_visual(d, visual, scale=1.0):
    pos = visual["position"]
    x, y, w, h = (pos["x"] * scale, pos["y"] * scale, pos["width"] * scale, pos["height"] * scale)
    kind = visual["visual"]["visualType"]
    co = visual.get("visual", {}).get("visualContainerObjects", {})
    bg = T["panel"]
    if kind == "textbox":
        bg = T["bg"]
    if "background" in co:
        try:
            bg = co["background"][0]["properties"]["color"]["solid"]["color"]["expr"]["Literal"]["Value"].strip("'")
        except Exception:
            pass

    border = T["line"]
    if "border" in co:
        try:
            border = co["border"][0]["properties"]["color"]["solid"]["color"]["expr"]["Literal"]["Value"].strip("'")
        except Exception:
            pass

    d.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=hex_to_rgb(bg), outline=hex_to_rgb(border))

    if kind == "textbox":
        cy = y + 6
        for text, size, color in paragraphs_of(visual):
            f = font(max(9, int(size * 1.33 * scale)), bold=size >= 16)
            d.text((x + 4, cy), text, font=f, fill=hex_to_rgb(color))
            cy += int(size * 1.9 * scale)
        return

    label = title_of(visual)
    pad = 10 * scale
    ty = y + pad
    if label:
        d.text((x + pad, ty), label, font=font(max(8, int(11 * scale)), bold=True), fill=hex_to_rgb(T["text"]))
        ty += 18 * scale

    inner = [x + pad, ty + 4 * scale, x + w - pad, y + h - pad]
    iw = inner[2] - inner[0]
    ih = inner[3] - inner[1]
    if iw <= 4 or ih <= 4:
        return

    if kind == "pageNavigator":
        names = ["Home", "Status of Funds", "Spend Plans", "Unliquidated", "IDT", "AT", "Schools", "Mob"]
        cy = y + 70 * scale
        for n in names:
            d.rounded_rectangle(
                [x + 12 * scale, cy, x + w - 12 * scale, cy + 26 * scale],
                radius=7,
                fill=hex_to_rgb(T["panel2"]),
            )
            d.text((x + 20 * scale, cy + 6 * scale), n, font=font(max(8, int(10 * scale))), fill=hex_to_rgb(T["muted"]))
            cy += 32 * scale
        return

    if kind == "card":
        d.rounded_rectangle(inner, radius=6, fill=hex_to_rgb(T["panel2"]))
        d.text((inner[0] + 10 * scale, inner[1] + ih * 0.28), "00,000,000",
               font=font(max(9, int(22 * scale)), bold=True), fill=hex_to_rgb(T["navy"]))
        return

    if kind == "slicer":
        d.rounded_rectangle(inner, radius=6, fill=hex_to_rgb(T["panel2"]))
        d.rounded_rectangle(
            [inner[0] + 8 * scale, inner[1] + ih / 2 - 10 * scale, inner[2] - 8 * scale, inner[1] + ih / 2 + 10 * scale],
            radius=6,
            fill=hex_to_rgb(T["panel"]),
            outline=hex_to_rgb(T["line"]),
        )
        d.text((inner[0] + 16 * scale, inner[1] + ih / 2 - 7 * scale), "All",
               font=font(max(7, int(9 * scale))), fill=hex_to_rgb(T["muted"]))
        return

    if kind == "tableEx":
        cols = 4
        cw = iw / cols
        d.rectangle([inner[0], inner[1], inner[2], inner[1] + 16 * scale], fill=hex_to_rgb(T["panel2"]))
        rows = int((ih - 16 * scale) / (14 * scale))
        for r in range(min(rows, 9)):
            ry = inner[1] + 16 * scale + r * 14 * scale
            d.line([inner[0], ry, inner[2], ry], fill=hex_to_rgb(T["line2"]))
            for c in range(cols):
                d.rectangle(
                    [inner[0] + c * cw + 6 * scale, ry + 5 * scale,
                     inner[0] + c * cw + cw - 18 * scale, ry + 9 * scale],
                    fill=hex_to_rgb(T["soft"] if c == 0 else T["line"]),
                )
        return

    if kind in ("barChart", "columnChart", "lineChart", "donutChart"):
        # Simple axis + series glyph.
        d.line([inner[0], inner[3], inner[2], inner[3]], fill=hex_to_rgb(T["line"]))
        series = theme.SERIES[:3]
        if kind == "barChart":
            n = 6
            bh = (ih - 8 * scale) / n
            for i in range(n):
                by = inner[1] + i * bh
                bw = iw * (0.85 - 0.1 * i)
                d.rectangle([inner[0], by + bh * 0.2, inner[0] + bw, by + bh * 0.75],
                            fill=hex_to_rgb(series[i % 3]))
        elif kind == "columnChart":
            n = 8
            bw = iw / n
            for i in range(n):
                bx = inner[0] + i * bw
                bh2 = ih * (0.35 + 0.5 * abs((i * 37) % 11) / 11)
                d.rectangle([bx + bw * 0.15, inner[3] - bh2, bx + bw * 0.8, inner[3]],
                            fill=hex_to_rgb(series[i % 2]))
        else:
            pts = []
            for i in range(9):
                px = inner[0] + i * iw / 8
                py = inner[3] - ih * (0.2 + 0.65 * abs((i * 53) % 13) / 13)
                pts.append((px, py))
            d.line(pts, fill=hex_to_rgb(series[1]), width=max(2, int(2 * scale)), joint="curve")
            pts2 = [(px, py - ih * 0.12) for px, py in pts]
            d.line(pts2, fill=hex_to_rgb(series[0]), width=max(2, int(2 * scale)), joint="curve")
        return


def render_page(slug, out_path):
    page = json.load(open(os.path.join(REPORT, slug, "page.json"), encoding="utf-8"))
    W, H = page["width"], page["height"]
    img = Image.new("RGB", (W, H), hex_to_rgb(T["bg"]))
    d = ImageDraw.Draw(img)
    visuals = []
    vdir = os.path.join(REPORT, slug, "visuals")
    for name in os.listdir(vdir):
        visuals.append(json.load(open(os.path.join(vdir, name, "visual.json"), encoding="utf-8")))
    visuals.sort(key=lambda v: v["position"]["z"])
    for v in visuals:
        draw_visual(d, v, 1.0)
    img.save(out_path)
    return page["displayName"]


def montage(slugs, out_path, cols=2, scale=0.5):
    tiles = []
    for slug in slugs:
        page = json.load(open(os.path.join(REPORT, slug, "page.json"), encoding="utf-8"))
        W, H = int(page["width"] * scale), int(page["height"] * scale)
        img = Image.new("RGB", (W, H), hex_to_rgb(T["bg"]))
        d = ImageDraw.Draw(img)
        vdir = os.path.join(REPORT, slug, "visuals")
        visuals = [json.load(open(os.path.join(vdir, n, "visual.json"), encoding="utf-8")) for n in os.listdir(vdir)]
        visuals.sort(key=lambda v: v["position"]["z"])
        for v in visuals:
            draw_visual(d, v, scale)
        tiles.append((page["displayName"], img))

    rows = (len(tiles) + cols - 1) // cols
    tw, th = tiles[0][1].size
    gap = 18
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * gap, rows * (th + 26) + (rows + 1) * gap), (232, 236, 244))
    d = ImageDraw.Draw(sheet)
    for i, (name, img) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = gap + c * (tw + gap)
        y = gap + r * (th + 26 + gap)
        d.text((x + 2, y), name, font=font(14, bold=True), fill=hex_to_rgb(T["text"]))
        sheet.paste(img, (x, y + 22))
        d.rectangle([x, y + 22, x + tw, y + 22 + th], outline=hex_to_rgb(T["line"]))
    sheet.save(out_path)


def main():
    docs = os.path.join(ROOT, "docs")
    os.makedirs(docs, exist_ok=True)
    slugs = json.load(open(os.path.join(REPORT, "pages.json"), encoding="utf-8"))["pageOrder"]
    for slug in slugs:
        name = render_page(slug, os.path.join(docs, f"preview-{slug}.png"))
        print(f"  {slug}: {name}")
    montage(slugs, os.path.join(docs, "preview.png"))
    print("  montage: docs/preview.png")


if __name__ == "__main__":
    main()
