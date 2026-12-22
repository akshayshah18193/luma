"""The music play queue: what plays next, shuffle and Up next. A mixin for Library."""
import random

from PySide6.QtCore import Slot


class PlayQueue:
    def start_queue(self, tracks, shuffle, first):
        self.original = list(tracks)
        self.queue = list(tracks)
        if shuffle:
            chosen = self.queue.pop(first) if 0 <= first < len(self.queue) else None
            random.shuffle(self.queue)
            if chosen:
                self.queue.insert(0, chosen)
            return 0
        return max(first, 0)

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
            return 0
        self.queue = list(self.original)
        return self.queue.index(playing) if playing in self.queue else 0

    @Slot(int, int, result='QVariantList')
    def upNext(self, index, count):
        return self.decorate(self.queue[index + 1:index + 1 + count])

    @Slot(result=int)
    def queueLength(self):
        return len(self.queue)

    @Slot(int, result='QVariantMap')
    def song(self, index):
        return self.queue[index] if 0 <= index < len(self.queue) else {}
