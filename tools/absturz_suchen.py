"""Abstürze suchen: die echte Oberfläche mit nachgebildetem Transceiver zufällig bedienen (Betriebsart, Band, Empfang
an/aus, Reiter, Einstellungen speichern) – Hamlib-Dummy über das mitgelieferte rigctld, nachgebildete Soundkarte.

    python tools/absturz_suchen.py [--seed 1] [--sekunden 50] [--gc normal|faden|aus] [--stationen]

--gc faden: Pythons Speicherbereinigung läuft zusätzlich ständig in einem Hintergrundfaden. Sie kann dort auch von
selbst anlaufen; räumt sie dabei Qt-Objekte ab, stürzt Qt ab. Mit eigenem HAMTOOLBOX_HOME starten.
"""
import argparse
import faulthandler
import gc
import logging
import random
import subprocess
import sys
import threading
import time
import traceback
import types
from collections import Counter

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--seed", type=int, default=1)
p.add_argument("--sekunden", type=float, default=50)
p.add_argument("--gc", choices=("normal", "faden", "aus"), default="normal")
p.add_argument("--rigctld", type=int, default=4710, help="Port; je gleichzeitigem Lauf ein eigener")
a = p.parse_args()
sys.argv = sys.argv[:1]
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
faulthandler.enable()
logging.basicConfig(level=logging.CRITICAL)
zufall = random.Random(a.seed)

from hamtoolbox.geraete import cat  # noqa: E402


class Strom:
    """Soundkarte mit Rauschen in Echtzeit; der Rückruf kommt wie bei PortAudio aus einem eigenen Faden."""

    def __init__(self, **k):
        self.k, self.halt, self.t = k, threading.Event(), None

    def start(self):
        def lauf():
            n, r = self.k["blocksize"], np.random.default_rng(a.seed)
            while not self.halt.wait(n / 48000):
                self.k["callback"]((r.normal(size=(n, 1)) * 0.05).astype(np.float32), n, None, None)
        self.t = threading.Thread(target=lauf, daemon=True, name="ton")
        self.t.start()

    def stop(self):
        self.halt.set()
        if self.t and self.t is not threading.current_thread():
            self.t.join(3)

    def close(self):
        pass


class Programm(subprocess.Popen):
    """Hamlibs Dummy (Modell 1) kennt keinen Port: „-r x“ weglassen, sonst alles wie im Betrieb."""

    def __init__(self, befehl, *b, **k):
        if "-r" in befehl:
            i = befehl.index("-r")
            befehl = befehl[:i] + befehl[i + 2:]
        super().__init__(befehl, *b, **k)


subprocess.Popen = Programm
karte = [{"name": "USB Audio", "max_input_channels": 1, "max_output_channels": 1}]
cat._sd = lambda: types.SimpleNamespace(InputStream=Strom, OutputStream=Strom, query_devices=lambda *_a, **_k: karte)

import pyqtgraph as pg  # noqa: E402
from hamtoolbox.dienste import konfiguration  # noqa: E402
from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog  # noqa: E402
from hamtoolbox.ui.hauptfenster import Hauptfenster  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

pg.setConfigOptions(antialias=False, imageAxisOrder="row-major")
app = QApplication([])
meldungen, fehler, gezaehlt = [], [], Counter()


def _meldung(*args, **_k):
    meldungen.append(str(args[2])[:110] if len(args) > 2 else "")
    return QMessageBox.StandardButton.No


for m in ("warning", "information", "question", "critical"):
    setattr(QMessageBox, m, staticmethod(_meldung))


def _fehler(typ, wert, tb):
    fehler.append(f"{typ.__name__}: {wert}"[:150])
    if len(fehler) < 6:
        traceback.print_exception(typ, wert, tb)


sys.excepthook = _fehler
threading.excepthook = lambda x: _fehler(x.exc_type, x.exc_value, x.exc_traceback)

e = konfiguration.Einstellungen()
e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
e.dienste.updates = False
g = konfiguration.Geraet("cat:FTX-1", "empfang,senden", "FTX-1", 0.0,
                         {"modell": 1, "port": "x", "starten": 1, "rigctld": f"127.0.0.1:{a.rigctld}",
                          "ton_ein": "USB Audio", "ton_aus": "USB Audio"})
e.geraete = [g]
e.sitzung.empfaenger = g.kennung
f = Hauptfenster(e, ntp_pruefen=False)
f.regen.radar_laden = lambda: None
f.ausbreitung.laden = lambda erzwingen=False: None
f.flug.holen = lambda: None
f.show()
f.kopf.start.setChecked(True)
if a.gc == "aus":
    gc.disable()
ende = threading.Event()
if a.gc == "faden":
    def raeumen():
        while not ende.wait(0.02):
            gc.collect()
            gezaehlt["gc"] += 1
    threading.Thread(target=raeumen, daemon=True, name="gc").start()
start = time.monotonic()


def dialog_annehmen():
    for w in app.topLevelWidgets():
        if isinstance(w, EinstellungenDialog) and w.isVisible():
            w.accept() if zufall.random() < 0.3 else w._ok()


def stationen():
    for _ in range(8):
        f.wasserfall.schmal.beschriften(zufall.uniform(200, 3000), "CQ DL1ABC", zufall.choice(["cq", "neu", ""]),
                                        daten=("DL1ABC", zufall.random()))


def schritt():
    if time.monotonic() - start > a.sekunden:
        ende.set()
        f._beenden_ohne_frage = True
        f.close()
        app.quit()
        return
    r = zufall.random()
    if r < 0.45:
        f.kopf.band.setCurrentIndex(zufall.randrange(max(1, f.kopf.band.count())))
        gezaehlt["Band"] += 1
    elif r < 0.65:
        f.kopf.modus.setCurrentIndex(zufall.randrange(max(1, f.kopf.modus.count())))
        gezaehlt["Betriebsart"] += 1
    elif r < 0.75:
        sichtbar = [i for i in range(f.reiter.count()) if f.reiter.isTabVisible(i)]
        f.reiter.setCurrentIndex(zufall.choice(sichtbar))
        gezaehlt["Reiter"] += 1
    elif r < 0.85:
        stationen()
        gezaehlt["Stationen"] += 1
    elif r < 0.95:
        QTimer.singleShot(150, dialog_annehmen)
        f.einstellungen()
        gezaehlt["Speichern"] += 1
    else:
        f.kopf.start.setChecked(not f.kopf.start.isChecked())
        gezaehlt["Empfang"] += 1
    QTimer.singleShot(zufall.choice([5, 30, 120]), schritt)


QTimer.singleShot(300, schritt)
app.exec()
print(f"ERGEBNIS seed {a.seed} gc {a.gc}: {dict(gezaehlt)}; Fehler {Counter(fehler).most_common(6)}; "
      f"Meldungen {Counter(meldungen).most_common(4)}; Fäden {dict(Counter(t.name.split('-')[0] for t in threading.enumerate()))}",
      flush=True)
