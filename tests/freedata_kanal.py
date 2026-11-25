"""Prüfstand: zwei FreeDATA-Stationen über einen nachgebildeten Audiokanal (8 kHz, Rauschen)."""
import queue
import threading
import time

import numpy as np
from hamtoolbox.modi.freedata import modem, station
from hamtoolbox.modi.freedata.c2modi import FREEDV_MODE as M

class Kanal:
    """Zwei Stationen über Audio (8 kHz) mit Rauschen; Zustellung in einem eigenen Faden."""
    def __init__(self, rauschen=150.0):
        self.rauschen = rauschen
        self.mod = {}
        self.dem = {}
        self.q = {}
        self.st = {}
    def anschliessen(self, name, st):
        self.st[name] = st
        self.mod[name] = modem.Modulator()
        self.dem[name] = modem.Demodulator(station.GRUNDMODI)
        self.q[name] = queue.Queue()
        threading.Thread(target=self._zustellen, args=(name,), daemon=True).start()
    def sender(self, name):
        def senden(mode, rahmen):
            a = self.mod[name].burst(mode, rahmen)
            for ziel in self.st:
                if ziel != name:
                    self.q[ziel].put(a)
            time.sleep(0.05)
        return senden
    def modi(self, name):
        return lambda modi: self.dem[name].setze_modi(list(modi))
    def _zustellen(self, name):
        rng = np.random.default_rng(len(name))
        while True:
            a = self.q[name].get()
            x = np.concatenate([np.zeros(800), a.astype(np.float32), np.zeros(8000)])
            x = x + rng.normal(0, self.rauschen, len(x))
            for i in range(0, len(x), 1600):
                for e in self.dem[name].zufuehren(np.clip(x[i:i+1600], -32768, 32767).astype(np.int16)):
                    self.st[name].empfangen(e)

