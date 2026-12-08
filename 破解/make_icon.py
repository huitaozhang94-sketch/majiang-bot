# -*- coding: utf-8 -*-
"""
make_icon.py — 现场生成麻将牌托盘图标 mahjong.ico（32/48/256 三档）

原理：
    ICO 文件只是「目录 + 若干张 BMP」的容器。
    每张图用 BI_RGB 的 32 位 DIB，第 4 字节是 alpha，Windows 直接认。
    所以不需要 Pillow，纯 struct 拼字节就能做出带透明通道的图标。

用法：
    python make_icon.py            # 生成 mahjong.ico + tray_preview.png
"""
import struct
import sys

# 配色：牌面米白、牌背墨绿、花纹朱红
FACE = (246, 243, 233, 255)
EDGE = (34, 92, 62, 255)
BACK = (28, 122, 78, 255)
RED = (198, 40, 40, 255)
WHITE = (255, 255, 255, 255)
CLEAR = (0, 0, 0, 0)


def rounded_tile(size):
    """画一张麻将牌：圆角牌体 + 顶部墨绿牌背 + 中央朱红「中」"""
    w = h = size
    px = [[CLEAR] * w for _ in range(h)]

    pad = max(1, size // 16)
    x0, y0, x1, y1 = pad, pad, w - pad, h - pad
    r = max(2, size // 7)

    def in_round_rect(x, y):
        if x < x0 or x >= x1 or y < y0 or y >= y1:
            return False
        cx = min(max(x, x0 + r), x1 - r - 1)
        cy = min(max(y, y0 + r), y1 - r - 1)
        # 只有落在"角块"区域才做圆检查
        if (x < x0 + r or x > x1 - r - 1) and (y < y0 + r or y > y1 - r - 1):
            return (x - cx) ** 2 + (y - cy) ** 2 <= r * r
        return True

    # 牌背高度：顶部 18%
    back_h = max(2, int((y1 - y0) * 0.18))
    for y in range(y0, y1):
        for x in range(x0, x1):
            if not in_round_rect(x, y):
                continue
            if y < y0 + back_h:
                px[y][x] = BACK
            elif y < y0 + back_h + max(1, size // 40):
                px[y][x] = EDGE
            else:
                px[y][x] = FACE

    # 牌面区（用于限制笔画不出界）
    fy0 = y0 + back_h + max(1, size // 40)
    fy1 = y1 - max(1, size // 20)
    fx0 = x0 + max(1, size // 14)
    fx1 = x1 - max(1, size // 14)

    def put(x, y):
        if fx0 <= x < fx1 and fy0 <= y < fy1 and px[y][x] is not CLEAR:
            px[y][x] = RED

    # 「中」：一个扁方框 + 贯穿竖线
    ch_h = fy1 - fy0
    ch_w = fx1 - fx0
    t = max(1, size // 14)                        # 笔画粗细
    bw = max(3, int(ch_w * 0.34))                 # 方框半宽
    bh = max(3, int(ch_h * 0.26))                 # 方框半高
    cx = (fx0 + fx1) // 2
    box_cy = fy0 + int(ch_h * 0.58)               # 方框中心略偏下

    # 方框四边
    for x in range(cx - bw, cx + bw):
        for k in range(t):
            put(x, box_cy - bh + k)
            put(x, box_cy + bh - 1 - k)
    for y in range(box_cy - bh, box_cy + bh):
        for k in range(t):
            put(cx - bw + k, y)
            put(cx + bw - 1 - k, y)

    # 贯穿竖线（从牌面上沿到方框下沿以下）
    vx = cx - t // 2
    for y in range(fy0 + max(1, size // 24), box_cy + bh):
        for k in range(t):
            put(vx + k, y)

    # 外描边
    for y in range(h):
        for x in range(w):
            if px[y][x] is not CLEAR:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and px[ny][nx] is not CLEAR:
                    px[y][x] = EDGE
                    break

    return px


def dib_bytes(px, size):
    """生成 ICO 用的 BMP：BITMAPINFOHEADER + 像素(自底向上) + AND 掩码"""
    hdr = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                      size * size * 4, 0, 0, 0, 0)
    body = bytearray()
    for y in range(size - 1, -1, -1):          # 自底向上
        for x in range(size):
            b, g, r, a = px[y][x][2], px[y][x][1], px[y][x][0], px[y][x][3]
            body += bytes((b, g, r, a))
    # AND 掩码：每行按 32 位对齐，全 0（用 alpha 通道控制透明）
    mask_row = ((size + 31) // 32) * 4
    body += b"\x00" * (mask_row * size)
    return hdr + bytes(body)


def write_ico(path, sizes=(32, 48, 256)):
    imgs = []
    for s in sizes:
        px = rounded_tile(s)
        imgs.append((s, dib_bytes(px, s)))

    out = bytearray()
    out += struct.pack("<HHH", 0, 1, len(imgs))     # ICONDIR
    offset = 6 + 16 * len(imgs)
    for s, data in imgs:
        b = 0 if s >= 256 else s
        out += struct.pack("<BBBBHHII", b, b, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    for _, data in imgs:
        out += data

    with open(path, "wb") as f:
        f.write(bytes(out))
    return len(out)


def write_png_preview(path, size=128):
    """顺便输出一张放大预览，便于肉眼确认图标长什么样"""
    import zlib
    px = rounded_tile(size)
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            r, g, b, a = px[y][x]
            raw += bytes((r, g, b))
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 6)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "mahjong.ico"
    n = write_ico(out)
    print("生成 %s  %d bytes" % (out, n))
    write_png_preview("tray_preview.png", 128)
    print("预览 tray_preview.png")