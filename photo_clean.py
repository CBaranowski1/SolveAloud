"""Strip container metadata from common still photos without decoding the pixels.

This is a structural validator, not a pixel decoder or an anonymizer. Visible
information, watermarks and data embedded in the image stream can remain.
"""
import re
import struct
import zlib

PNG = b"\x89PNG\r\n\x1a\n"


def check(ok):
    if not ok:
        raise ValueError("Unsupported or malformed still image")


def dimensions(width, height):
    check(0 < width <= 16384 and 0 < height <= 16384 and width * height <= 32000000)


def jpeg(data):
    check(data[:2] == b"\xff\xd8")
    out = bytearray(data[:2])
    pos = 2
    frame = scanned = quantized = huffman = False
    # A marker after scan data can open a new scan or another metadata segment.
    # Byte-stuffed FF00 and restart markers remain in the compressed stream.
    boundary = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")
    for _ in range(4096):
        check(pos + 2 <= len(data) and data[pos] == 255)
        while pos < len(data) and data[pos] == 255:
            pos += 1
        check(pos < len(data))
        marker = data[pos]
        pos += 1
        if marker == 0xD9:
            check(scanned and pos == len(data))
            out.extend(b"\xff\xd9")
            return bytes(out)
        check(pos + 2 <= len(data))
        length = int.from_bytes(data[pos:pos + 2], "big")
        check(2 <= length <= len(data) - pos)
        body = data[pos + 2:pos + length]
        pos += length
        # All APP markers, including JFIF thumbnails, EXIF, XMP, ICC and IPTC.
        if 0xE0 <= marker <= 0xEF or marker == 0xFE:
            continue
        if marker in (0xC0, 0xC2):
            check(not frame and len(body) >= 6 and body[0] == 8)
            components = body[5]
            check(components in (1, 3) and len(body) == 6 + 3 * components)
            dimensions(*struct.unpack(">HH", body[1:5]))
            frame = True
        elif marker == 0xDB:
            check(len(body) >= 65)
            quantized = True
        elif marker == 0xC4:
            check(len(body) >= 18)
            huffman = True
        elif marker == 0xDD:
            check(len(body) == 2)
        elif marker == 0xDA:
            check(frame and quantized and huffman and body and 1 <= body[0] <= components)
            check(len(body) == 4 + 2 * body[0])
        else:
            check(False)
        out.extend(data[pos - length - 2:pos])
        if marker == 0xDA:
            stop = boundary.search(data, pos)
            check(stop is not None and stop.start() > pos)
            out.extend(data[pos:stop.start()])
            pos = stop.start()
            scanned = True
    check(False)


def png(data):
    check(data.startswith(PNG))
    out = bytearray(PNG)
    pos = 8
    pixels = bytearray()
    palette = 0
    alpha = ended = started = False
    for index in range(8192):
        check(pos + 12 <= len(data))
        size, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 12 + size
        check(end <= len(data) and re.fullmatch(rb"[a-zA-Z]{2}[A-Z][a-zA-Z]", kind))
        check(zlib.crc32(data[pos + 4:end - 4]) == int.from_bytes(data[end - 4:end], "big"))
        body = data[pos + 8:end - 4]
        if started and kind != b"IDAT":
            ended = True
        if not index:
            check(kind == b"IHDR" and size == 13)
            w, h, depth, color, comp, filt, interlace = struct.unpack(">IIBBBBB", body)
            dimensions(w, h)
            channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
            check(color in channels and not comp and not filt and not interlace)
            check(depth in (1, 2, 4, 8, 16) and (depth >= 8 or color in (0, 3)))
            check(color != 3 or depth <= 8)
            stride = 1 + (w * depth * channels[color] + 7) // 8
        elif kind == b"PLTE":
            check(not palette and not alpha and not started and color not in (0, 4))
            check(0 < size <= 768 and size % 3 == 0)
            palette = size // 3
            check(color != 3 or palette <= 2 ** depth)
        elif kind == b"tRNS":
            check(not alpha and not started)
            check((color == 3 and 0 < size <= palette) or (color == 0 and size == 2)
                  or (color == 2 and size == 6))
            alpha = True
        elif kind == b"IDAT":
            check(not ended and (color != 3 or palette))
            started = True
            pixels.extend(body)
        elif kind == b"IEND":
            check(end == len(data) and not size and pixels)
            # Bound decompression and reject extra payloads after the image.
            stream = zlib.decompressobj()
            try:
                expected = stride * h
                check(expected <= 128 * 1024 * 1024)
                rows = stream.decompress(bytes(pixels), expected + 1)
                check(len(rows) == expected and stream.eof and not stream.unused_data)
                check(all(x < 5 for x in rows[::stride]))
            except zlib.error as exc:
                raise ValueError("Invalid PNG image stream") from exc
            out.extend(data[pos:end])
            return bytes(out)
        else:
            # Discard ancillary chunks, including EXIF, time, profiles and text.
            check(kind[0] & 32 and kind not in (b"acTL", b"fcTL", b"fdAT"))
            pos = end
            continue
        out.extend(data[pos:end])
        pos = end
    check(False)


def webp(data):
    check(data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    check(int.from_bytes(data[4:8], "little") == len(data) - 8)
    pos = 12
    chunks = {}
    while pos < len(data):
        check(pos + 8 <= len(data))
        kind, size = struct.unpack_from("<4sI", data, pos)
        end = pos + 8 + size
        check(end + size % 2 <= len(data) and kind not in chunks)
        check(kind in (b"VP8X", b"VP8L", b"VP8 ", b"ALPH", b"EXIF", b"XMP ", b"ICCP"))
        check(size and (size % 2 == 0 or data[end] == 0))
        chunks[kind] = data[pos + 8:end]
        pos = end + size % 2
    check((b"VP8 " in chunks) != (b"VP8L" in chunks))
    if b"VP8 " in chunks:
        frame = chunks[b"VP8 "]
        check(len(frame) > 10 and frame[3:6] == b"\x9d\x01\x2a" and not frame[0] & 1)
        w, h = struct.unpack_from("<HH", frame, 6)
        w, h = w & 16383, h & 16383
    else:
        frame = chunks[b"VP8L"]
        check(len(frame) > 5 and frame[0] == 47 and frame[4] < 32 and b"ALPH" not in chunks)
        bits = int.from_bytes(frame[1:5], "little")
        w, h = 1 + (bits & 16383), 1 + ((bits >> 14) & 16383)
    dimensions(w, h)
    if b"VP8X" in chunks:
        header = chunks[b"VP8X"]
        check(next(iter(chunks)) == b"VP8X" and len(header) == 10)
        check(not header[0] & 0xC3 and header[1:4] == bytes(3))
        check(int.from_bytes(header[4:7], "little") + 1 == w)
        check(int.from_bytes(header[7:10], "little") + 1 == h)
        check(b"ALPH" not in chunks or header[0] & 16)
        chunks[b"VP8X"] = bytes([header[0] & 16]) + header[1:]
    else:
        check(len(chunks) == 1)
    out = bytearray(b"WEBP")
    for kind in (b"VP8X", b"ALPH", b"VP8 ", b"VP8L"):
        if kind in chunks:
            body = chunks[kind]
            out.extend(struct.pack("<4sI", kind, len(body)))
            out.extend(body)
            out.extend(bytes(len(body) % 2))
    return b"RIFF" + struct.pack("<I", len(out)) + out
