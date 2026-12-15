"""Before/after preview images for the README (docs/preview_*.png).

Usage: python scripts/make_preview.py [restyled_dir]   (default work/out_full4)
Original sprites come from work/extracted (see extract.py).
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OLD = Path("work/extracted")
NEW = Path(sys.argv[1] if len(sys.argv) > 1 else "work/out_full4")
OUT = Path("docs")
T, U = "TileSets/HexaRealm/Tiles/", "TileSets/AbsoluteUnits/Units/"
S = 3  # preview scale: one hex = 192x168 px
W, H, DX, DY = 64 * S, 56 * S, 48 * S, 56 * S
BG = (18, 20, 24, 255)

# (col, row): (terrain layers bottom-up, unit or None)
MAP = {
    (0, 0): (["Ocean"], None), (1, 0): (["Coast", "Fish"], None), (2, 0): (["Grassland", "ForestG"], None),
    (3, 0): (["Grassland+Hill", "Mine"], None), (4, 0): (["Mountain"], None), (5, 0): (["Snow"], None),
    (0, 1): (["Coast", "Whales"], None), (1, 1): (["Grassland", "Cattle+Pasture"], "Settler"),
    (2, 1): (["Grassland", "City center"], None), (3, 1): (["Plains", "Farm+Wheat"], "Warrior"),
    (4, 1): (["Tundra", "ForestT"], None), (5, 1): (["Snow+Hill"], None),
    (0, 2): (["Lakes"], None), (1, 2): (["Plains", "JungleP"], "Archer"),
    (2, 2): (["Desert", "Oasis"], None), (3, 2): (["Plains+Hill", "Citadel"], "Knight"),
    (4, 2): (["Desert+Hill"], None), (5, 2): (["Tundra", "Deer"], None),
    (0, 3): (["Coast", "Atoll"], "Trireme"), (1, 3): (["Desert", "Flood plains"], None),
    (2, 3): (["Plains", "ForestP"], "Horseman"), (3, 3): (["Grassland", "Holy site"], None),
    (4, 3): (["Marsh"], None), (5, 3): (["Tundra+Hill"], "Catapult"),
}


def load(root, region):
    """Sprite scaled like Unciv draws it: width normalised to the hex width, aspect kept."""
    p = root / f"{region}.png"
    if not p.exists():
        return None
    im = Image.open(p).convert("RGBA")
    return im.resize((W, round(im.height * W / im.width)), Image.LANCZOS)


def put_centered(img, sp, x, y):
    img.alpha_composite(sp, (x + (W - sp.width) // 2, y + (H - sp.height) // 2))


def render_map(root):
    cols = max(c for c, _ in MAP) + 1
    rows = max(r for _, r in MAP) + 1
    img = Image.new("RGBA", (DX * (cols - 1) + W, DY * rows + DY // 2), BG)
    pos = {k: (k[0] * DX, k[1] * DY + (DY // 2 if k[0] % 2 else 0)) for k in MAP}
    order = sorted(MAP, key=lambda k: (pos[k][1], pos[k][0]))  # top to bottom, like the game
    for k in order:  # terrain, features, improvements
        for name in MAP[k][0]:
            sp = load(root, T + name)
            if sp:
                put_centered(img, sp, *pos[k])
    for k in order:  # units on top
        if MAP[k][1]:
            sp = load(root, U + MAP[k][1])
            if sp:
                put_centered(img, sp, *pos[k])
    return img


def render_grid(root, regions, base, cols=6):
    rows = (len(regions) + cols - 1) // cols
    img = Image.new("RGBA", (cols * (W + 8), rows * (H + 8)), BG)
    for i, reg in enumerate(regions):
        x, y = (i % cols) * (W + 8), (i // cols) * (H + 8)
        b = load(root, T + (base(reg) if callable(base) else base))
        if b:
            put_centered(img, b, x, y)
        sp = load(root, reg)
        if sp and sp.getbbox():
            sp = sp.crop(sp.getbbox())  # grid view: centre the visible sprite, not its canvas
            put_centered(img, sp, x, y)
    return img


def side_by_side(a, b, title):
    pad, head = 24, 56
    out = Image.new("RGBA", (a.width + b.width + pad * 3, max(a.height, b.height) + head + pad), BG)
    out.paste(a, (pad, head))
    out.paste(b, (a.width + pad * 2, head))
    d = ImageDraw.Draw(out)
    try:
        f = ImageFont.truetype("arial.ttf", 26)
    except OSError:
        f = ImageFont.load_default()
    d.text((pad, 14), f"{title}: original", fill=(220, 220, 220), font=f)
    d.text((a.width + pad * 2, 14), "PaintedHex", fill=(220, 220, 220), font=f)
    return out


def main():
    OUT.mkdir(exist_ok=True)
    side_by_side(render_map(OLD), render_map(NEW), "Map").convert("RGB").save(OUT / "preview_map.jpg", quality=90)

    units = ["Warrior", "Archer", "Spearman", "Swordsman", "Horseman", "Knight", "Settler", "Worker",
             "Catapult", "Trebuchet", "Musketman", "Cannon", "Rifleman", "Cavalry", "Artillery",
             "Infantry", "Tank", "Great General"]
    units = [U + u for u in units if (OLD / f"{U}{u}.png").exists()]
    side_by_side(render_grid(OLD, units, "Grassland"), render_grid(NEW, units, "Grassland"),
                 "Units").convert("RGB").save(OUT / "preview_units.jpg", quality=90)

    res = ["Fish", "Whales", "Pearls", "Crab", "Atoll", "OilS", "Cattle", "Sheep", "Horses",
           "Iron", "Gold Ore", "Gems", "Wine", "Spices", "Silk", "Marble", "Stone", "Ivory"]
    res = [T + r for r in res if (OLD / f"{T}{r}.png").exists()]
    sea = ("Fish", "Whales", "Pearls", "Crab", "Atoll", "OilS")
    ground = lambda reg: "Coast" if reg.endswith(sea) else "Plains"
    side_by_side(render_grid(OLD, res, ground), render_grid(NEW, res, ground),
                 "Resources").convert("RGB").save(OUT / "preview_resources.jpg", quality=90)
    print("written:", sorted(p.name for p in OUT.glob("preview_*")))


if __name__ == "__main__":
    main()
