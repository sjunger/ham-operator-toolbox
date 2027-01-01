"""Prüfstand: zwei ARDOP-Modems über einen nachgebildeten Tonkanal (Rauschen, Sendeverzögerung), im Takt der
Abtastwerte und damit schneller als in Echtzeit."""

from __future__ import annotations

import queue

import numpy as np

from hamtoolbox.modi.ardop.modem import RATE, Modem

BLOCK = 480                         # 40 ms


class Station:
    def __init__(self, ruf: str):
        self.befehle: list[str] = []
        self.daten: list[tuple[str, bytes]] = []
        self.rx: list[tuple[bool, str]] = []
        self.tx: list[str] = []
        self._neu: queue.Queue = queue.Queue()
        self._ton = None
        self._pos = 0
        self.sendungen: list[np.ndarray] = []
        self.modem = Modem(self._ziel)
        for c in ("INITIALIZE", f"MYCALL {ruf}", "GRIDSQUARE JN48", "ARQTIMEOUT 60", "BUSYDET 0", "LISTEN TRUE"):
            self.modem.befehl(c)

    def _ziel(self, art, d):
        if art == "senden":
            self._neu.put(d)
        else:
            {"befehl": self.befehle, "daten": self.daten, "rx": self.rx, "tx": self.tx}[art].append(d)

    def block(self, verzug: int) -> np.ndarray:
        if self._ton is None and not self._neu.empty():
            x = self._neu.get()
            self.sendungen.append(x)
            self._ton, self._pos = np.concatenate([np.zeros(verzug), x, np.zeros(BLOCK)]), 0
        aus = np.zeros(BLOCK)
        if self._ton is not None:
            s = self._ton[self._pos:self._pos + BLOCK]
            aus[:len(s)] = s
            self._pos += BLOCK
            if self._pos >= len(self._ton):
                self._ton = None
                self.modem.sendung_fertig()
        return aus

    def text(self, kennung="ARQ") -> bytes:
        return b"".join(d for k, d in self.daten if k == kennung)


class Kanal:
    def __init__(self, rauschen: float = 100.0, verzug_ms: int = 0, pegel: float = 0.3):
        self.a, self.b = Station("DO6SJR"), Station("DL1ABC")
        self.rng = np.random.default_rng(5)
        self.rauschen, self.verzug, self.pegel = rauschen, int(verzug_ms * RATE / 1000), pegel
        self.zeit = 0.0

    def lauf(self, sekunden: float, bis=None) -> bool:
        ende = self.zeit + sekunden
        while self.zeit < ende:
            xa, xb = self.a.block(self.verzug), self.b.block(self.verzug)
            for st, x in ((self.a, xb), (self.b, xa)):      # Halbduplex: eigenes Signal hört das Modem nicht
                y = x * self.pegel + self.rng.normal(0, self.rauschen, BLOCK)
                st.modem.ton(np.clip(y, -32767, 32767).astype(np.int16))
            for st in (self.a, self.b):
                assert st.modem.abgleich(), "Modem antwortet nicht"
            self.zeit += BLOCK / RATE
            if bis and bis():
                return True
        return bis is None

    def schliessen(self) -> None:
        self.a.modem.beenden()
        self.b.modem.beenden()
