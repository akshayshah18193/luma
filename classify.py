"""Sections, collections and automatic labels. Pure functions over index records."""
import os
import re

import app

SECTIONS = {
    "Videos": ["Movies", "Knowledge & Learning", "Unsorted"],
    "Music": [],
    "Pictures": ["Photos", "Screenshots"],
    "Documents": ["PDF", "Word", "Spreadsheets", "Presentations", "Text & other"]
}
DOCS = {x: group for group, extensions in zip(SECTIONS["Documents"],
        ["pdf", "doc docx odt rtf", "xls xlsx ods csv", "ppt pptx odp"])
        for x in extensions.split()}
LEARN = re.compile(r'learn|knowledge|tutorial|lecture|lesson|course|education|training|workshop|masterclass|webinar|how[ ._-]?to|programming|udemy|coursera|khan academy|documentary', re.I)
MOVIE = re.compile(r'movies?|cinema|films?|blu[ ._-]?ray|brrip|imdb|dvdrip', re.I)
UNIT = re.compile(r'\b(?:module|chapter|unit)[ ._-]*\d+', re.I)
BROWSABLE = {"Videos", "Music", "Photos", "Screenshots", "Documents"}
_folder_category = {}


def natural(text):
    return tuple((1, int(part)) if part.isdecimal() else (0, part)
                 for part in re.split(r'(\d+)', text.casefold()))


def folder_category(folder):
    """Closest explicit folder name wins. Cached because many files share a folder."""
    hit = _folder_category.get(folder)
    if hit is None:
        hit = ""
        for part in reversed(folder.split(os.sep)):
            if LEARN.search(part):
                hit = "Knowledge & Learning"
                break
            if MOVIE.search(part):
                hit = "Movies"
                break
        _folder_category[folder] = hit
    return hit


def category(path):
    cut = max(path.rfind("\\"), path.rfind("/"))
    hit = folder_category(path[:cut])
    if hit:
        return hit
    stem = path[cut + 1:].rpartition(".")[0] or path[cut + 1:]
    if LEARN.search(stem) or UNIT.search(stem):
        return "Knowledge & Learning"
    if MOVIE.search(stem):
        return "Movies"
    return "Unsorted"


RULED = ("Videos", "Pictures")      # sections whose labels a folder rule may set
_rules = [None, []]


def folder_rules():
    """library.json `rules` {folder: label} as (normalized prefix, label), deepest folder first. Cached."""
    rules = app.state.get("rules") or {}
    key = tuple(rules.items())
    if _rules[0] != key:
        _rules[0] = key
        _rules[1] = sorted(((os.path.join(os.path.normcase(f), ""), label) for f, label in rules.items()),
                           key=lambda r: -len(r[0]))
    return _rules[1]


def folder_rule(path, section):
    """The label a folder rule gives this file, or "" (no rule, or a label of another section)."""
    rules = folder_rules() if section in RULED else ()
    if rules:
        key = os.path.normcase(path)
        for prefix, label in rules:
            if key.startswith(prefix):
                return label if label in SECTIONS[section] else ""
    return ""


def describe(fid, record):
    path, original, ext, size, modified, indexed = record
    section = "Pictures" if original in SECTIONS["Pictures"] else original
    if section not in SECTIONS:
        return
    override = app.state["labels"].get(fid, "")
    label = original
    if section == "Videos":
        label = category(path)
    elif section == "Documents":
        label = DOCS.get(ext, "Text & other")
    rule = folder_rule(path, section)
    if rule:
        label = rule                      # a folder rule beats automatic labels; a file's own label beats both
    if override in SECTIONS[section]:
        label = override
    cut = max(path.rfind("\\"), path.rfind("/"))
    folder, title = path[:cut], path[cut + 1:]
    if folder.endswith(":"):
        folder += os.sep
    # Every row carries the same keys so QML list models keep stable roles.
    return dict(fid=fid, path=path, title=title, name=title, folder=folder, section=section,
                ext=ext, size=size, modified=modified, indexed=indexed, label=label, override=override, rule=rule,
                taken=modified, artist="", album="", akey="", track=0, disc=0, year=0, art="", duration=0)
