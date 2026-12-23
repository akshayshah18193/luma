"""Courses: a folder of lesson videos treated as one course, with sections, an order and a next lesson.

Pure functions over the cards the views already hold. Nothing here reads or changes files.

A course root is found by starting at a folder that directly holds Knowledge & Learning videos and climbing
while the folder's own name looks like a section ("Module 2", "03 Basics", "Week 1"), without leaving its
source folder. So "Study/Python/Module 1" and "Study/Python/Module 2" make the course "Python", while
"Study/Python" and "Study/Rust" stay two courses. The user can override this in library.json `courses`:
  add:   [folder]          Make this a course (also sets its root)
  not:   [folder]          Not a course
  names: {folder: name}    Rename course
  speed: {folder: rate}    Playback speed for its lessons
"""
import os
import re

from classify import natural

LEARNING = "Knowledge & Learning"
SECTION = re.compile(r"^\s*(?:\d|(?:module|chapter|unit|section|part|week|day|lesson|lecture|session|class|topic)s?\b)",
                     re.I)
MIN_LESSONS = 3
RESUME_MIN = 15_000            # ms watched before a lesson counts as started (as in activity.py)


def key(path):
    """Paths compared the way Windows does: case-insensitive, separators normalized."""
    return os.path.normcase(os.path.normpath(path)).rstrip("\\/") if path else ""


def inside(path, root):
    k, r = key(path), key(root)
    return bool(r) and (k == r or k.startswith(r + os.sep))


def find_root(folder, sources, added):
    """The course root for a folder of lessons, or None when it is outside every source folder."""
    best = None
    for a in added:                                   # Make this a course wins, closest first
        if inside(folder, a) and (best is None or len(key(a)) > len(key(best))):
            best = a
    if best:
        return best
    source = max((s for s in sources if inside(folder, s)), key=lambda s: len(key(s)), default=None)
    if source is None:
        return None
    current = folder
    while SECTION.match(os.path.basename(current.rstrip("\\/"))) and key(current) != key(source):
        up = os.path.dirname(current.rstrip("\\/"))
        if not inside(up, source):
            break
        current = up
    return current


def relative(path, root):
    """path below root, with the separator Windows uses ("" for root itself)."""
    return os.path.normpath(path)[len(os.path.normpath(root).rstrip("\\/")):].lstrip("\\/")


def detect(videos, documents, sources, overrides):
    """Courses from video and document cards: a list of dicts, ordered by name.

    id: key of the root; root; name; lessons (cards in course order); sections [{name, lessons}];
    resources (document cards inside the course folder); custom (True when the user made it a course)."""
    overrides = overrides or {}
    added = [p for p in overrides.get("add", []) if p]
    refused = {key(p) for p in overrides.get("not", [])}
    names = {key(p): n for p, n in (overrides.get("names") or {}).items() if n}

    roots = {}
    for folder in {i["folder"] for i in videos if i["label"] == LEARNING}:
        root = find_root(folder, sources, added)
        if root:
            roots.setdefault(key(root), root)
    for a in added:
        roots[key(a)] = a
    kept = {}
    for k in sorted(roots, key=len):                  # outer roots first; a course inside a course joins it
        if k in refused or any(k.startswith(o + os.sep) for o in kept):
            continue
        kept[k] = roots[k]
    if not kept:
        return []

    owner_cache = {}

    def owner(folder):
        hit = owner_cache.get(folder)
        if hit is None:
            k, hit = key(folder), ""
            while k:
                if k in kept:
                    hit = k
                    break
                up = os.path.dirname(k)
                k = "" if up == k else up
            owner_cache[folder] = hit
        return hit

    lessons, resources = {k: [] for k in kept}, {k: [] for k in kept}
    for item in videos:
        if item["label"] != "Movies":
            k = owner(item["folder"])
            if k:
                lessons[k].append(item)
    for item in documents:
        k = owner(item["folder"])
        if k:
            resources[k].append(item)

    added_keys = {key(a) for a in added}
    out = []
    for k, root in kept.items():
        rows = lessons[k]
        if len(rows) < (1 if k in added_keys else MIN_LESSONS):
            continue
        rows.sort(key=lambda i: natural(relative(i["path"], root)))
        sections, by_name = [], {}
        for item in rows:
            name = relative(item["folder"], root).replace(os.sep, " / ")
            if name not in by_name:
                by_name[name] = {"name": name, "lessons": []}
                sections.append(by_name[name])
            by_name[name]["lessons"].append(item)
        out.append({"id": k, "root": root, "name": names.get(k) or os.path.basename(root.rstrip("\\/")) or root,
                    "lessons": rows, "sections": sections,
                    "resources": sorted(resources[k], key=lambda i: natural(relative(i["path"], root))),
                    "custom": k in added_keys})
    out.sort(key=lambda c: natural(c["name"]))
    return out


# ---- progress --------------------------------------------------------------------------------------------

def lesson_state(fid, progress):
    """'done', 'started' or 'new' from {fid: (position, duration, finished, updated)}."""
    row = progress.get(fid)
    if not row:
        return "new"
    position, _, finished, _ = row
    if finished:
        return "done"
    return "started" if position >= RESUME_MIN else "new"


