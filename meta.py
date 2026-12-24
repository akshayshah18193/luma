"""Read-only media details: photo dates and camera from EXIF, song tags and cover art.

Everything here only reads file headers. Parsers treat every byte as untrusted: all
offsets and lengths are bounds-checked and any malformed input simply yields fewer details.
Results are cached in meta.db, which holds only data a rescan can rebuild.
"""
import hashlib
import os
import re
import sqlite3
import struct
import threading
import time
from contextlib import closing

SCHEMA = 3                # 1: photo dates and song tags. 2: video durations. 3: PNG, WebP and HEIF dates.
PHOTO_EXT = {"jpg", "jpeg", "jfif", "tif", "tiff", "dng", "png", "webp", "heic", "heif", "avif"}
NEWER_PHOTO = {"png", "webp", "heic", "heif", "avif"}     # read again once when their row predates schema 3
MAX_EXIF = 256 << 10
TAG_EXT = {"mp3", "flac", "m4a", "aac", "mp4", "ogg", "opus"}
MAX_TAG = 16 << 20        # ignore larger tag blocks
MAX_ART = 12 << 20        # ignore larger embedded pictures
FIELDS = ("taken", "width", "height", "camera", "title", "artist", "album", "albumartist", "track", "disc", "year", "art",
          "duration", "version")
VIDEO_EXT = {"mp4", "m4v", "mov", "mkv", "webm"}    # durations read from headers


# ---------------------------------------------------------------- dates

DATED_NAME = re.compile(r'(?<!\d)(19[89]\d|20\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])'
                        r'(?:[-_ T.]?([01]\d|2[0-3])[-_.]?([0-5]\d)[-_.]?([0-5]\d)?)?(?!\d)')


