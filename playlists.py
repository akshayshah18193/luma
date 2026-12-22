"""Playlists the user makes: arranged order, moving tracks, removing, renaming and deleting. A mixin for Library.

Playlists live in library.json as lists of paths, the format every Luma version reads. Only the list changes;
the tracks themselves are never touched."""
import copy

from PySide6.QtCore import Slot

import app

NAME_MAX = 100


def user_list(name):
    """True for a playlist the user made, as opposed to Favorites, an album or an artist."""
    return bool(name) and not name.startswith(":")


def valid_name(name, lists):
    name = name.strip()
    if not name or name.startswith(":") or len(name) > NAME_MAX:
        return ""
    return "" if name in lists else name


class Playlists:
    def by_path(self):
        """Visible items by full path. Built on first use after the index changes."""
        if self.path_index is None:
            self.path_index = {i["path"]: i for i in self.items}
        return self.path_index

    def arranged(self, name):
        """The playlist's tracks in the order the user arranged. Tracks on offline drives are skipped."""
        paths = self.by_path()
        return [paths[p] for p in app.state["lists"].get(name, []) if p in paths]

    def edit_lists(self, change):
        """Apply change(lists) to a copy of the playlists and save. Returns "" or a message."""
        before = app.state
        lists = copy.deepcopy(before["lists"])
        error = change(lists)
        if error:
            return error
        app.state = dict(before, lists=lists)
        try:
            app.save()
        except OSError:
            app.state = before
            return "Could not save the playlist. Check that the Luma folder is writable."
        return ""

    @Slot(str, str, int, result=str)
    def movePlaylistTrack(self, name, fid, step):
        """Move a track up (step -1) or down (step 1) past its visible neighbour."""
        item = self.by_id.get(fid)
        paths = self.by_path()

        def change(lists):
            songs = lists.get(name)
            if songs is None or not item or item["path"] not in songs or step not in (-1, 1):
                return "This track is no longer in the playlist."
            at = songs.index(item["path"])
            other = at + step
            while 0 <= other < len(songs) and songs[other] not in paths:
                other += step                    # skip tracks that are offline right now
            if not 0 <= other < len(songs):
                return "x"                       # already first or last: nothing to do
            songs[at], songs[other] = songs[other], songs[at]
        error = self.edit_lists(change)
        return "" if error == "x" else error

    @Slot(str, str, result=str)
    def removeFromPlaylist(self, name, fid):
        item = self.by_id.get(fid)

        def change(lists):
            songs = lists.get(name)
            if songs is None or not item or item["path"] not in songs:
                return "This track is no longer in the playlist."
            songs.remove(item["path"])
        return self.edit_lists(change)

    @Slot(str, str, result=str)
    def renamePlaylist(self, old, new):
        def change(lists):
            if old not in lists:
                return "This playlist no longer exists."
            fresh = valid_name(new, lists)
            if not fresh:
                return "Choose a new playlist name."
            # Keep the playlist's position among the others.
            items = [(fresh if k == old else k, v) for k, v in lists.items()]
            lists.clear()
            lists.update(items)
        return self.edit_lists(change)

    @Slot(str, result=str)
    def deletePlaylist(self, name):
        def change(lists):
            if lists.pop(name, None) is None:
                return "This playlist no longer exists."
        return self.edit_lists(change)
