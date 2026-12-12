"""Before/after preview: lay sprites out like a small Unciv map (HexaRealm 64x56 hexes).

Usage: python scripts/preview.py <restyled_images_dir> <out.png>
"""
import sys
from pathlib import Path
from PIL import Image

T, U = "TileSets/HexaRealm/Tiles/", "TileSets/AbsoluteUnits/Units/"
# (col, row, [layers bottom-up])
MAP = [
    (0, 0, ["Coast"]), (1, 0, ["Grassland", "ForestG"]), (2, 0, ["Plains+Hill"]), (3, 0, ["Mountain"]),
    (0, 1, ["Grassland"]), (1, 1, ["Grassland", "City center"]), (2, 1, ["Grassland+Hill", "Mine"]), (3, 1, ["Snow"]),
    (0, 2, ["Desert"]), (1, 2, ["Plains"]), (2, 2, ["Grassland", "JungleG"]), (3, 2, ["Plains"]),
]
UNITS = {(1, 2): "Warrior", (0, 1): "Settler", (3, 2): "Knight", (2, 0): "Archer"}
W, H, DX, DY = 64, 56, 48, 56  # hex size and step (flat-top layout)


def render(root, units_root):
    img = Image.new("RGBA", (DX * 4 + 32, DY * 3 + 48), (24, 24, 28, 255))
    for c, r, layers in MAP:
        x, y = c * DX, r * DY + (DY // 2 if c % 2 else 0)
        for name in layers:
            p = Path(root) / f"{T}{name}.png"
            img.alpha_composite(Image.open(p).convert("RGBA"), (x, y))
        if (c, r) in UNITS:
            u = Image.open(Path(units_root) / f"{U}{UNITS[(c, r)]}.png").convert("RGBA")
            img.alpha_composite(u, (x + (W - u.width) // 2, y + (H - u.height) // 2 - 6))
    return img


if __name__ == "__main__":
    before = render("work/extracted", "work/extracted")
    after = render(sys.argv[1], sys.argv[1])
    out = Image.new("RGBA", (before.width * 2 + 16, before.height), (24, 24, 28, 255))
    out.paste(before, (0, 0))
    out.paste(after, (before.width + 16, 0))
    out.resize((out.width * 3, out.height * 3), Image.LANCZOS).save(sys.argv[2])
