"""Extract every region of the libGDX atlases inside Unciv.jar into individual PNGs.

Usage: python scripts/extract.py [jar] [out_dir]
Output: out_dir/<atlas region name>.png at original (untrimmed) size, plus out_dir/index.csv
"""
import csv, io, sys, zipfile
from pathlib import Path
from PIL import Image

JAR = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\GAMES\Unciv\Unciv.jar")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "work/extracted")
ATLASES = ["Tilesets", "AbsoluteUnits", "Icons", "ConstructionIcons", "Tech",
           "PolicyIcons", "UnitPromotionIcons", "ReligionIcons", "NationIcons", "Flags"]


def parse_atlas(text):
    """Yield (page_name, region_name, props) for each region."""
    page, region, props = None, None, {}
    for line in text.splitlines():
        if not line.strip():
            page = None
            continue
        if page is None:
            page = line.strip()
            continue
        if ":" in line and line[0] in " \t":
            k, v = line.strip().split(":", 1)
            if region:
                props[k] = [x.strip() for x in v.split(",")]
            continue
        if ":" in line and region is None:  # page header props (size, format...)
            continue
        if region:
            yield page, region, props
        region, props = line.strip(), {}
    if region:
        yield page, region, props


def main():
    rows = []
    with zipfile.ZipFile(JAR) as z:
        names = set(z.namelist())
        for atlas in ATLASES:
            text = z.read(f"{atlas}.atlas").decode("utf-8")
            pages = {}
            for page, region, p in parse_atlas(text):
                if page not in pages:
                    pages[page] = Image.open(io.BytesIO(z.read(page))).convert("RGBA")
                x, y = map(int, p["xy"])
                w, h = map(int, p["size"])
                rotated = p.get("rotate", ["false"])[0] == "true"
                cw, ch = (h, w) if rotated else (w, h)
                img = pages[page].crop((x, y, x + cw, y + ch))
                if rotated:
                    img = img.rotate(90, expand=True)
                ow, oh = map(int, p.get("orig", [w, h]))
                ox, oy = map(int, p.get("offset", [0, 0]))
                if (ow, oh) != (w, h):  # restore whitespace trimmed by the packer
                    full = Image.new("RGBA", (ow, oh))
                    full.paste(img, (ox, oh - oy - h))
                    img = full
                dst = OUT / f"{region}.png"
                dst.parent.mkdir(parents=True, exist_ok=True)
                img.save(dst)
                rows.append([atlas, region, ow, oh])
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "index.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["atlas", "region", "w", "h"]] + rows)
    print(f"{len(rows)} sprites -> {OUT}")


if __name__ == "__main__":
    main()
