# -*- coding: utf-8 -*-
"""
grab.py — 屏幕/窗口截图，输出可用 ViewImage 直接看的 PNG（无 Pillow 依赖）

用法:
    python grab.py                     # 全屏 -> shot.png
    python grab.py 460956              # 指定 hwnd 窗口 -> shot.png
    python grab.py 460956 out.png      # 指定输出名
    python grab.py --crop 0,1000,1920,1080 out.png
    python grab.py --scale 2           # 放大 2 倍便于看小字
"""
import ctypes
import ctypes.wintypes as wt
import struct
import sys
import zlib

user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")


class BMIH(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


def grab(x, y, w, h):
    """返回 RGB 字节（top-down，每行 w*3 无填充）"""
    hdc = user32.GetDC(0)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem, bmp)
    gdi32.BitBlt(mem, 0, 0, w, h, hdc, x, y, 0x00CC0020)

    bi = BMIH()
    bi.biSize = ctypes.sizeof(BMIH)
    bi.biWidth = w
    bi.biHeight = -h            # 负数 = top-down
    bi.biPlanes = 1
    bi.biBitCount = 24
    bi.biCompression = 0
    pad = ((w * 3 + 3) // 4) * 4
    bi.biSizeImage = pad * h
    buf = ctypes.create_string_buffer(bi.biSizeImage)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(0, hdc)

    raw = buf.raw
    # BGR -> RGB，去行尾填充
    out = bytearray(w * h * 3)
    for row in range(h):
        src = row * pad
        dst = row * w * 3
        line = raw[src:src + w * 3]
        # swap
        out[dst:dst + w * 3] = bytes(b for i in range(0, len(line), 3)
                                     for b in (line[i + 2], line[i + 1], line[i]))
    return bytes(out), w, h


def scale_rgb(rgb, w, h, k):
    if k <= 1:
        return rgb, w, h
    nw, nh = w * k, h * k
    out = bytearray(nw * nh * 3)
    for yy in range(h):
        base = yy * w * 3
        nrow = bytearray(nw * 3)
        for xx in range(w):
            p = rgb[base + xx * 3: base + xx * 3 + 3]
            nrow[xx * 3 * k: xx * 3 * k + 3 * k] = p * k
        for j in range(k):
            d = (yy * k + j) * nw * 3
            out[d:d + nw * 3] = nrow
    return bytes(out), nw, nh


def write_png(path, rgb, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    args = [a for a in sys.argv[1:]]
    k = 1
    if "--scale" in args:
        i = args.index("--scale")
        k = int(args[i + 1])
        del args[i:i + 2]

    if args and args[0] == "--crop":
        x, y, x2, y2 = [int(v) for v in args[1].split(",")]
        w, h = x2 - x, y2 - y
        out = args[2] if len(args) > 2 else "crop.png"
    elif args and args[0].isdigit():
        hwnd = int(args[0])
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        x, y, w, h = r.left, r.top, r.right - r.left, r.bottom - r.top
        out = args[1] if len(args) > 1 else "shot.png"
        print("hwnd=%d rect=(%d,%d,%d,%d) size=%dx%d" % (hwnd, r.left, r.top, r.right, r.bottom, w, h))
    else:
        user32.SetProcessDPIAware()
        x, y = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
        w, h = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
        out = args[0] if args else "shot.png"

    if w <= 0 or h <= 0:
        print("尺寸无效 %dx%d" % (w, h))
        return

    rgb, w, h = grab(x, y, w, h)
    rgb, w2, h2 = scale_rgb(rgb, w, h, k)
    n = write_png(out, rgb, w2, h2)
    print("%s  %dx%d  %d bytes" % (out, w2, h2, n))


if __name__ == "__main__":
    main()