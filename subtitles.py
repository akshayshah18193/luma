"""Subtitle files beside a video: Movie.srt, Movie.en.srt or Movie.vtt. Text only; nothing in them is run."""
import os
import re

SUBTITLE_EXT = (".srt", ".vtt")
SUBTITLE_MAX = 4 << 20
CUE_TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})")
TAGS = re.compile(r"<[^>]{0,200}>|\{\\[^}]{0,200}\}")


def parse_subtitles(raw):
    """SRT or WebVTT bytes to [[start_ms, end_ms, text], ...]. Markup is removed; text stays plain."""
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        return []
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
