"""Pack extracted sprites into 1024x1024 sheets for AI restyling, and unpack them back.

pack:   python scripts/sheets.py pack <prefix> <name> [cell] [bg]
        prefix = region prefix, e.g. TileSets/HexaRealm/Tiles
        -> work/sheets/<name>_NN.png + work/sheets/<name>.json (manifest)
unpack: python scripts/sheets.py unpack <name> <restyled_dir> <out_images_dir> [--keep-alpha] [--key] [--scale=N]
        --key: restyled_dir holds RAW sheets (magenta bg); alpha is recovered by colour unmixing
        restyled_dir holds <name>_NN.png (transparent, any size; rescaled to 1024)
        --keep-alpha: use the ORIGINAL sprite alpha as mask (exact silhouettes, e.g. hex tiles)
"""
import csv, json, re, sys
import numpy as np
from pathlib import Path
from PIL import Image

SHEET = 1024
EXTRACTED = Path("work/extracted")
SHEETS = Path("work/sheets")
MASKED = re.compile(r"/Edges/")
# water tiles and sea resources: no legit violet there, so any violet/lavender is magenta bleed
WATER = re.compile(r"[/ ](Coast|Ocean|Lakes|Atoll|Ice|Snow|Fish|Whales|Pearls|Crab|OilS|Oil\+Offshore|Offshore Platform|"
                   r"Great Barrier Reef|Fishing Boats|Work Boats|Trireme|Galley|Caravel|Frigate|Ship|Submarine|"
                   r"Battleship|Carrier|Cruiser|Destroyer|Ironclad|Privateer|Galleass|Turtle Ship|Longship)")


