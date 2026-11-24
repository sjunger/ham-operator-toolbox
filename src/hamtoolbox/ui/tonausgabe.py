"""Tonwiedergabe (48 kHz, mono) über das Standard-Ausgabegerät mit QtMultimedia im Push-Betrieb."""

from __future__ import annotations

import numpy as np

RATE = 48_000


class TonAusgabe:
    """`schreiben(audio)` hängt float32-Audio (±1) an; ist der Puffer voll, wird das Älteste verworfen."""

    def __init__(self, puffer_s: float = 0.5):
        from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices
        fmt = QAudioFormat()
        fmt.setSampleRate(RATE)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        geraet = QMediaDevices.defaultAudioOutput()
        if geraet.isNull() or not geraet.isFormatSupported(fmt):
            raise RuntimeError("Kein Audioausgang für 48 kHz mono gefunden")
        self.sink = QAudioSink(geraet, fmt)
        self.sink.setBufferSize(int(RATE * puffer_s) * 2)
        self._io = self.sink.start()

    def schreiben(self, audio: np.ndarray, lautstaerke: float = 1.0) -> None:
        if not len(audio) or self._io is None:
            return
        pcm = (np.clip(audio * lautstaerke, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        frei = self.sink.bytesFree() // 2 * 2
        if frei <= 0:
            return
        self._io.write(pcm[-frei:] if len(pcm) > frei else pcm)

    def stoppen(self) -> None:
        self.sink.stop()
        self._io = None
