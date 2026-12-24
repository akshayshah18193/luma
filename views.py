"""Read-only views over the library: sorted sections, queries, music groups, Home rows and the photo timeline.

Views is a mixin for Library. It reads self.pools, self.by_id, self.activity and friends, and never writes
user data."""
import os
import time
from operator import itemgetter

from PySide6.QtCore import Slot, QUrl, QAbstractListModel, QModelIndex, Qt, QByteArray

import app
import courses as course_rules
import textindex
from classify import natural

FAVORITES = ":favorites"
ALBUM = ":album:"
ARTIST = ":artist:"
COURSE = ":course:"
TIMELINE_KIND, TIMELINE_TITLE, TIMELINE_SUB, TIMELINE_ITEMS, TIMELINE_YEAR = range(Qt.UserRole + 1, Qt.UserRole + 6)


class Timeline(QAbstractListModel):
    """Month headers and rows of photos. Rows are built only when a view asks for them,
    so a library of 100,000 photos costs one pass to group and nothing per hidden row."""

    def __init__(self):
        super().__init__()
        self.rows = []          # (kind, title, subtitle, start, end, year)
        self.items = []
        self.years = []

    def roleNames(self):
        return {TIMELINE_KIND: QByteArray(b"kind"), TIMELINE_TITLE: QByteArray(b"title"),
                TIMELINE_SUB: QByteArray(b"sub"), TIMELINE_ITEMS: QByteArray(b"items"),
                TIMELINE_YEAR: QByteArray(b"year")}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role):
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        kind, title, sub, start, end, year = self.rows[index.row()]
        if role == TIMELINE_KIND:
            return kind
        if role == TIMELINE_TITLE:
            return title
        if role == TIMELINE_SUB:
            return sub
        if role == TIMELINE_YEAR:
            return year
        if role == TIMELINE_ITEMS:
            return [dict(fid=i["fid"], n=start + k, title=i["title"]) for k, i in enumerate(self.items[start:end])]
        return None

    def build(self, items, columns):
        columns = max(1, columns)
        rows, years = [], []
        month, start = None, 0

        def flush(end):
            if month is None:
                return
            count = end - start
            rows.append(("month", time.strftime("%B %Y", time.localtime(items[start]["taken"])),
                         f"{count} photo{'s' if count != 1 else ''}", start, start, month[0]))
            for a in range(start, end, columns):
                rows.append(("row", "", "", a, min(end, a + columns), month[0]))

        for n, item in enumerate(items):
            t = time.localtime(item["taken"])
            key = (t.tm_year, t.tm_mon)
            if key != month:
                flush(n)
                if not years or years[-1]["year"] != t.tm_year:
                    years.append(dict(year=t.tm_year, row=len(rows)))
                month, start = key, n
        flush(len(items))
        self.beginResetModel()
        self.rows, self.items, self.years = rows, items, years
        self.endResetModel()


