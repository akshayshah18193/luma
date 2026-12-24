"""Subtitle files beside a video: Movie.srt, Movie.en.srt, Movie.vtt, Movie.ass or Movie.ssa. Text only; nothing in them
is run, and ASS/SSA styling, positions and drawings are dropped."""
import os
import re

SUBTITLE_EXT = (".srt", ".vtt", ".ass", ".ssa")
SUBTITLE_MAX = 4 << 20
CUE_TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})")
TAGS = re.compile(r"<[^>]{0,200}>|\{\\[^}]{0,200}\}")


ASS_TIME = re.compile(r"^\s*(\d+):(\d{1,2}):(\d{1,2})[.,](\d{1,3})\s*$")
ASS_CODES = re.compile(r"\{[^}]{0,500}\}")


def parse_ass(text):
    """The Dialogue lines of an ASS/SSA [Events] section as plain cues. Comments, styles and drawings are dropped."""
    fields, cues, events = None, [], False
    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("["):
            events = line.lower() == "[events]"
            continue
        if not events:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        if key == "format":
            fields = [f.strip().lower() for f in value.split(",")]
            continue
        if key != "dialogue" or not fields or "text" not in fields:
            continue
        parts = value.split(",", len(fields) - 1)        # Text is last and may hold commas
        if len(parts) != len(fields):
            continue
        row = dict(zip(fields, parts))

        def ms(stamp):
            m = ASS_TIME.match(stamp)
            if not m:
                return None
            h, mi, s, f = m.groups()
            return ((int(h) * 60 + int(mi)) * 60 + int(s)) * 1000 + int(f.ljust(3, "0")[:3])
        start, end = ms(row.get("start", "")), ms(row.get("end", ""))
        if start is None or end is None or end < start:
            continue
        body = row["text"]
        if re.search(r"\{[^}]*\\p[1-9]", body):         # a vector drawing, not words
            continue
        body = ASS_CODES.sub("", body).replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
        body = "\n".join(l.strip() for l in body.split("\n")).strip()
        if body:
            cues.append([start, end, body[:500]])
        if len(cues) >= 20000:
            break
    cues.sort(key=lambda c: c[0])
    return cues


def parse_subtitles(raw):
    """SRT, WebVTT or ASS/SSA bytes to [[start_ms, end_ms, text], ...]. Markup is removed; text stays plain."""
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        return []
    if re.search(r"^\s*\[(script info|events|v4\+? styles)\]", text[:20000], re.I | re.M):
        return parse_ass(text.replace("\r\n", "\n").replace("\r", "\n"))
    cues = []
    for block in re.split(r"\r?\n\s*\r?\n", text.replace("\r\n", "\n")):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        for k, line in enumerate(lines):
            if "-->" in line:
                a, _, b = line.partition("-->")
                ta, tb = CUE_TIME.search(a), CUE_TIME.search(b)
                if not ta or not tb:
                    break

                def ms(m):
                    h, mi, s, f = m.groups()
                    return ((int(h or 0) * 60 + int(mi)) * 60 + int(s)) * 1000 + int(f.ljust(3, "0")[:3])
                body = "\n".join(TAGS.sub("", l).strip() for l in lines[k + 1:]).strip()
                if body:
                    cues.append([ms(ta), ms(tb), body[:500]])
                break
        if len(cues) >= 20000:
            break
    cues.sort(key=lambda c: c[0])
    return cues


def beside(video):
    """Subtitle tracks for the video at Path video. Only files in its own folder are read."""
    try:
        folder = video.parent
        stem = video.stem.casefold()
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    out = []
    for name in names:
        low = name.casefold()
        if not low.endswith(SUBTITLE_EXT) or not (low.startswith(stem + ".")):
            continue
        path = folder / name
        try:
            if path.resolve(strict=True).parent != folder.resolve() or not path.is_file() \
                    or path.stat().st_size > SUBTITLE_MAX:
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        cues = parse_subtitles(raw)
        if cues:
            middle = name[len(video.stem):].strip(".").rpartition(".")[0]
            out.append(dict(label=(middle or "External") + "   ·   " + name.rpartition(".")[2].upper(), cues=cues))
        if len(out) >= 8:
            break
    return out