def pack(prefix, name, cell=128, bg="#FF00FF"):
    # "a|b|c" mixes several prefixes in one sheet; a trailing "$" means exact region name
    items = prefix.split("|")
    match = lambda reg: any(reg == i[:-1] if i.endswith("$") else reg.startswith(i) for i in items)
    rows = sorted((r for r in csv.DictReader(open(EXTRACTED / "index.csv", encoding="utf-8"))
                   if match(r["region"])), key=lambda r: r["region"])
    # Identical images are restyled once; translucent overlays (fog, pillage, farmland stripes)
    # would get tinted by the sheet background, so they are listed but left out of the sheets.
    uniq, dupes, translucent = {}, {}, []
    for r in rows:
        img = Image.open(EXTRACTED / f"{r['region']}.png").convert("RGBA")
        a = img.getchannel("A").histogram()
        if sum(a[1:250]) > 0.5 * sum(a[1:]):
            translucent.append(r["region"])
            continue
        key = img.tobytes()
        if key in uniq:
            dupes.setdefault(uniq[key]["region"], []).append(r["region"])
        else:
            uniq[key] = r
    rows = list(uniq.values())
    per_row = SHEET // cell
    per_sheet = per_row * per_row
    pad = cell // 16  # margin inside each cell so sprites never touch
    SHEETS.mkdir(parents=True, exist_ok=True)
    manifest = {"cell": cell, "bg": bg, "sheets": [], "dupes": dupes, "translucent": translucent}
    for s in range(0, len(rows), per_sheet):
        sheet = Image.new("RGBA", (SHEET, SHEET), bg)
        entries = []
        for i, r in enumerate(rows[s:s + per_sheet]):
            img = Image.open(EXTRACTED / f"{r['region']}.png").convert("RGBA")
            orig = img.size
            crop = img.getbbox() or (0, 0, *orig)  # drop empty canvas so small units fill the cell
            img = img.crop(crop)
            w, h = img.size
            scale = min((cell - 2 * pad) / w, (cell - 2 * pad) / h)
            sw, sh = round(w * scale), round(h * scale)
            img = img.resize((sw, sh), Image.LANCZOS)
            cx, cy = (i % per_row) * cell, (i // per_row) * cell
            x, y = cx + (cell - sw) // 2, cy + (cell - sh) // 2
            sheet.alpha_composite(img, (x, y))
            entries.append({"region": r["region"], "box": [x, y, sw, sh],
                            "orig": list(orig), "crop": list(crop)})
        fn = f"{name}_{len(manifest['sheets']):02d}.png"
        sheet.convert("RGB").save(SHEETS / fn)
        manifest["sheets"].append({"file": fn, "sprites": entries})
    (SHEETS / f"{name}.json").write_text(json.dumps(manifest, indent=1))
    print(f"{len(rows)} unique sprites -> {len(manifest['sheets'])} sheets ({name}_NN.png); "
          f"{sum(map(len, dupes.values()))} duplicates, {len(translucent)} translucent skipped")


def despill(img):
    """Remove magenta bleed from the #FF00FF sheet background (e.g. purple shadows under cities).

    Excess of min(R,B) over G is magenta; subtract it from R and B so a purple shadow turns
    neutral dark. Near-pure magenta leftovers become fully transparent.
    """
    import numpy as np
    a = np.asarray(img, dtype=np.int16).copy()
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    spill = np.clip(np.minimum(r, b) - g, 0, 255)
    a[..., 0] -= spill
    a[..., 2] -= spill
    al[spill > 150] = 0
    return Image.fromarray(a.clip(0, 255).astype("uint8"), "RGBA")


def grow(rgb, ok, rings):
    """Push colours of `ok` pixels outward `rings` pixels (8-neighbour average). Returns rgb, ok."""
    rgb, ok = rgb.copy(), ok.copy()
    h, w = ok.shape
    for _ in range(rings):
        if ok.all() or not ok.any():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros((h, w), np.float32)
        p_rgb = np.pad(rgb * ok[..., None], ((1, 1), (1, 1), (0, 0)))
        p_ok = np.pad(ok, 1).astype(np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    acc += p_rgb[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx]
                    cnt += p_ok[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx]
        new = ~ok & (cnt > 0)
        rgb[new] = acc[new] / cnt[new, None]
        ok |= new
    return rgb, ok


def unmix_key(img):
    """Chroma-key a raw sheet on its magenta background.

    Pixels are alpha*fg + (1-alpha)*bg. Dark magenta pixels (shadows, smoke) are solved with
    fg = black-ish: the magenta share is how far min(R,B) rises above G. Anti-aliased rims of
    coloured objects instead borrow fg from the nearest solid pixel and get alpha by projecting
    onto the fg-bg line, which removes the pink halo a per-pixel formula leaves on green leaves.
    """
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mag = np.minimum(r, b) - g
    bgmask = mag > 0.7
    bg = np.median(a[bgmask], axis=0) if bgmask.any() else np.array([1, 0, 1], np.float32)
    k = np.clip(mag / max(min(bg[0], bg[2]) - bg[1], 1e-3), 0, 1)
    alpha = 1 - k
    fg = (a - k[..., None] * bg) / np.maximum(alpha[..., None], 1e-3)

    solid = alpha > 0.97
    near_fg, near = grow(a, solid, 6)
    # Dark purple/plum pixels are shadows the AI cast onto the magenta: model them as
    # bg * darkness, i.e. black with alpha = how much darker than the background they are.
    shadow = (g < 0.15) & (np.minimum(r, b) > g + 0.04) & (np.maximum(r, b) < 0.75)
    # only next to the background: dark plum pixels inside an object are shading, not shadow
    from PIL import ImageFilter
    clear8 = Image.fromarray(((alpha < 0.5) * 255).astype("uint8")).filter(ImageFilter.MaxFilter(17))
    shadow &= np.asarray(clear8) > 0
    rim = near & ~solid & ~shadow
    d = near_fg - bg
    proj = ((a - bg) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-4)
    alpha = np.where(rim, np.clip(proj, 0, 1), alpha)
    fg = np.where(rim[..., None], near_fg, fg)
    dark = 1 - (r + b) / max(bg[0] + bg[2], 1e-3)
    alpha = np.where(shadow, np.clip(dark * 0.8, 0, 0.8), alpha)
    fg = np.where(shadow[..., None], 0.06, fg)

    alpha = np.clip((alpha - 0.04) / 0.96, 0, 1)
    fg = defringe(np.clip(fg, 0, 1), alpha, shadow)
    # invisible pixels hold junk colour; give them edge colour so resampling cannot pull it in
    edge, _ = grow(fg, alpha >= 0.05, 8)
    fg = np.where((alpha < 0.05)[..., None], edge, fg)
    out = np.dstack([fg, alpha]) * 255
    return Image.fromarray(out.astype("uint8"), "RGBA")


def defringe(fg, alpha, shadow, band_px=4):
    """Remove the background tint that survives keying on edges and translucent effects.

    - Semi-transparent pixels (glows, smoke, soft rims; not cast shadows) take the hue of the
      nearest solid part of the same object and keep their own brightness, so a glow around a
      teal whirlpool stays teal instead of the indigo/violet left over from the magenta.
    - Opaque pixels in a thin band near transparency that are rose/peach get the same treatment.
    Pink or purple things inside an object are never touched.
    """
    from PIL import ImageFilter
    a8 = Image.fromarray((alpha * 255).astype("uint8"))
    near_clear = np.asarray(a8.filter(ImageFilter.MinFilter(2 * band_px + 1))) < 128
    r, g, b = fg[..., 0], fg[..., 1], fg[..., 2]
    rose = (r > g + 0.05) & (b > g - 0.15)
    solid = alpha >= 0.9
    soft = (alpha > 0) & ~solid & ~shadow
    hard = solid & near_clear & rose
    lum = lambda c: c @ np.array([0.3, 0.59, 0.11], np.float32)
    inner, _ = grow(fg, solid & ~(near_clear & rose), 6 * band_px)
    ratio = np.clip(lum(fg) / np.maximum(lum(inner), 0.02), 0, 1.5)[..., None]
    fix = soft | hard
    fg = fg.copy()
    fg[fix] = (inner * ratio)[fix]
    return fg.clip(0, 1)


def bleed(img, valid, rings=12):
    """Give pixels outside `valid` the colour of the nearest valid pixels (alpha untouched).

    Hex rims the AI left as background, and fully transparent pixels, then carry clean colour
    instead of junk that texture filtering would smear into pink halos.
    """
    a = np.asarray(img, dtype=np.float32).copy()
    if not valid.any():
        return img
    rgb, ok = grow(a[..., :3], valid, rings)
    rgb[~ok] = rgb[ok].mean(axis=0)  # far-away transparent pixels: any neutral colour will do
    a[..., :3] = rgb
    return Image.fromarray(a.clip(0, 255).astype("uint8"), "RGBA")


def smooth_mask(alpha_small, size, grow_px=0):
    """Upscale a pixel-art alpha mask without stair steps (bicubic, blur, re-sharpen)."""
    from PIL import ImageFilter
    m = alpha_small
    if grow_px:
        m = m.filter(ImageFilter.MaxFilter(2 * grow_px + 1))
    up = m.resize(size, Image.BICUBIC)
    sc = size[0] / alpha_small.width
    up = up.filter(ImageFilter.GaussianBlur(sc * 0.9))
    a = np.asarray(up, dtype=np.float32) / 255
    return Image.fromarray((np.clip((a - 0.5) * 2.5 + 0.5, 0, 1) * 255).astype("uint8"))


def warm_rose(img):
    """Turn rose-tinted browns (magenta contamination, hue ~0-15 deg with G~B) into warm browns.

    Saturated reds (flags, banners) and very bright pinks are left alone.
    """
    hsv = np.asarray(img.convert("RGB").convert("HSV"), dtype=np.int16).copy()
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    rose = ((h <= 11) | (h >= 244)) & (s >= 38) & (s <= 166) & (v < 217)  # 0-15 deg, 345-360 deg
    h[rose] = 16  # ~22 deg: warm brown
    rgb = Image.fromarray(hsv.astype("uint8"), "HSV").convert("RGB")
    rgb.putalpha(img.getchannel("A"))
    return rgb


def cool_violet(img):
    """Rotate violet/lavender (hue 225-300 deg) to sea blue (195 deg), keeping S and V."""
    hsv = np.asarray(img.convert("RGB").convert("HSV"), dtype=np.int16).copy()
    h = hsv[..., 0]
    h[(h >= 159) & (h <= 213)] = 138
    rgb = Image.fromarray(hsv.astype("uint8"), "HSV").convert("RGB")
    rgb.putalpha(img.getchannel("A"))
    return rgb


def calm_soft_violet(img):
    """Translucent pixels with true violet hue (245-300 deg) -> blue, half saturation.

    Opaque pixels are left alone, so genuinely purple objects keep their colour; only glows,
    halos and soft rims (where magenta leftovers live) are cooled.
    """
    hsv = np.asarray(img.convert("RGB").convert("HSV"), dtype=np.int16).copy()
    al = np.asarray(img.getchannel("A"))
    h, sat = hsv[..., 0], hsv[..., 1]
    m = (al < 205) & (h >= 174) & (h <= 213)
    h[m] = 148
    sat[m] //= 2
    rgb = Image.fromarray(hsv.astype("uint8"), "HSV").convert("RGB")
    rgb.putalpha(img.getchannel("A"))
    return rgb


def resize_premul(img, size):
    """Resize RGBA with premultiplied alpha so transparent pixels do not tint the edges."""
    a = np.asarray(img, dtype=np.float32) / 255
    pm = Image.fromarray((np.dstack([a[..., :3] * a[..., 3:], a[..., 3]]) * 255).astype("uint8"), "RGBA")
    r = np.asarray(pm.resize(size, Image.LANCZOS), dtype=np.float32) / 255
    al = r[..., 3:]
    rgb = np.where(al > 1e-3, r[..., :3] / np.maximum(al, 1e-3), 0)
    return Image.fromarray((np.dstack([rgb.clip(0, 1), al]) * 255).astype("uint8"), "RGBA")


def unpack(name, restyled_dir, out_dir, keep_alpha=False, key=False, scale=1):
    manifest = json.loads((SHEETS / f"{name}.json").read_text())
    n = 0
    for sh in manifest["sheets"]:
        src = Path(restyled_dir) / sh["file"]
        if not src.exists():
            print("missing", src)
            continue
        sheet = Image.open(src).resize((SHEET, SHEET), Image.LANCZOS)
        sheet = unmix_key(sheet) if key else sheet.convert("RGBA")
        for e in sh["sprites"]:
            x, y, w, h = e["box"]
            l, t, r, b = e["crop"]
            ow, oh = e["orig"]
            sf = w / (r - l)  # sheet px per original px
            m = 4  # widen the crop: the AI often paints a little past the original bounding box
            l2, t2, r2, b2 = max(0, l - m), max(0, t - m), min(ow, r + m), min(oh, b + m)
            x, y = round(x - (l - l2) * sf), round(y - (t - t2) * sf)
            w, h = round((r2 - l2) * sf), round((b2 - t2) * sf)
            l, t, r, b = l2, t2, r2, b2
            oa = Image.open(EXTRACTED / f"{e['region']}.png").getchannel("A")
            solid = oa.histogram()[255] > 0.6 * oa.width * oa.height
            if keep_alpha and solid:
                # Fit the AI's real hex silhouette (its side points often stick out past the original
                # box) onto the original hex box, so the canvas edge never clips the points flat.
                x0, y0, w0, h0 = e["box"]
                win = (x0 - 14, y0 - 14, x0 + w0 + 14, y0 + h0 + 14)
                sil = sheet.crop(win).getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
                if sil:
                    x, y = win[0] + sil[0], win[1] + sil[1]
                    w, h = sil[2] - sil[0], sil[3] - sil[1]
                    l, t, r, b = oa.point(lambda v: 255 if v > 128 else 0).getbbox()
            # scale>1 keeps the AI detail; Unciv sizes tile images to the hex, not by pixel count
            part = resize_premul(sheet.crop((x, y, x + w, y + h)), ((r - l) * scale, (b - t) * scale))
            img = Image.new("RGBA", (e["orig"][0] * scale, e["orig"][1] * scale))
            img.paste(part, (l * scale, t * scale))
            img = despill(img)
            ua = np.asarray(img.getchannel("A")) / 255
            if keep_alpha and solid:
                # Solid hex tiles keep the AI's own anti-aliased bevelled outline (cutting it to the
                # pixel-art hex gave jagged, unevenly clipped rims); only fill pinholes.
                from PIL import ImageFilter
                img = bleed(img, ua > 0.15)
                k = 2 * scale + 1
                img.putalpha(img.getchannel("A").filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k)))
                hexm = np.asarray(smooth_mask(oa, img.size)) > 128
                aim = np.asarray(img.getchannel("A")) > 128
                if (hexm & aim).sum() / max((hexm | aim).sum(), 1) < 0.92:
                    # AI did not draw a hex here (e.g. a snow drift): fall back to the hex outline
                    img = bleed(img, aim, rings=40)
                    soft = img.filter(ImageFilter.GaussianBlur(6 * scale))  # streak-free corner fill
                    img = Image.composite(img, soft, Image.fromarray((aim * 255).astype("uint8")))
                    img.putalpha(smooth_mask(oa, img.size))
            elif MASKED.search(e["region"]):
                # thin strips (rivers, terrain edges): the AI paints a wide band, so cut it to the
                # original shape and keep only the painted texture
                img = bleed(img, ua > 0.15, rings=40)
                img.putalpha(smooth_mask(oa, img.size, grow_px=1))
            else:
                # Overlays and units keep the restyled cut-out; near-invisible pixels get clean colour.
                img = bleed(img, ua > 0.15)
            img = warm_rose(img)
            if WATER.search(e["region"]):
                img = cool_violet(img)
            img = calm_soft_violet(img)
            if "Pillaged" in e["region"]:
                # pillaged overlays had a translucent base that the AI painted purple; closing the
                # alpha fills the speckled holes the keying leaves in their rubble
                from PIL import ImageFilter
                k = 4 * scale + 1
                img.putalpha(img.getchannel("A").filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k)))
            if re.search(r"/Units/.*-\d$", e["region"]):
                # civ-colour mask layers of the old pixel units no longer line up: blank them
                img = Image.new("RGBA", (4, 4))  # Unciv scales by width; size is irrelevant when blank
            for region in [e["region"], *manifest["dupes"].get(e["region"], [])]:
                dst = Path(out_dir) / f"{region}.png"
                dst.parent.mkdir(parents=True, exist_ok=True)
                img.save(dst)
                n += 1
    paint_rivers(out_dir, scale)
    print(f"{n} sprites -> {out_dir}")


