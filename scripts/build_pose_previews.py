"""Prepare exercise-card previews. Requires Pillow and the pose assets.

Coordinates refer to a 200 x 180 preview tile. The ellipses softly tint the
visible working area. Supply --screenshot to use the six supplied curl images.
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from exercise_catalog import CATALOG

E = lambda x, y, rx, ry: (x, y, rx, ry)
HIGHLIGHTS = {
    "biceps": [[E(89, 53, 8, 12)], [E(84, 52, 7, 12)], [E(92, 55, 9, 11)],
               [E(98, 57, 10, 10)], [E(97, 61, 10, 10)], [E(91, 56, 7, 12)],
               [E(87, 53, 6, 11), E(112, 53, 6, 11)], [E(90, 58, 9, 12)],
               [E(82, 57, 6, 11), E(108, 57, 6, 11)]],
    "chest": [[E(104, 87, 9, 5)], [E(80, 85, 10, 5)], [E(108, 88, 9, 5)],
              [E(127, 82, 12, 5)], [E(106, 53, 14, 11)], [E(98, 72, 13, 10)],
              [E(94, 61, 10, 10)], [E(127, 81, 13, 5)]],
    "back": [[E(96, 57, 13, 15)], [E(98, 67, 13, 13)], [E(98, 49, 14, 10)],
             [E(83, 67, 12, 15)], [E(86, 52, 9, 15)], [E(110, 57, 15, 9)],
             [E(81, 61, 10, 15)], [E(95, 65, 12, 10)]],
    "triceps": [[E(75, 53, 7, 14)], [E(85, 87, 10, 5)], [E(100, 39, 8, 16)],
                [E(105, 57, 8, 13)], [E(85, 75, 8, 6)], [E(90, 73, 11, 8)],
                [E(110, 32, 7, 14)], [E(127, 89, 10, 5)]],
    "shoulders": [[E(86, 40, 7, 8), E(112, 40, 7, 8)],
                  [E(84, 48, 8, 9), E(115, 48, 8, 9)],
                  [E(101, 46, 12, 8)], [E(82, 36, 8, 10), E(116, 36, 8, 10)],
                  [E(85, 53, 8, 10), E(114, 53, 8, 10)], [E(95, 53, 10, 10)],
                  [E(88, 49, 9, 10), E(117, 49, 9, 10)], [E(85, 53, 9, 10)]],
    "abs": [[E(95, 89, 20, 7)], [E(89, 93, 14, 7)], [E(91, 99, 12, 5)],
            [E(96, 94, 12, 6)], [E(76, 103, 9, 13)], [E(95, 88, 15, 6)],
            [E(99, 107, 17, 7)], [E(90, 106, 17, 6)]],
    "legs": [[E(110, 103, 9, 10)], [E(102, 75, 12, 10)], [E(125, 108, 11, 15)],
             [E(97, 97, 10, 17)], [E(83, 104, 15, 6)], [E(107, 85, 15, 9)],
             [E(118, 105, 11, 15)], [E(105, 105, 15, 11)], [E(115, 103, 13, 8)],
             [E(112, 125, 8, 13)]],
    "traps": [[E(99, 34, 17, 8)], [E(99, 34, 17, 8)], [E(99, 36, 17, 8)],
              [E(99, 34, 17, 8)], [E(100, 35, 17, 8)], [E(86, 40, 16, 8)],
              [E(86, 40, 13, 9)], [E(100, 42, 16, 10)]],
    "cardio": [[] for _ in range(8)],
    "glutes": [[E(115, 103, 13, 8)], [E(106, 106, 14, 8)], [E(105, 106, 14, 8)],
               [E(115, 96, 14, 9)], [E(112, 105, 12, 8)], [E(114, 103, 13, 8)],
               [E(78, 92, 10, 12)], [E(111, 91, 12, 12)]],
    "forearms": [[E(113, 89, 12, 7)], [E(111, 88, 12, 7)], [E(110, 88, 12, 7)],
                 [E(111, 88, 12, 7)], [E(113, 88, 12, 7)], [E(99, 82, 11, 9)],
                 [E(111, 48, 17, 8)], [E(91, 68, 17, 8)]],
    "calves": [[E(113, 126, 8, 15)], [E(113, 126, 8, 15)], [E(114, 121, 9, 14)],
               [E(109, 123, 9, 15)], [E(113, 126, 8, 15)], [E(78, 82, 12, 9)],
               [E(110, 126, 8, 15)], [E(112, 125, 8, 15)]],
}


def tile_image(path):
    image = Image.open(path).convert("RGBA")
    if "static/exercises/" in path.as_posix():
        pixels = image.load()
        for y in range(image.height):
            for x in range(image.width):
                r, g, b, a = pixels[x, y]
                if b > r * 1.03 and g > r * 1.03:
                    pixels[x, y] = (r, g, b, 0)
    image.thumbnail((360, 360), Image.Resampling.LANCZOS)
    tile = Image.new("RGBA", (400, 360))
    tile.alpha_composite(image, ((400 - image.width) // 2, (360 - image.height) // 2))
    return tile


def tint(tile, ellipses):
    mask = Image.new("L", tile.size)
    draw = ImageDraw.Draw(mask)
    for x, y, rx, ry in ellipses:
        draw.ellipse(((x-rx)*2, (y-ry)*2, (x+rx)*2, (y+ry)*2), fill=180)
    mask = mask.filter(ImageFilter.GaussianBlur(3))
    src, out = tile.load(), tile.copy()
    dst, strength = out.load(), mask.load()
    for y in range(tile.height):
        for x in range(tile.width):
            r, g, b, a = src[x, y]
            l = .2126*r + .7152*g + .0722*b
            amount = strength[x, y] / 255 * max(0, min(1, (l-65)/55))
            red = (min(255, 1.22*l+42), min(255, .86*l+24), min(255, .88*l+28))
            dst[x, y] = tuple(int(l + (c-l)*amount) for c in red) + (a,)
    return out


def finish_tile(tile):
    """Remove the studio floor and isolated background pixels, then frame the pose."""
    gray = ImageOps.grayscale(tile)
    alpha = tile.getchannel("A")
    bright = ImageChops.multiply(gray.point(lambda p: 255 if p > 75 else 0),
                                 alpha.point(lambda p: 255 if p > 120 else 0))
    pixels = bright.load()
    seen = set()
    keep = Image.new("L", tile.size)
    out = keep.load()
    for y in range(tile.height):
        for x in range(tile.width):
            if not pixels[x, y] or (x, y) in seen:
                continue
            stack, component = [(x, y)], []
            seen.add((x, y))
            while stack:
                px, py = stack.pop()
                component.append((px, py))
                for nx, ny in ((px-1, py), (px+1, py), (px, py-1), (px, py+1)):
                    if 0 <= nx < tile.width and 0 <= ny < tile.height and pixels[nx, ny] and (nx, ny) not in seen:
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if len(component) >= 30:
                for px, py in component:
                    out[px, py] = 255
    small = keep.resize((100, 90), Image.Resampling.BOX)
    small = small.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.MinFilter(11))
    keep = small.resize(tile.size, Image.Resampling.BILINEAR)
    keep = keep.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(2))
    # Retain nearby dark equipment, which can fall below the figure threshold.
    nearby = bright.resize((100, 90), Image.Resampling.BOX)
    nearby = nearby.filter(ImageFilter.MaxFilter(15)).resize(tile.size, Image.Resampling.BILINEAR)
    nearby = nearby.filter(ImageFilter.GaussianBlur(5))
    candidate = gray.point(lambda p: max(0, min(255, (p - 25) * 255 // 18)))
    candidate = ImageChops.multiply(candidate, alpha.point(lambda p: 255 if p > 40 else 0))
    nearby = ImageChops.multiply(nearby, candidate)
    # Exclude the studio floor below the figure's feet.
    box = bright.getbbox()
    if box:
        floor = max(box[1], box[3] - max(12, (box[3] - box[1]) // 12))
        ImageDraw.Draw(nearby).rectangle((0, floor, tile.width, tile.height), fill=0)
    mask = ImageChops.lighter(ImageChops.multiply(alpha, keep), nearby)
    tile.putalpha(mask)
    # Lift dark neutral tones so black plates and dumbbells remain visible.
    pixels = tile.load()
    for y in range(tile.height):
        for x in range(tile.width):
            r, g, b, a = pixels[x, y]
            if not a or max(r, g, b) - min(r, g, b) > 18:
                continue
            l = .2126*r + .7152*g + .0722*b
            lift = 34 * max(0, min(1, (110-l)/55))
            pixels[x, y] = (min(255, int(r+lift)), min(255, int(g+lift)), min(255, int(b+lift)), a)
    box = tile.getchannel("A").getbbox()
    if not box:
        return tile
    image = tile.crop(box)
    image = ImageOps.contain(image, (376, 336), Image.Resampling.LANCZOS)
    result = Image.new("RGBA", tile.size)
    result.alpha_composite(image, ((400-image.width)//2, (360-image.height)//2))
    return result


def screenshot_tile(path, index):
    image = Image.open(path).convert("RGBA")
    top = [342, 666, 990, 1314, 1638, 1962][index]
    image = image.crop((80, top, 350, top + 260))
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            r, g, b, _ = pixels[x, y]
            l = .2126*r + .7152*g + .0722*b
            a = int(255 * max(0, min(1, (l-43)/32)))
            if r > g*1.12 and r > b*1.12 and r > 65:
                r, g, b = (min(255, int(l*1.32+50)), min(255, int(l*.90+28)), min(255, int(l*.92+32)))
            pixels[x, y] = (r, g, b, a)
    image.thumbnail((360, 350), Image.Resampling.LANCZOS)
    tile = Image.new("RGBA", (400, 360))
    tile.alpha_composite(image, ((400-image.width)//2, (360-image.height)//2))
    return tile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshot")
    args = parser.parse_args()
    manifest_path = ROOT / "exercise_images.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf8"))
    output = ROOT / "static" / "exercise-poses"
    output.mkdir(exist_ok=True)
    screenshot_slugs = ["barbell-curl", "preacher-curl", "cable-curl",
                         "alternating-dumbbell-curl", "hammer-curl", "reverse-curl"]
    completed = set()
    for category, _, _, exercises in CATALOG:
        for i, (_, slug) in enumerate(exercises):
            if slug in completed:
                continue
            files = manifest[slug]
            path = files.get("peak") or files.get("start") or files.get("main")
            if not path:
                raise ValueError(f"No image for {slug}")
            if args.screenshot and category == "biceps" and slug in screenshot_slugs:
                tile = screenshot_tile(args.screenshot, screenshot_slugs.index(slug))
            else:
                tile = tint(tile_image(ROOT / path.lstrip("/")), HIGHLIGHTS[category][i])
            filename = slug + "-preview.webp"
            finish_tile(tile).save(output / filename, "WEBP", quality=90, method=4)
            files["preview"] = "/static/exercise-poses/" + filename
            completed.add(slug)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
