"""The music play queue: what plays next, shuffle and Up next. A mixin for Library."""
import random

from PySide6.QtCore import Slot


class PlayQueue:
    """The queue is saved in activity.db, so music continues where it stopped after a restart."""

    def save_queue(self):
        self.activity.save_queue([i["fid"] for i in self.queue], [i["fid"] for i in self.original])

    def start_queue(self, tracks, shuffle, first):
        self.original = list(tracks)
        self.queue = list(tracks)
        start = max(first, 0)
        if shuffle:
            chosen = self.queue.pop(first) if 0 <= first < len(self.queue) else None
            random.shuffle(self.queue)
            if chosen:
                self.queue.insert(0, chosen)
            start = 0
        self.save_queue()
        self.activity.save_place(start, 0)
        return start

    @Slot(int, int)
    def saveQueuePlace(self, index, position):
        """The current track and how far into it, saved while playing and on exit."""
        if 0 <= index < len(self.queue):
            self.activity.save_place(index, max(0, position))

    @Slot(result='QVariantMap')
    def restoreQueue(self):
        """Load the saved queue. Tracks that are gone or offline are skipped.

        Returns the track to show with its position, or {} when there is nothing to resume."""
        playing, original, current, position = self.activity.load_queue()
        by_id = self.by_id
        kept = [by_id[f] for f in playing if f in by_id and by_id[f]["section"] == "Music"]
        if not kept:
            return {}
        # The saved track, or the next one still here when it is gone.
        index = sum(1 for f in playing[:current] if f in by_id and by_id[f]["section"] == "Music")
        same = 0 <= current < len(playing) and playing[current] in by_id
        if index >= len(kept):
            index, same = 0, False
        self.queue = kept
        self.original = [by_id[f] for f in original if f in by_id and by_id[f]["section"] == "Music"] or list(kept)
        return dict(index=index, position=position if same else 0)

    @Slot(bool, int, result=int)
    def enqueue(self, shuffle, index):
        tracks = [i for i in self.results if i["section"] == "Music"]
        first = tracks.index(self.results[index]) if 0 <= index < len(self.results) else -1
        return self.start_queue(tracks, shuffle, first)

    @Slot(bool, result=int)
    def enqueueSection(self, shuffle):
        """Queue the whole music library, for Home's Shuffle button."""
        return self.start_queue(self.ordered("Music", 2), shuffle, -1)

    @Slot("QVariantList", int, bool, result=int)
    def enqueueList(self, fids, index, shuffle):
        tracks = self.pick(fids, len(fids), ("Music",))
        first = next((n for n, i in enumerate(tracks) if 0 <= index < len(fids) and i["fid"] == fids[index]), -1)
        return self.start_queue(tracks, shuffle, first)

    @Slot(bool, int, result=int)
    def setShuffle(self, on, current):
        """Shuffle or restore the remaining queue, keeping the current track playing."""
        if not self.queue:
            return current
        playing = self.queue[current] if 0 <= current < len(self.queue) else None
        if on:
            rest = [i for i in self.original if i is not playing]
            random.shuffle(rest)
            self.queue = ([playing] if playing else []) + rest
            at = 0
        else:
            self.queue = list(self.original)
            at = self.queue.index(playing) if playing in self.queue else 0
        self.save_queue()
        return at

    @Slot(int, int, result='QVariantList')
    def upNext(self, index, count):
        return self.decorate(self.queue[index + 1:index + 1 + count])

    @Slot(result=int)
    def queueLength(self):
        return len(self.queue)

    @Slot(int, result='QVariantMap')
    def song(self, index):
        return self.queue[index] if 0 <= index < len(self.queue) else {}