def clock(ms):
    """12:34 or 1:02:03."""
    s = int(ms) // 1000
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class Views:
    @Slot(str, result=QUrl)
    def cover(self, folder):
        return self.source(self.art[folder]) if folder in self.art else QUrl()

    @Slot(str, result="QVariantList")
    def foldersFor(self, section):
        return self.folders[section]

    def natural(self, text):
        key = self.nat.get(text)
        if key is None:
            key = self.nat[text] = natural(text)
        return key

    def ordered(self, section, order):
        """Each section is sorted once per order and reused until the index or labels change."""
        rows = self.sorted.get((section, order))
        if rows is None:
            pool, nat = self.pools[section], self.natural
            if order in (2, 7):
                rows = sorted(pool, key=lambda i: nat(i["title"]), reverse=order == 7)
            elif order == 5:
                rows = sorted(pool, key=lambda i: (nat(i["folder"]), nat(i["title"])))
            elif order == 6:
                rows = sorted(pool, key=lambda i: (nat(i["label"]), nat(i["title"])))
            elif order == 9:
                rows = sorted(pool, key=itemgetter("indexed", "modified"), reverse=True)
            else:
                # Photos sort by the date they were taken. For other files that is the modified date.
                field = {0: "taken", 1: "taken", 3: "size", 4: "ext", 8: "size"}[order]
                rows = sorted(pool, key=itemgetter(field), reverse=order in (0, 3))
            self.sorted[(section, order)] = rows
        return rows

    def decorate(self, rows, progress=None):
        """Copies with per-viewer state. Every row has the same keys for QML models, including where and
        snippet, which are filled for documents that matched a search by their contents."""
        progress = self.activity.progress() if progress is None else progress
        favs, inside, bad = self.favs, getattr(self, "inside", {}), getattr(self, "unplayable", ())
        out = []
        for i in rows:
            hit = inside.get(i["fid"])
            if hit and hit[2] is None:                    # snippets are made only for rows that are shown
                hit[2] = textindex.page_snippet(self.texts, hit[1], self.inside_text)
            out.append(dict(i, fav=i["fid"] in favs, progress=progress.get(i["fid"], 0.0),
                            where=hit[0] if hit else "", snippet=hit[2] if hit else "",
                            at=hit[3] if hit and len(hit) > 3 else 0, bad=i["fid"] in bad))
        return out

    @Slot(str, str, str, str, str, int, int, result='QVariantMap')
    def query(self, section, term, label, ext, playlist, order, limit):
        term = term.casefold()
        folder = self.folder
        rows = self.ordered(section, order)
        if playlist == FAVORITES:
            keep = self.favs
            rows = [i for i in rows if i["fid"] in keep]
        elif playlist.startswith(ALBUM):
            key = playlist[len(ALBUM):]
            rows = sorted((i for i in self.pools["Music"] if i["akey"] == key),
                          key=lambda i: (i["disc"], i["track"] or 9999, self.natural(i["name"])))
        elif playlist.startswith(COURSE):
            course = self.course_by_id().get(playlist[len(COURSE):])
            rows = list(course["lessons"]) if course else []
        elif playlist.startswith(ARTIST):
            name = playlist[len(ARTIST):].casefold()
            rows = sorted((i for i in self.pools["Music"] if name in (i["artist"].casefold(), i["albumartist"].casefold())),
                          key=lambda i: (-(i["year"] or 0), self.natural(i["album"]), i["disc"], i["track"] or 9999))
        elif playlist:
            # A playlist keeps the order the user arranged, whatever the section's sort.
            rows = self.arranged(playlist)
            if section != "Home":
                rows = [i for i in rows if i["section"] == section]
        self.inside = {}
        self.content_pending = False
        if term or folder or label or ext:
            find = self.find
            # While typing, a longer search only narrows the previous one: filter its matches, not everything.
            key = (id(rows), section, folder, label, ext)
            last = getattr(self, "last_search", None)
            if term and last and last[0] == key and last[1] is rows and term.startswith(last[2]):
                pool = last[3]
            else:
                pool = rows
            named = [i for i in pool if (not term or term in find.get(i["fid"], ""))
                     and (not folder or folder == i["folder"])
                     and (not label or i["label"] == label)
                     and (not ext or i["ext"] == ext)]
            self.last_search = (key, rows, term, named) if term else None
            rows = named
            if term and section in ("Home", "Documents") and not playlist:
                rows = rows + self.inside_documents(term, section, label, ext, set(i["fid"] for i in rows))
            if term and section in ("Home", "Videos") and not playlist:
                rows = rows + self.note_hits(term, label, ext, set(i["fid"] for i in rows))
        self.results = rows
        if playlist.startswith(COURSE) and playlist[len(COURSE):] in self.course_by_id():
            return dict(rows=self.lesson_rows(self.course_by_id()[playlist[len(COURSE):]], rows[:limit]),
                        total=len(rows), extensions=self.extensions[section], pending=False)
        return dict(rows=self.decorate(rows[:limit]), total=len(rows),
                    extensions=self.extensions[section], pending=self.content_pending)

    def note_hits(self, term, label, ext, shown):
        """Videos found by the words of a note, best note first, one row per video. Opening one seeks to the note."""
        terms = textindex.parse(term)
        out = []
        for fid, ms, text in self.activity.search_notes(textindex.fts_query(terms)):
            item = self.by_id.get(fid)
            if (not item or fid in shown or item["section"] != "Videos" or (label and item["label"] != label)
                    or (ext and item["ext"] != ext)):
                continue
            shown.add(fid)
            self.inside[fid] = ["Note " + clock(ms), None, textindex.snippet(text, terms), ms]
            out.append(item)
        return out

    def inside_documents(self, term, section, label, ext, shown):
        """Documents that match only by their contents, best first, filtered like the name matches."""
        hits = self.content_cache.get(term)
        if hits is None:                                  # ask the search thread; the window asks again
            if self.texts.ok:                             # when contentReady arrives
                self.content_pending = True
                self.searcher.ask(term)
            return []
        folder, by_id, out = self.folder, self.by_id, []
        self.inside_text = term
        for fid, where, pid, snippet in hits:
            item = by_id.get(fid)
            if (not item or fid in shown or (section != "Home" and item["section"] != section)
                    or (folder and folder != item["folder"]) or (label and item["label"] != label)
                    or (ext and item["ext"] != ext)):
                continue
            self.inside[fid] = [where, pid, snippet]
            out.append(item)
        return out

    @Slot(int, int, result='QVariantMap')
    def resultWindow(self, n, span):
        """Rows around position n of the current results, so the viewer can step through all of them."""
        total = len(self.results)
        if not total:
            return dict(rows=[], offset=0, total=0)
        n = max(0, min(total - 1, n))
        start = max(0, min(n - span // 2, total - span))
        return dict(rows=self.decorate(self.results[start:start + span]), offset=start, total=total)

    @Slot(int)
    def layoutTimeline(self, columns):
        self.timeline.build(self.results, columns)

    @Slot(result='QVariantList')
    def timelineYears(self):
        return self.timeline.years

    def music_groups(self):
        if self.album_cache is None:
            albums, artists = {}, {}
            for i in self.pools.get("Music", []):
                a = albums.get(i["akey"])
                if a is None:
                    a = albums[i["akey"]] = dict(key=i["akey"], album=i["album"], artist=i["albumartist"],
                                                 count=0, year=0, art=i["art"], fid=i["fid"], folder=i["folder"],
                                                 artists=set())
                a["count"] += 1
                a["year"] = max(a["year"], i["year"] or 0)
                a["artists"].add(i["artist"])
                if not a["art"] and i["art"]:
                    a["art"] = i["art"]
                for name in {i["artist"], i["albumartist"]} - {""}:
                    p = artists.get(name.casefold())
                    if p is None:
                        p = artists[name.casefold()] = dict(name=name, count=0, albums=set(), art="", fid=i["fid"],
                                                            folders=set())
                    p["count"] += 1
                    p["albums"].add(i["akey"])
                    p["folders"].add(i["folder"])
                    if not p["art"] and i["art"]:
                        p["art"] = i["art"]
            for a in albums.values():
                if not a["art"] and a["folder"] in self.art:
                    a["art"] = self.source(self.art[a["folder"]]).toString()
                names = a.pop("artists")
                if not a["artist"]:          # no album artist tag: one track artist, or several
                    a["artist"] = next(iter(names)) if len(names) == 1 else "Various artists"
            pics = getattr(self, "artist_pics", {})
            for p in artists.values():
                p["albums"] = len(p["albums"])
                photo = self.artist_photo(p["name"], p.pop("folders"), pics)
                if photo:
                    p["art"] = self.source(photo).toString()
            nat = self.natural
            self.album_cache = (sorted(albums.values(), key=lambda a: nat(a["album"])),
                                sorted(artists.values(), key=lambda p: nat(p["name"])))
        return self.album_cache

    def artist_photo(self, name, folders, pics):
        """An artist's own picture, or None: artist.jpg (or .png) in the folder above the artist's album folders or in
        their only folder, or folder.jpg in a folder above the albums that is named after the artist. The first album
        cover is the fallback, and initials the last resort."""
        parents = {os.path.dirname(f) for f in folders}
        if len(folders) == 1:
            only = next(iter(folders))
            if only in pics:
                return pics[only]
        if len(parents) != 1:
            return None
        parent = next(iter(parents))
        if parent in pics:
            return pics[parent]
        if parent in self.art and os.path.basename(parent).casefold() == name.casefold():
            return self.art[parent]
        return None

    @Slot(str, result='QVariantList')
    def albums(self, term):
        term = term.casefold()
        rows = self.music_groups()[0]
        return [a for a in rows if term in a["album"].casefold() or term in a["artist"].casefold()] if term else rows

    @Slot(str, result='QVariantList')
    def artists(self, term):
        term = term.casefold()
        rows = self.music_groups()[1]
        return [p for p in rows if term in p["name"].casefold()] if term else rows

    @Slot(str, result='QVariantMap')
    def album(self, key):
        return next((a for a in self.music_groups()[0] if a["key"] == key), {})

    @Slot(str, result='QVariantMap')
    def nextInFolder(self, fid):
        """The next lesson in course order (across sections), or the next video in the same folder by natural
        name order, like the next episode."""
        item = self.by_id.get(fid)
        if not item or item["section"] != "Videos":
            return {}
        course = self.course_of(fid)
        if course:
            after = course_rules.lesson_after(course, fid)
            return self.decorate([after])[0] if after else {}
        siblings = sorted((i for i in self.pools["Videos"] if i["folder"] == item["folder"]),
                          key=lambda i: self.natural(i["name"]))
        for a, b in zip(siblings, siblings[1:]):
            if a is item:
                return self.decorate([b])[0]
        return {}

    # ------------------------------------------------------------ courses

    def course_list(self):
        """Courses found in the current library; worked out again only when the library or the overrides change."""
        key = (id(self.snapshot), len(self.pools.get("Videos", ())), len(self.pools.get("Documents", ())),
               repr(app.state.get("courses")), getattr(self, "course_epoch", 0))
        cache = getattr(self, "course_cache", None)
        if cache and cache[0] == key:
            return cache[1]
        found = course_rules.detect(self.pools.get("Videos", []), self.pools.get("Documents", []),
                                    app.state["roots"], app.state.get("courses"))
        self.course_cache = (key, found, {c["id"]: c for c in found},
                             {i["fid"]: c for c in found for i in c["lessons"]})
        return found

    def course_by_id(self):
        self.course_list()
        return self.course_cache[2]

    def course_of(self, fid):
        self.course_list()
        return self.course_cache[3].get(fid)

    def course_card(self, course, lessons):
        info = course_rules.summary(course, lessons)
        upcoming = course_rules.next_lesson(course, lessons)
        speed = (app.state.get("courses") or {}).get("speed", {})
        return dict(info, id=course["id"], name=course["name"], root=course["root"], custom=course["custom"],
                    topics=course_rules.topics_of(course, app.state.get("topics")),
                    sections=len(course["sections"]), resources=len(course["resources"]),
                    next=self.decorate([upcoming])[0] if upcoming else {},
                    nextIndex=course["lessons"].index(upcoming) if upcoming else 0,
                    cover=(upcoming or course["lessons"][0])["fid"],
                    speed=next((v for p, v in speed.items() if course_rules.key(p) == course["id"]), 1.0))

    @Slot(str, result='QVariantList')
    def courses(self, term):
        """Course cards for the Courses view, filtered by name."""
        term = term.casefold()
        lessons = self.activity.lessons()
        return [self.course_card(c, lessons) for c in self.course_list() if not term or term in c["name"].casefold()]

    @Slot(str, result='QVariantMap')
    def courseInfo(self, cid):
        course = self.course_by_id().get(cid)
        if not course:
            return {}
        out = self.course_card(course, self.activity.lessons())
        out["sectionNames"] = [s["name"] for s in course["sections"]]
        out["resourceRows"] = self.decorate(course["resources"])
        return out

    @Slot(str, result='QVariantMap')
    def courseOf(self, fid):
        course = self.course_of(fid)
        if not course:
            return {}
        speed = (app.state.get("courses") or {}).get("speed", {})
        return dict(id=course["id"], name=course["name"], root=course["root"],
                    speed=next((v for p, v in speed.items() if course_rules.key(p) == course["id"]), 1.0))

    def lesson_rows(self, course, rows):
        """Lesson rows for a course page: progress shows finished lessons as full, and the caption line (label)
        names the lesson's section."""
        lessons = self.activity.lessons()
        progress = {}
        for fid, (position, duration, finished, _) in lessons.items():
            progress[fid] = 1.0 if finished else (position / duration if duration else 0.0)
        section = {i["fid"]: s["name"] or course["name"] for s in course["sections"] for i in s["lessons"]}
        out = self.decorate(rows, progress)
        for row in out:
            row["label"] = section.get(row["fid"], row["label"])
        return out

    def course_shelf(self):
        """Home's Keep learning: one card per unfinished course, most recently studied first. Each card is the
        course's next lesson, titled with the course, so clicking it continues the course."""
        lessons = self.activity.lessons()
        cards = []
        for course in self.course_list():
            upcoming = course_rules.next_lesson(course, lessons)
            if not upcoming:
                continue
            info = course_rules.summary(course, lessons)
            last = max((lessons[i["fid"]][3] for i in course["lessons"] if i["fid"] in lessons), default=0)
            row = self.decorate([upcoming])[0]
            row.update(title=course["name"], progress=info["fraction"], course=course["id"],
                       courseLine=f"{info['done']} of {info['lessons']} lessons   ·   Next: {upcoming['name']}")
            cards.append((-last, natural(course["name"]), row))
        cards.sort(key=lambda c: c[:2])
        return [row for *_, row in cards[:20]]

    def pick(self, fids, limit, sections=None):
        out = []
        for fid in fids:
            item = self.by_id.get(fid)
            if item and (sections is None or item["section"] in sections):
                out.append(item)
                if len(out) >= limit:
                    break
        return out

    def on_this_day(self):
        today = time.localtime()
        key = (id(self.snapshot), today.tm_yday)
        if not self.memories or self.memories[0] != key:
            found = []
            for item in self.ordered("Pictures", 0):
                t = time.localtime(item["taken"])
                if t.tm_mon == today.tm_mon and t.tm_mday == today.tm_mday and t.tm_year < today.tm_year:
                    found.append(item)
                    if len(found) >= 60:
                        break
            self.memories = (key, found)
        return self.memories[1]

    @Slot(result='QVariantList')
    def shelves(self):
        """Home rows built from real records only. Empty rows are left out."""
        progress = self.activity.progress()
        recent = self.activity.recent()
        out = []

        def add(key, title, subtitle, kind, rows, section, filter=""):
            if rows:
                out.append(dict(key=key, title=title, subtitle=subtitle, kind=kind, section=section,
                                filter=filter, rows=self.decorate(rows, progress)))
        add("continue", "Continue watching", "Pick up where you left off", "video",
            self.pick(self.activity.in_progress(), 20, ("Videos",)), "Videos")
        add("added", "Recently added", "New in your folders", "mixed", self.ordered("Home", 9)[:24], "Home")
        add("favorites", "Favorites", "Everything you love, in one place", "mixed",
            self.pick(self.activity.favorites(), 30), "Home", FAVORITES)
        memories = self.on_this_day()
        if memories:
            add("memories", "On this day", "Photos from past years", "photo", memories[:24], "Pictures")
        else:
            add("photos", "Recent photos", "Latest pictures", "photo", self.ordered("Pictures", 0)[:24], "Pictures")
        add("played", "Recently played", "Your music", "music", self.pick(recent, 24, ("Music",)), "Music")
        cards = self.course_shelf()
        if cards:
            out.append(dict(key="learning", title="Keep learning", subtitle="Your courses", kind="video",
                            section="Videos", filter=":courses", rows=cards))
        else:
            learning = [i for i in self.ordered("Videos", 0) if i["label"] == "Knowledge & Learning"][:24]
            add("learning", "Keep learning", "Courses and lessons", "video", learning, "Videos", "Knowledge & Learning")
        add("movies", "Movies", "From your collection", "video",
            [i for i in self.ordered("Videos", 0) if i["label"] == "Movies"][:24], "Videos", "Movies")
        reading = self.activity.reading()
        progress.update(reading)
        reading_rows = self.pick([f for f, _ in reading], 16, ("Documents",))
        add("reading", "Continue reading", "Pick up at the page you left", "doc", reading_rows, "Documents")
        shown = {i["fid"] for i in reading_rows}
        add("docs", "Jump back in", "Recent documents", "doc",
            [i for i in self.pick(recent, 32, ("Documents",)) if i["fid"] not in shown][:16]
            or [i for i in self.ordered("Documents", 0) if i["fid"] not in shown][:16], "Documents")
        return out