def parse_exif_time(text):
    try:
        t = time.strptime(text.strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S")
        return valid_time(time.mktime(t))
    except (ValueError, OverflowError):
        return 0.0


def parse_any_time(text):
    """A date written as EXIF ("2023:05:12 10:15:00"), ISO 8601 or RFC 1123 (PNG "Creation Time"). Local time."""
    text = text.strip("\x00 \t\r\n")[:64]
    found = parse_exif_time(text)
    if found:
        return found
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?", text)
    if m:
        y, mo, d, h, mi, s = (int(x) if x else 0 for x in m.groups())
        try:
            return valid_time(time.mktime((y, mo, d, h, mi, s, 0, 0, -1)))
        except (ValueError, OverflowError):
            return 0.0
    try:
        from email.utils import parsedate_to_datetime
        return valid_time(parsedate_to_datetime(text).timestamp())
    except (TypeError, ValueError, IndexError, OverflowError):
        return 0.0


def valid_time(value):
    return value if 315532800 <= value <= time.time() + 86400 else 0.0   # 1980 .. tomorrow


def name_time(name):
    """Dates in names like IMG_20230512_101500.jpg or Screenshot 2023-05-12 101500.png."""
    m = DATED_NAME.search(name)
    if not m:
        return 0.0
    y, mo, d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    try:
        return valid_time(time.mktime((y, mo, d, h, mi, s, 0, 0, -1)))
    except (ValueError, OverflowError):
        return 0.0


# ---------------------------------------------------------------- EXIF

def _tiff(buf, base=0):
    """Parse a TIFF/EXIF block. Returns a dict with taken, width, height, camera."""
    out = {}
    if len(buf) < base + 8:
        return out
    order = buf[base:base + 2]
    if order == b"II":
        e = "<"
    elif order == b"MM":
        e = ">"
    else:
        return out

    def u16(o):
        return struct.unpack_from(e + "H", buf, base + o)[0] if base + o + 2 <= len(buf) else None

    def u32(o):
        return struct.unpack_from(e + "I", buf, base + o)[0] if base + o + 4 <= len(buf) else None

    def entries(ifd):
        count = u16(ifd)
        if count is None or count > 1000:
            return
        for k in range(count):
            at = ifd + 2 + k * 12
            tag, kind, n = u16(at), u16(at + 2), u32(at + 4)
            if tag is None or kind is None or n is None:
                return
            yield tag, kind, n, at + 8

    def text(kind, n, at):
        if kind != 2 or n > 256:
            return ""
        start = at if n <= 4 else u32(at)
        if start is None or base + start + n > len(buf):
            return ""
        return buf[base + start:base + start + n].split(b"\x00")[0].decode("latin-1", "replace").strip()

    def number(kind, at):
        return u16(at) if kind == 3 else u32(at) if kind == 4 else None

    if u16(2) != 42:
        return out
    ifd0 = u32(4)
    if not ifd0:
        return out
    exif_ifd, make, model, stamp = None, "", "", ""
    for tag, kind, n, at in entries(ifd0):
        if tag == 0x010F:
            make = text(kind, n, at)
        elif tag == 0x0110:
            model = text(kind, n, at)
        elif tag == 0x0132:
            stamp = text(kind, n, at)
        elif tag == 0x8769:
            exif_ifd = u32(at)
        elif tag in (0x0100, 0x0101):
            v = number(kind, at)
            if v:
                out["width" if tag == 0x0100 else "height"] = v
    original = ""
    if exif_ifd:
        for tag, kind, n, at in entries(exif_ifd):
            if tag in (0x9003, 0x9004) and not original:
                original = text(kind, n, at)
            elif tag in (0xA002, 0xA003):
                v = number(kind, at)
                if v:
                    out["width" if tag == 0xA002 else "height"] = v
    taken = parse_exif_time(original) or parse_exif_time(stamp)
    if taken:
        out["taken"] = taken
    if model:
        out["camera"] = model if not make or model.lower().startswith(make.lower().split()[0]) else make + " " + model
    return out


def _exif_details(block):
    """EXIF details without its width and height, which a container states more reliably."""
    if block[:6] == b"Exif\x00\x00":
        block = block[6:]
    return {k: v for k, v in _tiff(block).items() if k not in ("width", "height")}


def read_png(f, size):
    """PNG: size from IHDR, the eXIf chunk, or a tEXt/iTXt "Creation Time"."""
    out, created = {}, ""
    at = 8
    for _ in range(4096):                        # IDAT chunks are skipped without reading them
        f.seek(at)
        head = f.read(8)
        if len(head) < 8:
            break
        length, kind = struct.unpack(">I4s", head)
        if length > size - at - 12:
            break
        if kind == b"IHDR" and length >= 8:
            out["width"], out["height"] = struct.unpack(">II", f.read(8))
        elif kind == b"eXIf" and length <= MAX_EXIF:
            out.update(_exif_details(f.read(length)))
        elif kind in (b"tEXt", b"iTXt") and length <= 4096 and not created:
            data = f.read(length)
            key, _, rest = data.partition(b"\x00")
            if key == b"Creation Time":
                if kind == b"iTXt":                  # compression flag, method, language, translated keyword
                    if rest[:1] != b"\x00":
                        rest = b""
                    else:
                        rest = rest[2:].split(b"\x00", 2)[-1]
                created = rest.decode("utf-8" if kind == b"iTXt" else "latin-1", "replace")
        elif kind == b"IEND":
            break
        at += 12 + length
    if "taken" not in out and created:
        taken = parse_any_time(created)
        if taken:
            out["taken"] = taken
    return out


def read_webp(f, size):
    """WebP: canvas size from VP8X, dates from the EXIF chunk."""
    out = {}
    head = f.read(12)
    if head[:4] != b"RIFF" or head[8:12] != b"WEBP":
        return out
    at = 12
    for _ in range(64):
        f.seek(at)
        chunk = f.read(8)
        if len(chunk) < 8:
            break
        kind, length = chunk[:4], struct.unpack("<I", chunk[4:])[0]
        if length > size - at - 8:
            break
        if kind == b"VP8X" and length >= 10:
            data = f.read(10)
            out["width"] = int.from_bytes(data[4:7], "little") + 1
            out["height"] = int.from_bytes(data[7:10], "little") + 1
        elif kind == b"EXIF" and length <= MAX_EXIF:
            out.update(_exif_details(f.read(length)))
        at += 8 + length + (length & 1)
    return out


def _boxes(data, start=0, end=None):
    """(type, payload start, payload end) for ISO BMFF boxes inside data[start:end]."""
    end = len(data) if end is None else end
    at, count = start, 0
    while at + 8 <= end and count < 256:
        size, kind = struct.unpack_from(">I4s", data, at)
        header = 8
        if size == 1:
            if at + 16 > end:
                return
            size, header = struct.unpack_from(">Q", data, at + 8)[0], 16
        elif size == 0:
            size = end - at
        if size < header or at + size > end:
            return
        yield kind, at + header, at + size
        at += size
        count += 1


def read_heif(f, size):
    """HEIC, HEIF and AVIF: the Exif item found through the meta box's iinf and iloc. Boxes only."""
    out = {}
    meta = None
    at = 0
    for _ in range(32):                          # top-level boxes; mdat is skipped, never read
        f.seek(at)
        head = f.read(16)
        if len(head) < 8:
            break
        box, kind = struct.unpack(">I4s", head[:8])
        header = 8
        if box == 1 and len(head) == 16:
            box, header = struct.unpack(">Q", head[8:16])[0], 16
        elif box == 0:
            box = size - at
        if box < header or at + box > size:
            break
        if kind == b"meta":
            if box > 1 << 20:
                return out
            f.seek(at + header)
            meta = f.read(box - header)
            break
        at += box
    if not meta or len(meta) < 4:
        return out
    exif_ids, locations, sizes = set(), {}, []
    for kind, a, b in _boxes(meta, 4):           # meta is a full box: 4 bytes of version and flags
        if kind == b"iinf" and b - a >= 6:
            version = meta[a]
            first = a + (6 if version == 0 else 8)
            for ikind, ia, ib in _boxes(meta, first, b):
                if ikind != b"infe" or ib - ia < 12:
                    continue
                v = meta[ia]
                if v < 2:
                    continue
                if v == 2:
                    item, kind_at = struct.unpack_from(">H", meta, ia + 4)[0], ia + 8
                else:
                    item, kind_at = struct.unpack_from(">I", meta, ia + 4)[0], ia + 10
                if kind_at + 4 <= ib and meta[kind_at:kind_at + 4] == b"Exif":
                    exif_ids.add(item)
        elif kind == b"iloc" and b - a >= 8:
            locations = _iloc(meta, a, b)
        elif kind == b"iprp":
            for pkind, pa, pb in _boxes(meta, a, b):
                if pkind == b"ipco":
                    for ckind, ca, cb in _boxes(meta, pa, pb):
                        if ckind == b"ispe" and cb - ca >= 12:
                            sizes.append(struct.unpack_from(">II", meta, ca + 4))
    if sizes:
        out["width"], out["height"] = max(sizes, key=lambda s: s[0] * s[1])
    for item in sorted(exif_ids):
        place = locations.get(item)
        if not place:
            continue
        offset, length = place
        if length < 8 or length > MAX_EXIF or offset + length > size:
            continue
        f.seek(offset)
        data = f.read(length)
        skip = struct.unpack(">I", data[:4])[0] + 4      # the Exif item starts with an offset to its TIFF header
        if skip < len(data):
            out.update(_exif_details(data[skip:]))
            break
    return out


def _iloc(data, a, b):
    """{item id: (file offset, length)} for items stored in the file itself, from an iloc box."""
    version = data[a]
    at = a + 4
    sizes1, sizes2 = data[at], data[at + 1]
    offset_size, length_size, base_size = sizes1 >> 4, sizes1 & 15, sizes2 >> 4
    index_size = sizes2 & 15 if version in (1, 2) else 0
    at += 2

    def number(n):
        nonlocal at
        if n not in (0, 4, 8) or at + n > b:
            raise ValueError("iloc")
        value = int.from_bytes(data[at:at + n], "big") if n else 0
        at += n
        return value
    out = {}
    try:
        if version < 2:
            if at + 2 > b:
                return out
            count = struct.unpack_from(">H", data, at)[0]
            at += 2
        else:
            count = number(4)
        for _ in range(min(count, 4096)):
            if version < 2:
                if at + 2 > b:
                    break
                item = struct.unpack_from(">H", data, at)[0]
                at += 2
            else:
                item = number(4)
            method = 0
            if version in (1, 2):
                if at + 2 > b:
                    break
                method = struct.unpack_from(">H", data, at)[0] & 15
                at += 2
            at += 2                                          # data reference index
            base = number(base_size)
            if at + 2 > b:
                break
            extents = struct.unpack_from(">H", data, at)[0]
            at += 2
            first = None
            for _ in range(min(extents, 64)):
                if index_size:
                    number(index_size)
                offset = number(offset_size)
                length = number(length_size)
                if first is None:
                    first = (base + offset, length)
            if method == 0 and first and extents == 1:
                out[item] = first
    except (ValueError, struct.error):
        pass
    return out


def read_photo(f, size=1 << 62):
    head = f.read(12)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return read_png(f, size)
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        f.seek(0)
        return read_webp(f, size)
    if head[4:8] == b"ftyp":
        return read_heif(f, size)
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        f.seek(0)
        return _tiff(f.read(256 << 10))
    if head[:2] != b"\xff\xd8":
        return {}
    f.seek(2)
    out = {}
    for _ in range(64):                      # markers before the image data
        marker = f.read(4)
        if len(marker) < 4 or marker[0] != 0xFF:
            break
        kind, length = marker[1], struct.unpack(">H", marker[2:])[0]
        if length < 2:
            break
        if kind == 0xE1 and "taken" not in out:
            block = f.read(length - 2)
            if block[:6] == b"Exif\x00\x00":
                found = _tiff(block, 6)
                out = {**found, **{k: v for k, v in out.items() if k in ("width", "height")}}
            continue
        if kind in (0xC0, 0xC1, 0xC2) and length >= 7:
            sof = f.read(5)
            if len(sof) == 5:
                out["height"], out["width"] = struct.unpack(">HH", sof[1:5])
            break
        if kind == 0xDA:
            break
        f.seek(length - 2, 1)
    return out


# ---------------------------------------------------------------- audio tags

def _text(data, enc):
    try:
        if enc == 0:
            s = data.decode("latin-1")
        elif enc == 1:
            s = data.decode("utf-16")
        elif enc == 2:
            s = data.decode("utf-16-be")
        else:
            s = data.decode("utf-8", "replace")
    except UnicodeDecodeError:
        s = data.decode("latin-1", "replace")
    return s.replace("\ufeff", "").split("\x00")[0].strip()


def _number(text):
    m = re.match(r"\s*(\d{1,4})", text or "")
    return int(m.group(1)) if m else 0


def _deunsync(b):
    return b.replace(b"\xff\x00", b"\xff")


ID3_NAMES = {"TIT2": "title", "TT2": "title", "TPE1": "artist", "TP1": "artist", "TPE2": "albumartist",
             "TP2": "albumartist", "TALB": "album", "TAL": "album", "TRCK": "track", "TRK": "track",
             "TPOS": "disc", "TPA": "disc", "TYER": "year", "TYE": "year", "TDRC": "year", "TDOR": "year"}


def read_id3(f, size, want_art):
    out, art = {}, None
    head = f.read(10)
    if len(head) == 10 and head[:3] == b"ID3" and head[3] in (2, 3, 4):
        major, flags = head[3], head[5]
        length = (head[6] << 21) | (head[7] << 14) | (head[8] << 7) | head[9]
        if 0 < length <= MAX_TAG:
            body = f.read(length) if (flags & 0x80 or flags & 0x40) else None
            if body is not None:                      # rare: read whole tag
                if flags & 0x80 and major < 4:
                    body = _deunsync(body)
                start = 0
                if flags & 0x40 and len(body) >= 4:
                    ext = struct.unpack(">I", body[:4])[0]
                    start = ext + 4 if major == 3 else ((body[0] << 21) | (body[1] << 14) | (body[2] << 7) | body[3])
                frames = _frames_from_bytes(body, start, major)
            else:
                frames = _frames_from_file(f, 10, 10 + length, major)
            picture = None
            for name, data in frames:
                if callable(data):
                    if picture is None:
                        picture = data
                    continue
                key = ID3_NAMES.get(name)
                if key and data and key not in out:
                    out[key] = _text(data[1:], data[0])
            if picture is not None and want_art(out):
                art = _apic(picture(), fid_is_v22=major == 2)
    if not out.get("title") and size >= 128:
        f.seek(size - 128)
        tail = f.read(128)
        if tail[:3] == b"TAG":
            def field(a, b):
                return tail[a:b].split(b"\x00")[0].decode("latin-1").strip()
            out.setdefault("title", field(3, 33))
            out.setdefault("artist", field(33, 63))
            out.setdefault("album", field(63, 93))
            out.setdefault("year", field(93, 97))
            if tail[125] == 0 and tail[126]:
                out.setdefault("track", str(tail[126]))
    return out, art


def _frames_from_bytes(body, at, major):
    while at + (6 if major == 2 else 10) <= len(body):
        if major == 2:
            fid = body[at:at + 3]
            size = int.from_bytes(body[at + 3:at + 6], "big")
            at += 6
            fflags = 0
        else:
            fid = body[at:at + 4]
            raw = body[at + 4:at + 8]
            size = ((raw[0] << 21) | (raw[1] << 14) | (raw[2] << 7) | raw[3]) if major == 4 else struct.unpack(">I", raw)[0]
            fflags = struct.unpack(">H", body[at + 8:at + 10])[0]
            at += 10
        if not fid.strip(b"\x00") or size <= 0 or at + size > len(body):
            return
        data = body[at:at + size]
        at += size
        name = fid.decode("latin-1")
        data = _frame_data(data, fflags, major)
        if name in ("APIC", "PIC"):
            yield name, (lambda d=data: d)
        elif name[0] == "T":
            yield name, data


def _frames_from_file(f, at, end, major):
    """Walk frames by seeking, reading only text frames. Pictures are read later, on demand."""
    header = 6 if major == 2 else 10
    while at + header <= end:
        f.seek(at)
        h = f.read(header)
        if len(h) < header:
            return
        if major == 2:
            fid, size, fflags = h[:3], int.from_bytes(h[3:6], "big"), 0
        else:
            fid = h[:4]
            size = ((h[4] << 21) | (h[5] << 14) | (h[6] << 7) | h[7]) if major == 4 else struct.unpack(">I", h[4:8])[0]
            fflags = struct.unpack(">H", h[8:10])[0]
        if not fid.strip(b"\x00") or size <= 0 or at + header + size > end:
            return
        name = fid.decode("latin-1")
        start = at + header
        at = start + size
        if name in ("APIC", "PIC"):
            if size <= MAX_ART:
                def picture(start=start, size=size, fflags=fflags):
                    f.seek(start)
                    return _frame_data(f.read(size), fflags, major)
                yield name, picture
        elif name[0] == "T" and size <= 4096:
            f.seek(start)
            yield name, _frame_data(f.read(size), fflags, major)


def _frame_data(data, fflags, major):
    if major == 4:
        if fflags & 0x0001 and len(data) >= 4:   # data length indicator
            data = data[4:]
        if fflags & 0x0002:
            data = _deunsync(data)
    return data


def _apic(data, fid_is_v22=False):
    if not data or len(data) < 4:
        return None
    enc = data[0]
    if fid_is_v22:
        at = 5                                  # encoding, 3-byte format, picture type
    else:
        end = data.find(b"\x00", 1)
        if end < 0:
            return None
        at = end + 2                            # mime, terminator, picture type
    # description, terminated by one or two zero bytes depending on encoding
    if enc in (1, 2):
        while at + 1 < len(data) and data[at:at + 2] != b"\x00\x00":
            at += 2
        at += 2
    else:
        end = data.find(b"\x00", at)
        at = end + 1 if end >= 0 else len(data)
    return data[at:] or None


def _vorbis_comments(block):
    out = {}
    try:
        at = 4 + struct.unpack_from("<I", block, 0)[0]
        count = struct.unpack_from("<I", block, at)[0]
        at += 4
        for _ in range(min(count, 500)):
            n = struct.unpack_from("<I", block, at)[0]
            at += 4
            if at + n > len(block):
                break
            key, _, value = block[at:at + n].decode("utf-8", "replace").partition("=")
            at += n
            key = key.upper()
            name = {"TITLE": "title", "ARTIST": "artist", "ALBUM": "album", "ALBUMARTIST": "albumartist",
                    "ALBUM ARTIST": "albumartist", "TRACKNUMBER": "track", "DISCNUMBER": "disc",
                    "DATE": "year", "YEAR": "year"}.get(key)
            if name and value.strip() and name not in out:
                out[name] = value.strip()
    except struct.error:
        pass
    return out


def _flac_picture(b):
    try:
        at = 4
        n = struct.unpack_from(">I", b, at)[0]
        at += 4 + n
        n = struct.unpack_from(">I", b, at)[0]
        at += 4 + n + 16
        n = struct.unpack_from(">I", b, at)[0]
        return b[at + 4:at + 4 + n] or None
    except struct.error:
        return None


def read_flac(f, want_art):
    out, picture = {}, None
    if f.read(4) != b"fLaC":
        return out, None
    for _ in range(128):
        h = f.read(4)
        if len(h) < 4:
            break
        last, kind, n = h[0] & 0x80, h[0] & 0x7F, int.from_bytes(h[1:], "big")
        if kind == 4 and n <= MAX_TAG:
            out = _vorbis_comments(f.read(n))
        elif kind == 6 and picture is None and n <= MAX_ART:
            picture = (f.tell(), n)
            f.seek(n, 1)
        else:
            f.seek(n, 1)
        if last:
            break
    art = None
    if picture and want_art(out):
        f.seek(picture[0])
        art = _flac_picture(f.read(picture[1]))
    return out, art


MP4_NAMES = {b"\xa9nam": "title", b"\xa9ART": "artist", b"aART": "albumartist", b"\xa9alb": "album",
             b"\xa9day": "year", b"trkn": "track", b"disk": "disc"}


def _atoms(f, start, end):
    at = start
    while at + 8 <= end:
        f.seek(at)
        h = f.read(8)
        if len(h) < 8:
            return
        size, kind = struct.unpack(">I", h[:4])[0], h[4:]
        head = 8
        if size == 1:
            big = f.read(8)
            if len(big) < 8:
                return
            size, head = struct.unpack(">Q", big)[0], 16
        elif size == 0:
            size = end - at
        if size < head or at + size > end:
            return
        yield kind, at + head, at + size
        at += size


def read_mp4(f, size, want_art):
    out, picture = {}, None
    path = (b"moov", b"udta", b"meta", b"ilst")
    start, end = 0, size
    for name in path:
        hit = next(((s, e) for k, s, e in _atoms(f, start, end) if k == name), None)
        if not hit:
            return out, None
        start, end = hit
        if name == b"meta":
            start += 4                                   # full box version and flags
    for kind, s, e in list(_atoms(f, start, end)):
        key = MP4_NAMES.get(kind)
        if not key and kind != b"covr":
            continue
        for dkind, ds, de in list(_atoms(f, s, e)):
            if dkind != b"data" or de - ds < 8:
                continue
            if kind == b"covr":
                if picture is None and de - ds - 8 <= MAX_ART:
                    picture = (ds + 8, de - ds - 8)
            elif de - ds - 8 <= 4096:
                f.seek(ds + 8)
                payload = f.read(de - ds - 8)
                if key in ("track", "disc"):
                    if len(payload) >= 4:
                        out[key] = str(struct.unpack(">H", payload[2:4])[0])
                else:
                    out[key] = payload.decode("utf-8", "replace").strip()
            break
    art = None
    if picture and want_art(out):
        f.seek(picture[0])
        art = f.read(picture[1])
    return out, art


def mp4_duration(f, size):
    """Milliseconds from the movie header box (moov/mvhd), which may sit before or after the media data."""
    moov = next(((s, e) for k, s, e in _atoms(f, 0, size) if k == b"moov"), None)
    if not moov:
        return 0
    mvhd = next(((s, e) for k, s, e in _atoms(f, *moov) if k == b"mvhd"), None)
    if not mvhd:
        return 0
    f.seek(mvhd[0])
    head = f.read(32)
    if len(head) < 20:
        return 0
    if head[0] == 1:
        if len(head) < 32:
            return 0
        scale, length = struct.unpack(">IQ", head[20:32])
    else:
        scale, length = struct.unpack(">II", head[12:20])
    if not scale or length in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
        return 0
    return int(length * 1000 / scale)


EBML_SEGMENT, EBML_INFO, EBML_CLUSTER = 0x18538067, 0x1549A966, 0x1F43B675
EBML_SCALE, EBML_DURATION = 0x2AD7B1, 0x4489


def _vint(data, at, keep_marker):
    """An EBML variable-length integer at data[at]: (value, next position), or (None, at) if malformed."""
    if at >= len(data) or data[at] == 0:
        return None, at
    first = data[at]
    length = 8 - first.bit_length() + 1
    if at + length > len(data):
        return None, at
    value = first if keep_marker else first & ((1 << (8 - length)) - 1)
    for b in data[at + 1:at + length]:
        value = (value << 8) | b
    unknown = not keep_marker and value == (1 << (7 * length)) - 1
    return (-1 if unknown else value), at + length


def mkv_duration(f):
    """Milliseconds from the Segment's Info element, read from the first megabyte only."""
    data = f.read(1 << 20)
    at = 0
    while at < len(data):                       # top level: EBML header, then the Segment
        eid, at = _vint(data, at, True)
        size, at = _vint(data, at, False)
        if eid is None or size is None:
            return 0
        if eid == EBML_SEGMENT:
            break
        if size < 0:
            return 0
        at += size
    else:
        return 0
    scale, duration = 1_000_000, None
    while at < len(data):                       # Segment children until Info is read or a Cluster begins
        eid, at = _vint(data, at, True)
        size, at = _vint(data, at, False)
        if eid is None or size is None or eid == EBML_CLUSTER:
            break
        if eid == EBML_INFO and size > 0:
            end = min(at + size, len(data))
            while at < end:
                cid, at = _vint(data, at, True)
                csize, at = _vint(data, at, False)
                if cid is None or csize is None or csize < 0:
                    break
                body = data[at:at + csize]
                if cid == EBML_SCALE and 0 < csize <= 8:
                    scale = int.from_bytes(body, "big") or scale
                elif cid == EBML_DURATION and csize in (4, 8):
                    duration = struct.unpack(">f" if csize == 4 else ">d", body)[0]
                at += csize
            break
        if size < 0:
            break
        at += size
    if not duration or duration != duration or duration <= 0:
        return 0
    return int(duration * scale / 1_000_000)


def read_ogg(f):
    """Comments live in the second packet of the first logical stream."""
    data = f.read(512 << 10)
    packets, current, at = [], b"", 0
    while at + 27 <= len(data) and len(packets) < 2:
        if data[at:at + 4] != b"OggS":
            break
        segments = data[at + 26]
        table = data[at + 27:at + 27 + segments]
        at += 27 + segments
        for lace in table:
            current += data[at:at + lace]
            at += lace
            if lace < 255:
                packets.append(current)
                current = b""
                if len(packets) == 2:
                    break
    if len(packets) < 2:
        return {}
    p = packets[1]
    if p[:7] == b"\x03vorbis":
        return _vorbis_comments(p[7:])
    if p[:8] == b"OpusTags":
        return _vorbis_comments(p[8:])
    return {}


def name_tags(title):
    """Fallback for untagged files named "Artist - Title.mp3"."""
    stem = title.rpartition(".")[0] or title
    stem = re.sub(r"^\d{1,3}[ ._-]+", "", stem)          # leading track number
    if " - " in stem:
        artist, _, name = stem.partition(" - ")
        return {"artist": artist.strip(), "title": name.strip()}
    return {"title": stem.strip()}


def album_key(album, albumartist, folder):
    return (album.casefold() + "\x1f" + (albumartist.casefold() if albumartist else folder.casefold()))


def read(path, ext, size, want_art=lambda tags: True):
    """Return (details, cover bytes or None) for one file.

    want_art(tags) is asked after the tags are known, so cover art is only read when needed."""
    out = {}
    art = None
    try:
        with open(path, "rb") as f:
            if ext in PHOTO_EXT:
                out = read_photo(f, size)
            elif ext == "mp3" or ext == "aac":
                out, art = read_id3(f, size, want_art)
            elif ext == "flac":
                out, art = read_flac(f, want_art)
            elif ext in ("m4a", "mp4"):
                out, art = read_mp4(f, size, want_art)
            if ext in ("mp4", "m4v", "mov"):
                out["duration"] = mp4_duration(f, size)
            elif ext in ("mkv", "webm"):
                f.seek(0)
                out["duration"] = mkv_duration(f)
            elif ext in ("ogg", "opus"):
                out = read_ogg(f)
    except (OSError, ValueError, struct.error, IndexError, OverflowError, MemoryError):
        pass
    if "duration" in out and not (0 < out["duration"] < 1000 * 3600 * 100):
        out["duration"] = 0                     # nothing sensible: playback will tell
    for key in ("track", "disc", "year"):
        if key in out:
            out[key] = _number(str(out[key]))
    for key in ("title", "artist", "album", "albumartist", "camera"):
        if key in out:
            out[key] = str(out[key])[:300]
    return out, art


# ---------------------------------------------------------------- cache

class Meta:
    """meta.db holds derived details keyed by file id, size and modified time."""

    def __init__(self, path):
        self.path = path
        self.db = None
        try:
            self.db = self._open()
        except sqlite3.DatabaseError:
            try:
                os.replace(path, f"{path}.damaged-{int(time.time())}")
                self.db = self._open()
            except (OSError, sqlite3.DatabaseError):
                self.db = None
        except RuntimeError:          # newer schema: leave it alone
            self.db = None

    def _open(self):
        db = sqlite3.connect(self.path, check_same_thread=False)
        version = db.execute("pragma user_version").fetchone()[0]
        if version > SCHEMA:
            db.close()
            raise RuntimeError("newer meta.db")
        if 0 < version < SCHEMA:                 # new columns; older rows keep their tags
            columns = {row[1] for row in db.execute("pragma table_info(meta)")}
            if "duration" not in columns:
                db.execute("alter table meta add column duration integer")
            if "version" not in columns:
                db.execute("alter table meta add column version integer")
        db.execute("create table if not exists meta(fid text primary key, size integer, modified real, "
                   + ", ".join(f"{k} {'real' if k == 'taken' else 'integer' if k in ('width', 'height', 'track', 'disc', 'year', 'duration', 'version') else 'text'}" for k in FIELDS)
                   + ") without rowid")
        db.execute(f"pragma user_version={SCHEMA}")
        db.commit()
        return db

    def load(self):
        if not self.db:
            return {}
        rows = self.db.execute(f"select fid, size, modified, {', '.join(FIELDS)} from meta").fetchall()
        return {r[0]: dict(zip(("size", "modified") + FIELDS, r[1:])) for r in rows}

    def save(self, batch):
        if not self.db or not batch:
            return
        names = ("fid", "size", "modified") + FIELDS
        with self.db:
            self.db.executemany(f"insert or replace into meta({', '.join(names)}) values ({', '.join('?' * len(names))})",
                                [tuple(SCHEMA if k == "version" else d.get(k) for k in names) for d in batch])

    def rekey(self, moved):
        """Details follow files that moved, {old fid: new fid}, so their tags are not read again."""
        if not self.db or not moved:
            return
        try:
            with self.db:
                self.db.executemany("update or replace meta set fid=? where fid=?",
                                    [("~" + new, old) for old, new in moved.items()])
                self.db.execute("update or replace meta set fid=substr(fid, 2) where fid like '~%'")
        except sqlite3.Error:
            pass

    def forget(self, fids):
        if self.db and fids:
            with self.db:
                self.db.executemany("delete from meta where fid=?", [(f,) for f in fids])

    def close(self):
        if self.db:
            self.db.close()
            self.db = None


class Reader:
    """One background thread reads details for files that have none or are stale."""

    def __init__(self, covers_dir, deliver):
        self.covers = covers_dir
        self.deliver = deliver          # called from the worker thread with a list of dicts
        self.stop = threading.Event()
        self.thread = None
        self.total = 0
        self.done = 0
        self.lock = threading.Lock()

    @property
    def busy(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self, jobs, has_art, resolve):
        """jobs: list of (fid, ext, size, modified, folder, title). resolve(fid) returns a checked path."""
        if self.busy or not jobs:
            return
        self.stop.clear()
        self.total, self.done = len(jobs), 0
        self.thread = threading.Thread(target=self._run, args=(jobs, set(has_art), resolve), daemon=True)
        self.thread.start()

    def cover_path(self, key):
        return self.covers / (hashlib.sha1(key.encode("utf-8", "surrogatepass")).hexdigest()[:20] + ".jpg")

    def _run(self, jobs, has_art, resolve):
        from PySide6.QtGui import QImage
        from PySide6.QtCore import Qt
        batch, last = [], time.monotonic()
        for fid, ext, size, modified, folder, title in jobs:
            if self.stop.is_set():
                break
            try:
                path = resolve(fid)
            except (KeyError, OSError, ValueError, RuntimeError):
                path = None
            def key_for(tags, folder=folder):
                return album_key(tags.get("album") or os.path.basename(folder), tags.get("albumartist", ""), folder)

            found, art = read(path, ext, size, lambda tags: key_for(tags) not in has_art) if path else ({}, None)
            record = dict(fid=fid, size=size, modified=modified, version=SCHEMA, **found)
            if ext in PHOTO_EXT or ext in ("png", "webp", "heic", "heif", "gif", "bmp"):
                record["taken"] = found.get("taken") or name_time(title) or 0.0
            if ext in TAG_EXT or ext in ("wav", "wma", "aiff"):
                key = key_for(found)
                if key in has_art:
                    record["art"] = self.cover_path(key).name
                elif art:
                    image = QImage.fromData(art)
                    if not image.isNull():
                        try:
                            self.covers.mkdir(exist_ok=True)
                            target = self.cover_path(key)
                            small = image.scaled(512, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                            if small.save(str(target), "JPG", 86):
                                has_art.add(key)
                                record["art"] = target.name
                        except OSError:
                            pass
            batch.append(record)
            with self.lock:
                self.done += 1
            if self.done % 16 == 0:
                time.sleep(0.002)          # yield so the interface stays smooth while reading
            if len(batch) >= 400 or time.monotonic() - last > 0.6:
                self.deliver(batch)
                batch, last = [], time.monotonic()
        if batch:
            self.deliver(batch)
        self.deliver(None)              # finished

    def shutdown(self):
        self.stop.set()
        if self.thread:
            self.thread.join(3)