def next_lesson(course, progress):
    """The lesson to continue with: the one in progress, else the first unfinished one after the most
    recently finished, else the first unfinished. None when every lesson is done."""
    lessons = course["lessons"]
    started = [i for i in lessons if lesson_state(i["fid"], progress) == "started"]
    if started:
        return max(started, key=lambda i: progress[i["fid"]][3])
    done = [n for n, i in enumerate(lessons) if lesson_state(i["fid"], progress) == "done"]
    if done:
        last = max(done, key=lambda n: progress[lessons[n]["fid"]][3])
        for item in lessons[last + 1:]:
            if lesson_state(item["fid"], progress) != "done":
                return item
    return next((i for i in lessons if lesson_state(i["fid"], progress) != "done"), None)


def lesson_after(course, fid):
    """The lesson after fid in course order, across sections, or None at the end."""
    lessons = course["lessons"]
    for a, b in zip(lessons, lessons[1:]):
        if a["fid"] == fid:
            return b
    return None


def summary(course, progress):
    """Counts and times for a course card or page. Times are in ms and cover lessons whose length is known."""
    done = total = remaining = known = 0
    for item in course["lessons"]:
        row = progress.get(item["fid"])
        length = item.get("duration") or (row[1] if row else 0)
        state = lesson_state(item["fid"], progress)
        done += state == "done"
        if length:
            known += 1
            total += length
            if state != "done":
                remaining += max(0, length - (row[0] if row and state == "started" else 0))
    count = len(course["lessons"])
    return {"lessons": count, "done": done, "fraction": done / count if count else 0.0,
            "total": total, "remaining": remaining, "timed": known == count}


# ---- folder renames --------------------------------------------------------------------------------------

def folder_moves(pairs, exists=os.path.isdir):
    """{old folder: new folder} from moved files' (old path, new path), for folders that were renamed or
    moved as a whole: the old folder must be gone and the new one present, so moving one file out of a
    folder is not mistaken for renaming the folder."""
    out = {}
    for old, new in pairs:
        a, b = os.path.normpath(old).split(os.sep), os.path.normpath(new).split(os.sep)
        while a and b and a[-1].casefold() == b[-1].casefold():
            a, b = a[:-1], b[:-1]
        if not a or not b:
            continue
        before, after = os.sep.join(a), os.sep.join(b)
        if len(a) == len(os.path.normpath(old).split(os.sep)):
            continue                                  # the file itself was renamed, not a folder
        if key(before) not in {key(k) for k in out} and not exists(before) and exists(after):
            out[before] = after
    return out


def rewrite(path, moves):
    for old, new in moves.items():
        if inside(path, old):
            return os.path.join(new, relative(path, old)) if key(path) != key(old) else new
    return path


# Topics come from course and folder names only; nothing is looked up online.
# library.json `topics` {topic: [keywords]} adds keywords or new topics.
TOPICS = {
    "AI": ["ai", "artificial intelligence", "llm", "llms", "gpt", "chatgpt", "generative ai", "gen ai", "genai",
           "prompt engineering", "langchain", "agents"],
    "Machine learning": ["machine learning", "ml", "deep learning", "neural network", "neural networks", "pytorch",
                         "tensorflow", "keras", "scikit-learn", "data science", "computer vision", "nlp"],
    "Programming": ["programming", "coding", "python", "java", "javascript", "typescript", "rust", "golang", "go",
                    "c++", "cpp", "c#", "kotlin", "swift", "react", "django", "flask", "node.js", "nodejs", "sql",
                    "algorithms", "data structures", "web development"],
    "Cloud": ["cloud", "aws", "azure", "gcp", "google cloud", "kubernetes", "docker", "devops", "terraform"],
    "Game development": ["game development", "game dev", "gamedev", "unity", "unreal", "godot"],
    "Quantum computing": ["quantum", "qiskit"],
    "Finance": ["finance", "investing", "investment", "trading", "stocks", "stock market", "options", "accounting",
                "valuation", "economics", "personal finance"],
    "NSE/BSE": ["nse", "bse", "nifty", "sensex"],
}
_topics = [None, []]


def topic_patterns(extra):
    """[(topic, regex)] from TOPICS plus library.json `topics`, cached per extra table."""
    key = repr(extra or {})
    if _topics[0] != key:
        table = {t: list(words) for t, words in TOPICS.items()}
        for topic, words in (extra or {}).items():
            if isinstance(topic, str) and topic.strip() and isinstance(words, list):
                table.setdefault(topic.strip(), []).extend(w for w in words if isinstance(w, str) and w.strip())
        _topics[0] = key
        _topics[1] = [(topic, re.compile(r"(?<![\w+#])(?:" + "|".join(re.escape(w.strip().casefold()) for w in
                                                                         sorted(words, key=len, reverse=True))
                                         + r")(?![\w+#])"))
                      for topic, words in table.items() if words]
    return _topics[1]


def topics_of(course, extra=None):
    """Topics of a course from its name and the names of its folder and the folder above."""
    parts = re.split(r"[\\/]", course["root"].rstrip("\\/"))[-2:]
    text = " ".join([course["name"]] + parts).casefold().replace("_", " ").replace("-", " ")
    return [topic for topic, pattern in topic_patterns(extra) if pattern.search(text)]


def rewrite_folders(courses, rules, moves):
    """library.json `courses` and `rules` with folder paths following moves; None when nothing changed."""
    if not moves:
        return None
    courses = courses or {}
    new_courses = dict(courses)
    for field in ("add", "not"):
        if field in courses:
            new_courses[field] = [rewrite(p, moves) for p in courses[field]]
    for field in ("names", "speed"):
        if field in courses:
            new_courses[field] = {rewrite(p, moves): v for p, v in courses[field].items()}
    new_rules = {rewrite(p, moves): v for p, v in (rules or {}).items()}
    if new_courses == courses and new_rules == (rules or {}):
        return None
    return new_courses, new_rules
