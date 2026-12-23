"""Recognize files that were moved or renamed, so favorites, progress, labels and playlists follow them.

A file id is a hash of the path, so a moved file looks like one removal plus one addition. Pairs are matched
only when the evidence is unambiguous; a file that cannot be matched simply starts fresh, as before.
Nothing here touches the disk."""
import os


def _sig(record):
    """Size, modified time and extension. Moving or renaming a file on Windows keeps all three."""
    return record[3], record[4], record[2]


def match(previous, found, removed, added, hints=()):
    """Pairs {old fid: new fid}.

    previous and found map fids to index records ([path, category, ext, size, modified, ...]) before and after.
    removed and added are the fids that disappeared and appeared. hints are (old path, new path) renames that
    Windows reported for a file or folder; they settle cases that the other rules would find ambiguous."""
    if not removed or not added:
        return {}
    left = {f: previous[f] for f in removed}
    right = {f: found[f] for f in added}
    out = {}
    # 1. Renames reported by Windows: everything under the old name moved under the new one.
    if hints:
        prefixes = [(os.path.normcase(o), os.path.normcase(n)) for o, n in hints]
        by_path = {os.path.normcase(r[0]): f for f, r in right.items()}
        for f, record in left.items():
            key = os.path.normcase(record[0])
            for old, new in prefixes:
                if key == old or key.startswith(old + os.sep):
                    g = by_path.get(new + key[len(old):])
                    if g and _sig(right[g]) == _sig(record):
                        out[f] = g
                        break
    # 2. Same name in another folder (moved), then same folder with another name (renamed).
    #    Each pairing must be the only candidate on both sides.
    for key in (lambda r: (_sig(r), os.path.basename(r[0]).casefold()),
                lambda r: (_sig(r), os.path.normcase(os.path.dirname(r[0])))):
        taken = set(out.values())
        lefts, rights = {}, {}
        for f, record in left.items():
            if f not in out:
                lefts.setdefault(key(record), []).append(f)
        for f, record in right.items():
            if f not in taken:
                rights.setdefault(key(record), []).append(f)
        for k, olds in lefts.items():
            news = rights.get(k)
            if len(olds) == 1 and news and len(news) == 1:
                out[olds[0]] = news[0]
    return out


def compose(pending, new):
    """Add new moves {old: (new fid, old path)} to pending ones, following chains such as A to B to C.

    Every step is kept, because user data may sit at any id along the way."""
    for old, (target, path) in list(pending.items()):
        if target in new:
            pending[old] = (new[target][0], path)
    for old, value in new.items():
        pending[old] = value
    for old in [o for o, (target, _) in pending.items() if o == target]:
        del pending[old]
    return pending