def paint_rivers(out_dir, scale):
    """Rivers: cut the restyled Lakes water to each original river's thin shape.

    The AI cannot keep a 3px river line in place, so its own river art does not line up.
    """
    tiles = Path(out_dir) / "TileSets/HexaRealm/Tiles"
    if not (tiles / "Lakes.png").exists():
        return
    water = Image.open(tiles / "Lakes.png").convert("RGBA")
    for name in ("River-Bottom", "River-BottomLeft", "River-BottomRight"):
        oa = Image.open(EXTRACTED / f"TileSets/HexaRealm/Tiles/{name}.png").getchannel("A")
        size = (oa.width * scale, oa.height * scale)
        img = water.resize(size, Image.LANCZOS)
        img.putalpha(smooth_mask(oa, size, grow_px=1))
        img.save(tiles / f"{name}.png")


def paint_edges(out_dir, scale):
    """Terrain edges (beach, lake shore, ocean rim): texture transfer from restyled tiles.

    Edges are 1-3px strips the AI cannot keep in place, so each original pixel is classed by
    colour (sand / foam / shallow / deep) and filled with the matching restyled tile texture,
    then cut to the original shape. Result matches the painted tiles exactly.
    """
    from PIL import ImageFilter
    tiles = Path(out_dir) / "TileSets/HexaRealm/Tiles"
    tex = {k: np.asarray(Image.open(tiles / f"{v}.png").convert("RGB"), np.float32)
           for k, v in {"sand": "Desert", "coast": "Coast", "ocean": "Ocean", "lake": "Lakes"}.items()}
    n = 0
    for f in sorted((EXTRACTED / "TileSets/HexaRealm/Edges").rglob("*.png")):
        src = Image.open(f).convert("RGBA")
        size = (src.width * scale, src.height * scale)
        a = np.asarray(src, np.float32) / 255
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        lum = 0.3 * r + 0.59 * g + 0.11 * b
        sand = (r > b + 0.08) & (r > 0.5)
        foam = ~sand & (lum > 0.72)
        deep = ~sand & ~foam & (lum < 0.42)
        shallow = ~sand & ~foam & ~deep
        water = "lake" if "Fresh" in f.name else "coast"
        layers = [(sand, tex["sand"]), (shallow, tex[water]),
                  (foam, tex[water] * 0.45 + 255 * 0.55), (deep, tex["ocean"])]
        acc = np.zeros((size[1], size[0], 3), np.float32)
        wsum = np.zeros((size[1], size[0]), np.float32)
        for mask, t in layers:
            m = Image.fromarray((mask * 255).astype("uint8")).resize(size, Image.BICUBIC)
            w = np.asarray(m.filter(ImageFilter.GaussianBlur(scale * 0.5)), np.float32) / 255
            tt = np.asarray(Image.fromarray(t.clip(0, 255).astype("uint8")).resize(size, Image.LANCZOS), np.float32)
            acc += tt * w[..., None]
            wsum += w
        rgb = acc / np.maximum(wsum, 1e-3)[..., None]
        al = src.getchannel("A").resize(size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(scale * 0.9))
        al = al.point(lambda v: max(0, min(255, int((v - 128) * 1.8 + 128))))
        out = Image.fromarray(rgb.clip(0, 255).astype("uint8"), "RGB")
        out.putalpha(al)
        rel = f.relative_to(EXTRACTED)
        dst = Path(out_dir) / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        out.save(dst)
        n += 1
    print(f"{n} edges painted -> {out_dir}")


