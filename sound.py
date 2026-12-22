"""Local PCM filter chain for the music player only."""
import ctypes as ct
import math
from pathlib import Path
from PySide6.QtCore import QObject, Slot, Signal, QTimer
from PySide6.QtMultimedia import QAudioBufferOutput, QAudioFormat, QAudioSink, QAudioOutput, QMediaPlayer, QMediaDevices, QAudio

BANDS = (80, 250, 1000, 4000, 12000)
Band = ct.c_float * 13


class Filter:
    def __init__(self):
        self.process = ct.CDLL(str(Path(__file__).with_name("luma_eq.dll"))).process
        self.process.argtypes = [ct.POINTER(Band), ct.c_void_p, ct.c_int]
        self.process.restype = None
        self.bands = (Band * 5)()
        self.configure([0]*5)

    def configure(self, gains):
        for band, hz, db in zip(self.bands, BANDS, gains):
            a = 10 ** (max(-9, min(9, db))/40)
            w = math.tau * hz / 48000
            alpha = math.sin(w) / 1.8
            norm = 1 + alpha/a
            c = -2*math.cos(w)/norm
            band[:6] = [(1+alpha*a)/norm, c, (1-alpha*a)/norm,
                        c, (1-alpha/a)/norm, alpha/a/norm]

    def clear(self):
        for band in self.bands:
            band[6:] = [0]*7

    def apply(self, data):
        buf = bytearray(data)
        self.process(self.bands, ct.addressof(ct.c_char.from_buffer(buf)), len(buf)//8)
        return bytes(buf)


class Equalizer(QObject):
    levels = Signal(list)
    available = Signal(bool)
    artwork = Signal(str)

    def __init__(self, player, covers):
        super().__init__(player)
        self.player = player
        self.covers = covers
        self.device = None
        self.sink = None
        self.tap = None
        self.filter = None
        self.fmt = QAudioFormat()
        self.fmt.setSampleFormat(QAudioFormat.Float)
        self.fmt.setChannelCount(2)
        self.fmt.setSampleRate(48000)
        self.volume = 1.0
        self.normal = QAudioOutput(self)
        self.devices = QMediaDevices(self)
        self.devices.audioOutputsChanged.connect(self.connect_output)
        self.meter = QTimer(self)
        self.meter.setInterval(55)
        self.meter.timeout.connect(self.display)
        player.sourceChanged.connect(self.reset)
        player.playbackStateChanged.connect(self.state_changed)
        player.metaDataChanged.connect(self.cover_changed)
        self.connect_output()

    def cover_changed(self):
        from PySide6.QtMultimedia import QMediaMetaData
        image = self.player.metaData().value(QMediaMetaData.CoverArtImage)
        if image is not None and not image.isNull():
            self.covers.image = image
            self.artwork.emit("image://album/" + str(image.cacheKey()))

    def connect_output(self):
        if self.sink:
            self.sink.stop()
            self.sink.deleteLater()
            self.device = self.sink = None
        default = QMediaDevices.defaultAudioOutput()
        if default.isFormatSupported(self.fmt):
            try:
                self.filter = self.filter or Filter()
                self.sink = QAudioSink(default, self.fmt, self)
                self.sink.setBufferSize(192000)
                self.sink.setVolume(self.volume)
                if not self.tap:
                    self.tap = QAudioBufferOutput(self.fmt, self)
                    self.tap.audioBufferReceived.connect(self.consume)
                self.player.setAudioOutput(None)
                self.player.setAudioBufferOutput(self.tap)
                self.available.emit(True)
                return
            except OSError:
                pass
        self.fallback()

    def fallback(self):
        self.player.setAudioBufferOutput(None)
        self.player.setAudioOutput(self.normal)
        self.available.emit(False)

    def set_volume(self, volume):
        self.volume = max(0.0, min(1.0, volume))
        self.normal.setVolume(self.volume)
        if self.sink:
            self.sink.setVolume(self.volume)

    @Slot(list)
    def tune(self, gains):
        if self.filter:
            self.filter.configure(gains)

    @Slot()
    def reset(self):
        if self.sink:
            self.sink.reset()
            self.device = None
            self.filter.clear()
        self.artwork.emit("")

    def state_changed(self, state):
        if state == QMediaPlayer.PlayingState:
            self.meter.start()
            if self.device and self.sink.state() == QAudio.SuspendedState:
                self.sink.resume()
        else:
            self.meter.stop()
            self.levels.emit([0]*5)
            if self.device and state == QMediaPlayer.PausedState:
                self.sink.suspend()

    def consume(self, buf):
        if not buf.isValid() or not self.sink or buf.format() != self.fmt:
            return
        if not self.device:
            self.device = self.sink.start()
            if not self.device:
                self.fallback()
                return
        self.device.write(self.filter.apply(buf.constData()))

    def display(self):
        if self.device:
            self.levels.emit([min(1, math.sqrt(b[12])*1.6) for b in self.filter.bands])
