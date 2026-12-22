"""Crop the supplied category screenshots into transparent app illustrations."""
import argparse
import struct
import zlib
from pathlib import Path


def read_png(path):
    data = Path(path).read_bytes()
    pos, compressed = 8, bytearray()
    while pos < len(data):
        size = struct.unpack_from(">I", data, pos)[0]
        kind = data[pos + 4:pos + 8]
        content = data[pos + 8:pos + 8 + size]
        if kind == b"IHDR":
            width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", content)
        elif kind == b"IDAT":
            compressed.extend(content)
        pos += size + 12
    if depth != 8 or color not in (2, 6) or interlace:
        raise ValueError("Expected a non-interlaced 8-bit RGB or RGBA PNG")
    channels = 3 if color == 2 else 4
    raw = zlib.decompress(compressed)
    stride = width * channels
    previous = bytearray(stride)
    rows = []
    for y in range(height):
        offset = y * (stride + 1)
        mode = raw[offset]
        row = bytearray(raw[offset + 1:offset + 1 + stride])
        for x in range(stride):
            a = row[x - channels] if x >= channels else 0
            b = previous[x]
            c = previous[x - channels] if x >= channels else 0
            if mode == 1:
                value = a
            elif mode == 2:
                value = b
            elif mode == 3:
                value = (a + b) // 2
            elif mode == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                value = a if pa <= pb and pa <= pc else b if pb <= pc else c
            else:
                value = 0
            row[x] = (row[x] + value) & 255
        rows.append(row)
        previous = row
    return rows, channels


def chunk(kind, content):
    return struct.pack(">I", len(content)) + kind + content + struct.pack(">I", zlib.crc32(kind + content) & 0xffffffff)


def crop(rows, channels, x, y, destination, size=290):
    pixels = bytearray()
    for row in rows[y:y + size]:
        pixels.append(0)
        for col in range(x, x + size):
            r, g, b = row[col * channels:col * channels + 3]
            light = .2126 * r + .7152 * g + .0722 * b
            alpha = int(255 * max(0, min(1, (light - 43) / 32)))
            if r > g * 1.12 and r > b * 1.12 and r > 65:
                r, g, b = (min(255, int(light * .92 + 30)),
                           min(255, int(light * .68 + 22)),
                           min(255, int(light * 1.35 + 45)))
            pixels.extend((r, g, b, alpha))
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    Path(destination).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
                                  chunk(b"IDAT", zlib.compress(pixels, 9)) + chunk(b"IEND", b""))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--first", required=True)
    parser.add_argument("--second", required=True)
    args = parser.parse_args()
    output = Path(__file__).resolve().parents[1] / "static" / "category-images"
    output.mkdir(parents=True, exist_ok=True)
    selections = [
        (args.second, [("biceps", 190, 426), ("chest", 695, 426),
                       ("back", 190, 875), ("triceps", 695, 875),
                       ("shoulders", 190, 1324), ("abs", 695, 1324),
                       ("legs", 190, 1773), ("traps", 695, 1773)]),
        (args.first, [("cardio", 190, 1390), ("glutes", 695, 1390),
                      ("forearms", 190, 1839), ("calves", 695, 1839)]),
    ]
    for source, entries in selections:
        rows, channels = read_png(source)
        for name, x, y in entries:
            crop(rows, channels, x, y, output / (name + ".png"))


if __name__ == "__main__":
    main()