def soft_alpha_up(a_small, size, scale):
    """Upscale a translucent alpha mask smoothly (no re-sharpening, keeps partial alpha)."""
    from PIL import ImageFilter
    return a_small.resize(size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(scale * 0.4))


def fill_translucent(name, out_dir, scale):
    """Sprites left out of the AI sheets (translucent overlays) so nothing stays pixelated.

    - unit civ-colour layers: blank (old pixel masks would sit on top of the new units)
    - flood plains: restyled Grassland texture in the original translucent shape
    - everything else: smooth upscale of the original
    """
    manifest = json.loads((SHEETS / f"{name}.json").read_text())
    tiles = Path(out_dir) / "TileSets/HexaRealm/Tiles"
    n = 0
    for region in manifest["translucent"]:
        src = Image.open(EXTRACTED / f"{region}.png").convert("RGBA")
        size = (src.width * scale, src.height * scale)
        if re.search(r"/Units/.*-\d$", region):
            out = Image.new("RGBA", (4, 4))
        elif region.endswith("Flood plains"):
            out = Image.open(tiles / "Grassland.png").convert("RGBA").resize(size, Image.LANCZOS)
            out.putalpha(soft_alpha_up(src.getchannel("A"), size, scale))
        else:
            out = resize_premul(src, size)
            out.putalpha(soft_alpha_up(src.getchannel("A"), size, scale))
        dst = Path(out_dir) / f"{region}.png"
        dst.parent.mkdir(parents=True, exist_ok=True)
        out.save(dst)
        n += 1
    print(f"{n} translucent/road sprites -> {out_dir}")


