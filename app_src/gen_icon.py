import os
import struct
import zlib


def _make_png(size: int) -> bytes:
    """Generate a crisp emerald-green shield + vault badge PNG of size x size without external deps."""
    w = h = size
    rows = []
    cx, cy = w / 2.0, h / 2.0
    r_outer = w * 0.46
    r_inner = w * 0.36
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            dx = x - cx
            dy = y - cy
            dist = (dx * dx + dy * dy) ** 0.5
            if dist <= r_outer:
                # Deep slate border -> vibrant emerald ring -> dark emerald vault core
                if dist >= r_inner:
                    # Bright emerald ring (#10b981 -> #34d399 gradient)
                    t = max(0.0, min(1.0, (cy - dy) / max(1.0, h)))
                    r = int(16 + 36 * t)
                    g = int(185 + 26 * t)
                    b = int(129 + 24 * t)
                    a = 255
                else:
                    # Core dark slate (#0f172a) with centered cloud/lock highlight
                    nx = dx / max(1.0, r_inner)
                    ny = dy / max(1.0, r_inner)
                    in_lock_body = (-0.36 <= nx <= 0.36) and (-0.05 <= ny <= 0.48)
                    shackle_d = ((nx) ** 2 + (ny + 0.12) ** 2) ** 0.5
                    in_shackle = (0.16 <= shackle_d <= 0.30) and (ny <= -0.02)
                    if in_lock_body or in_shackle:
                        r, g, b, a = 240, 253, 244, 255
                    else:
                        r, g, b, a = 15, 23, 42, 255
            else:
                r, g, b, a = 0, 0, 0, 0
            row.extend((r, g, b, a))
        rows.append(bytes(row))

    raw = b"".join(rows)

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")


def write_ico(path: str) -> None:
    sizes = [16, 32, 48, 64, 128, 256]
    pngs = [_make_png(s) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = []
    for s, data in zip(sizes, pngs):
        dim = 0 if s == 256 else s
        entries.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(header)
        for e in entries:
            f.write(e)
        for data in pngs:
            f.write(data)


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_icon.ico")
    write_ico(out)
    print("WROTE_ICO:", out, os.path.getsize(out))