def upscale(prefix, out_dir, scale):
    """Smoothly upscale original sprites (no AI) so unrestyled ones are not blocky next to 4x art."""
    n = 0
    for r in csv.DictReader(open(EXTRACTED / "index.csv", encoding="utf-8")):
        if not r["region"].startswith(prefix):
            continue
        img = Image.open(EXTRACTED / f"{r['region']}.png").convert("RGBA")
        size = (img.width * scale, img.height * scale)
        big = resize_premul(img, size)
        big.putalpha(smooth_mask(img.getchannel("A"), size))
        dst = Path(out_dir) / f"{r['region']}.png"
        dst.parent.mkdir(parents=True, exist_ok=True)
        big.save(dst)
        n += 1
    print(f"{n} sprites upscaled -> {out_dir}")


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    if cmd == "pack":
        pack(a[0], a[1], int(a[2]) if len(a) > 2 else 128, a[3] if len(a) > 3 else "#FF00FF")
    elif cmd == "translucent":
        fill_translucent(a[0], a[1], int(a[2]))
    elif cmd == "edges":
        paint_edges(a[0], int(a[1]))
    elif cmd == "upscale":
        upscale(a[0], a[1], int(a[2]))
    else:
        sc = next((int(x.split("=")[1]) for x in a if x.startswith("--scale=")), 1)
        unpack(a[0], a[1], a[2], "--keep-alpha" in a, "--key" in a, sc)
