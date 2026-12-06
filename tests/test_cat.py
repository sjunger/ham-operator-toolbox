"""CAT-Transceiver: rigctld-Protokoll, Audio ↔ I/Q, PTT-Ablauf, Sendefreigabe – gegen nachgebauten rigctld und
nachgebaute Soundkarte (kein Gerät nötig)."""

import sys
import socket
import threading
import time

import numpy as np
import pytest

from hamtoolbox.geraete import cat
from hamtoolbox.geraete.basis import GeraeteFehler

RATE = cat.RATE


class RigctldNachbau:
    """Kleiner rigctld: merkt sich Frequenz, Modus, PTT, Leistung und alle Befehle."""

    def __init__(self):
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(4)
        self.port = self.server.getsockname()[1]
        self.f, self.modus, self.ptt, self.leistung = 14_074_000, "USB", 0, 1.0
        self.befehle: list[str] = []
        self.ptt_verlauf: list[tuple[float, int]] = []
        threading.Thread(target=self._annehmen, daemon=True).start()

    def _annehmen(self):
        while True:
            try:
                c, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self._sitzung, args=(c,), daemon=True).start()

    def _sitzung(self, c):
        puffer = b""
        with c:
            while True:
                daten = c.recv(1024)
                if not daten:
                    return
                puffer += daten
                while b"\n" in puffer:
                    z, puffer = puffer.split(b"\n", 1)
                    antwort = self._antwort(z.decode().strip())
                    if antwort is not None:
                        c.sendall(antwort.encode())

    def _antwort(self, z: str) -> str | None:
        self.befehle.append(z)
        if getattr(self, "stumm", False):                   # Transceiver antwortet nicht (falscher Port)
            return None
        teile = z.split()
        if teile[0] == "F":
            self.f = int(teile[1])
        elif teile[0] == "f":
            return f"{self.f}\n"
        elif teile[0] == "M":
            self.modus = teile[1]
        elif teile[0] == "m":
            return f"{self.modus}\n3000\n"
        elif teile[0] == "T":
            self.ptt = int(teile[1])
            self.ptt_verlauf.append((time.monotonic(), self.ptt))
        elif teile[0] == "t":
            return f"{self.ptt}\n"
        elif teile[:2] == ["L", "RFPOWER"]:
            self.leistung = float(teile[2])
        elif teile[:2] == ["l", "STRENGTH"]:
            return "-12\n"
        else:
            return "RPRT -11\n"
        return "RPRT 0\n"

    def schliessen(self):
        self.server.close()


class SoundkarteNachbau:
    """Ersatz für sounddevice: Eingang liefert ein vorgegebenes Signal, Ausgang sammelt das Abgespielte."""

    class CallbackStop(Exception):
        pass

    def __init__(self, eingang: np.ndarray | None = None, latenz_s: float | None = None):
        """`latenz_s`: der Ausgang meldet Zeitangaben wie PortAudio (DAC-Zeit = jetzt + latenz_s)."""
        self.eingang = eingang if eingang is not None else np.zeros(RATE, np.float32)
        self.latenz_s = latenz_s
        self.erster_rueckruf: float | None = None
        self.abgespielt: list[np.ndarray] = []
        self.geraete = [{"name": "X6200 USB Audio", "max_input_channels": 1, "max_output_channels": 2},
                        {"name": "MacBook Air-Lautsprecher", "max_input_channels": 0, "max_output_channels": 2}]
        self.gewaehlt: list[tuple[str, object]] = []

    def query_devices(self):
        return self.geraete

    def InputStream(self, samplerate, channels, dtype, device, blocksize, callback):  # noqa: N802
        nachbau = self
        nachbau.gewaehlt.append(("ein", device))

        class Strom:
            def __init__(self):
                self.lauf = threading.Event()

            def start(self):
                self.lauf.set()

                def faden():
                    for i in range(0, len(nachbau.eingang) - blocksize + 1, blocksize):
                        if not self.lauf.is_set():
                            return
                        callback(nachbau.eingang[i:i + blocksize, None].astype(np.float32), blocksize, None, None)
                threading.Thread(target=faden, daemon=True).start()

            def stop(self):
                self.lauf.clear()

            def close(self):
                pass
        return Strom()

    def OutputStream(self, samplerate, channels, dtype, device, blocksize, callback, finished_callback):  # noqa: N802
        nachbau = self
        nachbau.gewaehlt.append(("aus", device))

        class Strom:
            def __init__(self):
                self.lauf = threading.Event()
                self.faden = None

            def start(self):
                self.lauf.set()

                def faden():
                    try:
                        while self.lauf.is_set():
                            aus = np.zeros((blocksize, 1), np.float32)
                            zeit = None
                            if nachbau.latenz_s is not None:
                                from types import SimpleNamespace
                                jetzt = time.monotonic()
                                if nachbau.erster_rueckruf is None:
                                    nachbau.erster_rueckruf = time.time()
                                zeit = SimpleNamespace(currentTime=jetzt, outputBufferDacTime=jetzt + nachbau.latenz_s)
                            try:
                                callback(aus, blocksize, zeit, None)
                            except nachbau.CallbackStop:
                                nachbau.abgespielt.append(aus[:, 0].copy())
                                break
                            nachbau.abgespielt.append(aus[:, 0].copy())
                    finally:
                        finished_callback()
                self.faden = threading.Thread(target=faden, daemon=True)
                self.faden.start()

            def stop(self):
                self.lauf.clear()
                if self.faden and self.faden is not threading.current_thread():
                    self.faden.join(2)

            def close(self):
                pass
        return Strom()


@pytest.fixture
def rig():
    r = RigctldNachbau()
    yield r
    r.schliessen()


def _geraet(rig, sk, monkeypatch, **e):
    monkeypatch.setattr(cat, "_sd", lambda: sk)
    return cat.CatTransceiver("cat:X6200", 0.0, {"rigctld": f"127.0.0.1:{rig.port}", "starten": 0,
                                                "ton_ein": "X6200", "ton_aus": "X6200", **e})


def test_rigctld_befehle(rig):
    r = cat.Rigctld(f"127.0.0.1:{rig.port}")
    r.setze_frequenz(7_074_000.4)
    assert r.frequenz() == 7_074_000
    r.setze_modus("PKTUSB")
    assert r.modus() == ("PKTUSB", 3000)
    r.ptt(True)
    assert r.ptt_an()
    r.ptt(False)
    assert r.s_meter_db() == -12.0
    with pytest.raises(GeraeteFehler, match="refused"):
        r.anfrage("X")
    r.trennen()


def test_nicht_erreichbar_ohne_start(monkeypatch):
    d = cat.CatTransceiver("cat:X", 0.0, {"rigctld": "127.0.0.1:1", "starten": 0})
    with pytest.raises(GeraeteFehler, match="not reachable"):
        d.oeffnen()


def test_analytisch_nur_positive_frequenzen():
    t = np.arange(RATE) / RATE
    x = np.cos(2 * np.pi * 1_000 * t)
    a = cat.Analytisch()
    z = np.concatenate([a(x[i:i + 960]) for i in range(0, RATE, 960)])[4_800:]      # in Stücken, stetig
    spek = np.abs(np.fft.fft(z * np.hanning(len(z))))
    f = np.fft.fftfreq(len(z), 1 / RATE)
    assert abs(f[np.argmax(spek)] - 1_000) < 5
    neg = spek[np.argmin(np.abs(f + 1_000))]
    assert 20 * np.log10(spek.max() / neg) > 50                         # Spiegel bei −1 kHz unterdrückt
    assert abs(np.median(np.abs(z)) - 1.0) < 0.02                       # Amplitude bleibt


def test_empfang_liefert_iq_um_dial(rig, monkeypatch):
    t = np.arange(2 * RATE) / RATE
    sk = SoundkarteNachbau((0.3 * np.cos(2 * np.pi * 1_500 * t)).astype(np.float32))
    d = _geraet(rig, sk, monkeypatch)
    bloecke = []
    d.starte_empfang(14_074_000.0, RATE, bloecke.append)
    ende = time.monotonic() + 3
    while sum(len(b) for b in bloecke) < 1.5 * RATE and time.monotonic() < ende:
        time.sleep(0.01)
    d.stoppe_empfang()
    assert rig.f == 14_074_000 and rig.modus == "PKTUSB" and sk.gewaehlt[0] == ("ein", 0)
    assert bloecke[0].mitte_hz == 14_074_000.0 and bloecke[0].rate == RATE and bloecke[1].index == len(bloecke[0])
    z = np.concatenate([b.samples for b in bloecke])[RATE // 10:]
    f = np.fft.fftfreq(len(z), 1 / RATE)
    assert abs(f[np.argmax(np.abs(np.fft.fft(z)))] - 1_500) < 5        # USB-Ton bei Dial + 1,5 kHz → +1,5 kHz


def test_kanal_und_ft8_kette(rig, monkeypatch):
    """Ganze Empfangskette: Empfang mit Geräteart cat legt die Mitte auf die Dial-Frequenz."""
    from hamtoolbox.dienste.konfiguration import Geraet
    from hamtoolbox.empfang import Empfang
    t = np.arange(2 * RATE) / RATE
    sk = SoundkarteNachbau((0.3 * np.cos(2 * np.pi * 1_200 * t)).astype(np.float32))
    monkeypatch.setattr(cat, "_sd", lambda: sk)
    e = Empfang()
    e.starte(Geraet("cat:X6200", "empfang+senden", "X6200", 0.0,
                    {"rigctld": f"127.0.0.1:{rig.port}", "starten": 0, "ton_ein": "X6200"}), 7_074_000.0)
    assert e.mitte_hz == 7_074_000.0 and e.rate == RATE
    ende = time.monotonic() + 3
    while e.bloecke < 30 and time.monotonic() < ende:
        time.sleep(0.01)
    e.stoppe()
    assert e.bloecke >= 30 and rig.f == 7_074_000


def _senden(d, mitte, von, bis, ton_hz, dauer_s=0.5, kabeltest=False):
    n_ges = int(dauer_s * RATE)
    stand = {"k": 0}

    def quelle(n):
        if stand["k"] >= n_ges:
            return None
        k = np.arange(stand["k"], min(n_ges, stand["k"] + n))
        stand["k"] += len(k)
        return np.exp(2j * np.pi * ton_hz * k / RATE).astype(np.complex64)
    fertig = threading.Event()
    d.starte_senden(mitte, RATE, quelle, beim_ende=fertig.set, belegt_hz=(von, bis), kabeltest=kabeltest)
    assert fertig.wait(5)
    return n_ges


def test_senden_audio_und_ptt(rig, monkeypatch):
    sk = SoundkarteNachbau()
    d = _geraet(rig, sk, monkeypatch, pegel=0.5, leistung=0.1)
    d._dial = 14_074_000.0
    # FT8-Ton bei Dial + 1500 Hz; die Quelle liefert ihn um die Mitte 14 075 400 Hz bei +100 Hz
    n = _senden(d, 14_075_400.0, 14_075_450.0, 14_075_550.0, 100.0)
    assert rig.f == 14_074_000 and rig.modus == "PKTUSB" and rig.leistung == pytest.approx(0.1)
    assert [p for _, p in rig.ptt_verlauf] == [1, 0] and not d.sendet
    audio = np.concatenate(sk.abgespielt)
    vorlauf = int(cat.VORLAUF_S * RATE)
    assert np.all(audio[:vorlauf] == 0)
    ton = audio[vorlauf:vorlauf + n]
    f = np.fft.rfftfreq(len(ton), 1 / RATE)
    assert abs(f[np.argmax(np.abs(np.fft.rfft(ton)))] - 1_500) < 3
    assert np.max(np.abs(ton)) == pytest.approx(0.5, abs=0.01)
    assert ("aus", 0) in sk.gewaehlt


def test_sende_dial_wird_gewaehlt(rig, monkeypatch):
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch)
    d._dial = 7_074_000.0
    assert d.sende_dial(7_075_000.0, 7_075_100.0) == 7_074_000.0       # passt in den Audiobereich
    assert d.sende_dial(7_040_000.0, 7_040_100.0) == 7_038_500.0       # sonst: Signal bei ≈ 1,5 kHz Audio
    with pytest.raises(GeraeteFehler, match="too wide"):
        d.sende_dial(7_040_000.0, 7_044_000.0)


def test_kein_senden_ausserhalb_und_zu_breit(rig, monkeypatch):
    from hamtoolbox.geraete import sicherheit
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch)
    with pytest.raises(sicherheit.SendeSperre):
        d.starte_senden(10_000_000.0, RATE, lambda n: None, belegt_hz=(10_000_000.0, 10_000_100.0))
    with pytest.raises(GeraeteFehler, match="too wide"):
        d.starte_senden(144_300_000.0, RATE, lambda n: None, belegt_hz=(144_298_000.0, 144_302_000.0),
                        kabeltest=True)
    assert rig.ptt_verlauf == []
    with pytest.raises(GeraeteFehler, match="outside the amateur bands"):
        d.setze_frequenz(10_000_000.0)


def test_halt_loest_ptt(rig, monkeypatch):
    sk = SoundkarteNachbau()
    d = _geraet(rig, sk, monkeypatch)
    d._dial = 14_074_000.0
    d.starte_senden(14_075_500.0, RATE, lambda n: np.ones(n, np.complex64), belegt_hz=(14_075_450.0, 14_075_550.0))
    time.sleep(0.1)
    assert rig.ptt == 1 and d.sendet
    d.stoppe_senden()
    assert rig.ptt == 0 and not d.sendet
    d.schliessen()


def test_erzeuge_und_soundkarte_fehlt(rig, monkeypatch):
    from hamtoolbox import geraete
    d = geraete.erzeuge("cat:X6200", 0.0, {"rigctld": f"127.0.0.1:{rig.port}", "starten": 0, "ton_ein": "gibtsnicht"})
    assert isinstance(d, cat.CatTransceiver) and d.e["modell"] == 3091
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau())
    with pytest.raises(GeraeteFehler, match="not found"):
        d.starte_empfang(14_074_000.0, RATE, lambda b: None)


def test_dialog_und_einstellungen(rig, monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui import einstellungen_dialog as ed
    from hamtoolbox.ui.cat_dialog import CatDialog
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau())
    d = CatDialog("X6200", {"rigctld": f"127.0.0.1:{rig.port}", "starten": 0, "ton_ein": "X6200", "leistung": 0.05})
    assert d.modell.currentData() == 3091 and d.leistung_an.isChecked() and "X6200 USB Audio" in [
        d.ton_aus.itemText(i) for i in range(d.ton_aus.count())]
    d._testen()
    assert d.ergebnis.text().startswith("✓ 14.074000 MHz")
    w = d.werte()
    assert w["modell"] == 3091 and w["leistung"] == 0.05 and w["starten"] == 0 and d.kennung() == "cat:X6200"
    # Geräteseite: Zeile anlegen, als Text speichern und wieder lesen
    e = konfiguration.Einstellungen()
    dlg = ed.EinstellungenDialog(e)
    monkeypatch.setattr(CatDialog, "exec", lambda self: 1)
    dlg._cat()
    zeilen = [dlg.tabelle.item(r, 1).text() for r in range(dlg.tabelle.rowCount())]
    assert "cat:Xiegu X6200" in zeilen                      # neuer Transceiver heißt wie sein Modell
    r = zeilen.index("cat:Xiegu X6200")
    assert ed.verstaerkung_aus(dlg.tabelle.item(r, 4).text())["modell"] == 3091
    assert dlg.tabelle.cellWidget(r, 2).currentData() == "empfang+senden"
    for w in (d, dlg):                      # nicht erst beim Programmende von Python abräumen lassen
        w.close()
        w.deleteLater()
    QApplication.processEvents()


def test_ft8_aussendung_ueber_cat_dekodierbar(rig, monkeypatch):
    """Ganze Sendekette: Aussendung (FT8, 20 m) → CAT-Treiber → Soundkarte; das Audio dekodiert wieder."""
    from scipy import signal as sp

    from hamtoolbox.modi import sender
    from hamtoolbox.modi.ftx import FtxDecoder
    sk = SoundkarteNachbau()
    d = _geraet(rig, sk, monkeypatch)
    d._dial = 14_074_000.0
    jetzt = time.time()
    auftrag = sender.Auftrag("CQ DO6SJR JO31", "FT8", 14_074_000.0, 1_200.0,
                             jetzt + sender.VORLAUF_S - sender.STARTVERSATZ_S + 0.1, 0.9)
    fertig = threading.Event()
    a = sender.Aussendung(d, "cat", auftrag, beim_ende=lambda _a: fertig.set())
    a.starte()
    assert fertig.wait(10) and not a.fehler
    assert rig.f == 14_074_000 and [p for _, p in rig.ptt_verlauf] == [1, 0]
    audio = np.concatenate(sk.abgespielt)
    x12 = sp.resample_poly(audio, 1, 4)
    x12 = np.concatenate([x12, np.zeros(max(0, 15 * 12_000 - len(x12)))])[:15 * 12_000]
    res = FtxDecoder().dekodiere(x12, "FT8", f_max=4000)
    assert [r.text for r in res] == ["CQ DO6SJR JO31"] and abs(res[0].freq_hz - 1_200) < 3


def _quelle(stille_s: float, ton_s: float, ton_hz: float = 100.0):
    n0, n1 = int(stille_s * RATE), int((stille_s + ton_s) * RATE)
    stand = {"k": 0}

    def quelle(n):
        if stand["k"] >= n1:
            return None
        k = np.arange(stand["k"], min(n1, stand["k"] + n))
        stand["k"] += len(k)
        return np.where(k >= n0, np.exp(2j * np.pi * ton_hz * k / RATE), 0).astype(np.complex64)
    return quelle


def test_ausrichtung_nach_dac_zeit(rig, monkeypatch):
    """Ausgabe mit 300 ms Pufferverzug: das Signal (nach 1 s Stille) liegt trotzdem zur geplanten Zeit an der Buchse."""
    sk = SoundkarteNachbau(latenz_s=0.3)
    d = _geraet(rig, sk, monkeypatch)
    d._dial = 14_074_000.0
    fertig = threading.Event()
    t_vorher = time.time()
    d.starte_senden(14_075_400.0, RATE, _quelle(1.0, 0.5), beim_ende=fertig.set,
                    belegt_hz=(14_075_450.0, 14_075_550.0))
    t_nachher = time.time()
    assert fertig.wait(5)
    audio = np.concatenate(sk.abgespielt)
    erste = int(np.flatnonzero(np.abs(audio) > 1e-4)[0])
    an_buchse = sk.erster_rueckruf + 0.3 + erste / RATE          # Uhrzeit, zu der das Signal herauskommt
    ptt_t = d.ereignisse[[text for _, text in d.ereignisse].index("PTT ein (bestätigt von rigctld)")][0]
    # geplant: 1 s nach dem Start – oder, falls die PTT später kam, PTT_MINDEST_S nach der PTT
    assert t_vorher + 1.0 - 0.02 <= an_buchse <= max(t_nachher + 1.0, ptt_t + cat.PTT_MINDEST_S) + 0.03
    assert d.ausrichtung_ms is not None and d.ausrichtung_ms > 300


def test_ausrichtung_schneidet_kein_signal_ab(rig, monkeypatch):
    """Ohne Stille vor dem Signal (PSK, RTTY sofort): nichts verwerfen, das Signal beginnt so früh wie möglich."""
    sk = SoundkarteNachbau(latenz_s=0.3)
    d = _geraet(rig, sk, monkeypatch, pegel=1.0)
    d._dial = 14_074_000.0
    fertig = threading.Event()
    d.starte_senden(14_075_400.0, RATE, _quelle(0.0, 0.5), beim_ende=fertig.set,
                    belegt_hz=(14_075_450.0, 14_075_550.0))
    assert fertig.wait(5)
    audio = np.concatenate(sk.abgespielt)
    laut = np.flatnonzero(np.abs(audio) > 1e-4)
    assert abs(laut[-1] + 1 - laut[0] - int(0.5 * RATE)) < 0.002 * RATE          # ganz (Beginn: PTT-Vorlauf)


def test_aussendung_oeffnet_cat_frueher(rig, monkeypatch):
    """Aussendung mit Zeitraster öffnet ein CAT-Gerät um dessen PTT-Vorlauf früher (X6200: PTT braucht bis 1 s)."""
    from hamtoolbox.modi import sender
    d = _geraet(rig, SoundkarteNachbau(latenz_s=0.05), monkeypatch)
    d._dial = 14_074_000.0
    start = {}
    echt = d.starte_senden
    monkeypatch.setattr(d, "starte_senden", lambda *a, **k: (start.setdefault("t", time.time()), echt(*a, **k)))
    beginn = time.time() + 3.0
    auftrag = sender.Auftrag("CQ DO6SJR JO31", "FT8", 14_074_000.0, 1_200.0, beginn - sender.STARTVERSATZ_S, 0.9)
    fertig = threading.Event()
    a = sender.Aussendung(d, "cat", auftrag, beim_ende=lambda _a: fertig.set())
    a.starte()
    ende = time.time() + 5
    while "t" not in start and time.time() < ende:
        time.sleep(0.01)
    a.abbrechen()
    assert fertig.wait(5)
    # nicht zu früh (±0,1 s); später erlaubt bis 0,3 s – auf ausgelasteten CI-Rechnern startet der Faden verzögert
    vorlauf = sender.VORLAUF_S + cat.PTT_VORLAUF_S
    assert vorlauf - 0.3 <= beginn - start["t"] <= vorlauf + 0.1


def test_ptt_erst_nach_dem_ende_des_signals(rig, monkeypatch):
    """Die PTT fällt erst, wenn das Signal die Soundkarte verlassen hat (Ausgabeverzug + Nachlauf)."""
    sk = SoundkarteNachbau(latenz_s=0.2)
    d = _geraet(rig, sk, monkeypatch, pegel=1.0)
    d._dial = 14_074_000.0
    fertig = threading.Event()
    d.starte_senden(14_075_400.0, RATE, _quelle(0.0, 0.5), beim_ende=fertig.set,
                    belegt_hz=(14_075_450.0, 14_075_550.0))
    assert fertig.wait(5)
    audio = np.concatenate(sk.abgespielt)
    letzte = int(np.flatnonzero(np.abs(audio) > 1e-4)[-1])
    stille = (len(audio) - letzte) / RATE                   # nach dem Signal noch ausgegebene Stille
    assert stille >= 0.2 + cat.NACHLAUF_S - 0.03
    assert [p for _, p in rig.ptt_verlauf] == [1, 0]


def test_signal_fruehestens_kurz_nach_ptt(rig, monkeypatch):
    """Signal sollte sofort beginnen: es kommt erst PTT_MINDEST_S nach der bestätigten PTT, und vollständig."""
    sk = SoundkarteNachbau(latenz_s=0.05)
    d = _geraet(rig, sk, monkeypatch, pegel=1.0)
    d._dial = 14_074_000.0
    fertig = threading.Event()
    d.starte_senden(14_075_400.0, RATE, _quelle(0.0, 0.5), beim_ende=fertig.set,
                    belegt_hz=(14_075_450.0, 14_075_550.0))
    assert fertig.wait(10)
    ptt_t = d.ereignisse[[text for _, text in d.ereignisse].index("PTT ein (bestätigt von rigctld)")][0]
    audio = np.concatenate(sk.abgespielt)
    laut = np.flatnonzero(np.abs(audio) > 1e-4)
    an_buchse = sk.erster_rueckruf + 0.05 + laut[0] / RATE       # Uhrzeit des ersten Signals (Probenposition)
    assert an_buchse - ptt_t >= cat.PTT_MINDEST_S - 0.03
    assert any("verschoben" in text for _, text in d.ereignisse)
    assert abs(laut[-1] - laut[0] + 1 - int(0.5 * RATE)) < 0.002 * RATE              # nichts abgeschnitten


def test_sendezustand_wird_waehrend_des_sendens_abgefragt(rig, monkeypatch):
    """Während der PTT fragt der Treiber regelmäßig „t“ ab (X6200 bricht sonst nach ≈ 10 s ab)."""
    monkeypatch.setattr(cat, "PTT_HALTEN_S", 0.05)
    sk = SoundkarteNachbau()
    d = _geraet(rig, sk, monkeypatch)
    d._dial = 14_074_000.0
    d.starte_senden(14_075_500.0, RATE, lambda n: np.ones(n, np.complex64), belegt_hz=(14_075_450.0, 14_075_550.0))
    ende = time.time() + 5                              # langsame CI-Rechner: warten, bis drei Abfragen da sind
    while sum(1 for b in rig.befehle if b == "t") < 3 and time.time() < ende:
        time.sleep(0.05)
    abfragen = sum(1 for b in rig.befehle if b == "t")
    rig.ptt = 0                                         # Transceiver hört von selbst auf
    time.sleep(0.2)
    d.stoppe_senden()
    assert abfragen >= 3
    assert any("von sich aus beendet" in text for _, text in d.ereignisse)


def test_empfangspegel_und_uebersteuerung(rig, monkeypatch):
    """Spitzenpegel und übersteuerte Proben im Empfang (Grundlage der Pegelwarnung)."""
    t = np.arange(RATE) / RATE
    sk = SoundkarteNachbau(np.clip(1.2 * np.cos(2 * np.pi * 1_000 * t), -1.0, 1.0).astype(np.float32))
    d = _geraet(rig, sk, monkeypatch)
    d.starte_empfang(14_074_000.0, RATE, lambda b: None)
    ende = time.monotonic() + 3
    while d.rx_proben < 0.9 * RATE and time.monotonic() < ende:
        time.sleep(0.01)
    d.stoppe_empfang()
    assert d.rx_spitze == pytest.approx(1.0) and d.rx_uebersteuert > 0.1 * d.rx_proben


def test_frequenz_am_geraet_wird_gemeldet(rig, monkeypatch):
    """Drehknopf: der Treiber meldet die neue Frequenz; außerhalb der Bänder gibt er keine Empfangsdaten weiter."""
    monkeypatch.setattr(cat, "FOLGEN_S", 0.05)
    t = np.arange(4 * RATE) / RATE
    sk = SoundkarteNachbau((0.1 * np.cos(2 * np.pi * 1_000 * t)).astype(np.float32))
    d = _geraet(rig, sk, monkeypatch)
    gemeldet = []
    d.bei_frequenz = gemeldet.append
    bloecke = []
    d.starte_empfang(14_074_000.0, RATE, bloecke.append)
    time.sleep(0.2)
    rig.f = 14_080_000                                   # am Gerät gedreht (im Band)
    ende = time.monotonic() + 2
    while not gemeldet and time.monotonic() < ende:
        time.sleep(0.01)
    assert gemeldet == [14_080_000.0] and d._dial == 14_080_000.0 and not d.ausserhalb
    rig.f = 10_000_000                                   # außerhalb der Amateurbänder
    ende = time.monotonic() + 2
    while len(gemeldet) < 2 and time.monotonic() < ende:
        time.sleep(0.01)
    time.sleep(0.1)
    n = len(bloecke)
    time.sleep(0.3)
    d.stoppe_empfang()
    assert gemeldet[-1] == 10_000_000.0 and d.ausserhalb and len(bloecke) == n      # keine Blöcke mehr
    assert d._dial == 14_080_000.0                                                    # Mitte bleibt im Band


def test_app_folgt_der_frequenz(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    e.sitzung.band = "15 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    f.kopf.modus.setCurrentText("FT8")
    assert f.kopf.aktuelles_band.name == "15 m"
    f._cat_folgen(21_076_000.0)                                   # gleiches Band: nur Dial
    assert f.kopf.aktuelles_band.name == "15 m" and abs(f._dial_hz() - 21_076_000.0) < 1
    f._cat_folgen(14_074_000.0)                                   # anderes Band: FT8-Eintrag auf 20 m
    assert f.kopf.aktuelles_band.name == "20 m" and abs(f._dial_hz() - 14_074_000.0) < 1
    f._cat_folgen(10_000_000.0)                                   # außerhalb: nicht folgen
    assert f.kopf.aktuelles_band.name == "20 m" and abs(f._dial_hz() - 14_074_000.0) < 1
    assert "outside the amateur bands" in f.statusBar().currentMessage()
    f.close()


def test_empfangsmodus_hoeren_und_daten(rig, monkeypatch):
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch)
    d.setze_empfangsmodus("LSB", 2700)
    d.starte_empfang(7_100_000.0, RATE, lambda b: None)
    assert rig.modus == "LSB" and "M LSB 2700" in rig.befehle
    d.setze_empfangsmodus("AM", 6000)                      # während des Empfangs: sofort
    assert rig.modus == "AM"
    d.setze_empfangsmodus(None)
    assert rig.modus == "PKTUSB"
    d.stoppe_empfang()


def test_app_hoerbetrieb_ueber_cat(rig, monkeypatch):
    """Hörbetrieb LSB über einen CAT-Transceiver: Gerät auf LSB, HAM Operator Toolbox reicht das Audio durch; FT8 → USB-D."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau(np.zeros(20 * RATE, np.float32)))
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    e.geraete = [konfiguration.Geraet("cat:X6200", "empfang+senden", "X6200", 0.0,
                                      {"rigctld": f"127.0.0.1:{rig.port}", "starten": 0, "ton_ein": "X6200",
                                       "ton_aus": "X6200"})]
    e.sitzung.empfaenger = "cat:X6200"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    f.kopf.modus.setCurrentText("Listen")
    for i in range(f.kopf.band.count()):
        if f.kopf.band.itemText(i).startswith("40 m LSB"):
            f.kopf.band.setCurrentIndex(i)
            break
    assert f.kopf.aktuelles_band.modus.upper() == "LSB"
    f._empfang(True)
    try:
        assert rig.modus == "LSB" and f._hoer is not None and f._hoer.art == "USB"
        assert abs(rig.f - f._dial_hz()) < 2
        f.kopf.modus.setCurrentText("FT8")                    # Datenbetrieb: zurück auf USB-D
        assert rig.modus == "PKTUSB"
    finally:
        f._empfang(False)
        f.close()


def test_s_stufen():
    assert cat.s_stufe(0) == "S9" and cat.s_stufe(-22) == "S5" and cat.s_stufe(-60) == "S0"
    assert cat.s_stufe(20) == "S9+20"


def test_app_zeigt_s_meter_und_warnt_bei_uebersteuerung(rig, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    monkeypatch.setattr(cat, "FOLGEN_S", 0.05)
    t = np.arange(20 * RATE) / RATE
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau((0.05 * np.cos(2 * np.pi * 1_000 * t)).astype(np.float32)))
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    e.geraete = [konfiguration.Geraet("cat:X6200", "empfang+senden", "X6200", 0.0,
                                      {"rigctld": f"127.0.0.1:{rig.port}", "starten": 0, "ton_ein": "X6200"})]
    e.sitzung.empfaenger = "cat:X6200"
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    f._empfang(True)
    try:
        ende = time.monotonic() + 3
        while f.empfang.geraet.s_meter_db is None and time.monotonic() < ende:
            time.sleep(0.02)
        f._cat_anzeigen()
        assert f._cat_anzeige.isVisibleTo(f) and f._cat_anzeige.text() == "X6200 S7 (-12 dB)"
        f.empfang.geraet.rx_uebersteuert += 10                       # Empfangsaudio übersteuert
        f._cat_anzeigen()
        assert "clipping" in f._cat_anzeige.text()
    finally:
        f._empfang(False)
        f._cat_anzeigen()
        assert not f._cat_anzeige.isVisibleTo(f)
        f.close()
        app.processEvents()


def test_dial_vorschlag_des_bandeintrags(rig, monkeypatch):
    """Senden ohne vorherigen Empfang: der Treiber nimmt die Dial des Bandeintrags, wenn das Signal hineinpasst."""
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch)
    assert d.sende_dial(14_101_200.0, 14_101_400.0) == 14_099_800.0          # ohne Vorschlag: selbst gewählt
    d.dial_vorschlagen(14_099_600.0)
    assert d.sende_dial(14_101_200.0, 14_101_400.0) == 14_099_600.0          # Töne 1600/1800 Hz wie im Bandplan
    assert d.sende_dial(14_110_000.0, 14_110_100.0) == 14_108_500.0          # passt nicht: wieder selbst gewählt


def test_aussendung_gibt_dial_vor(rig, monkeypatch):
    from hamtoolbox.modi import sender
    sk = SoundkarteNachbau()
    d = _geraet(rig, sk, monkeypatch)
    assert d.sende_dial(14_075_650.0, 14_075_800.0) == 14_074_200.0          # ohne Vorschlag: andere Dial
    auftrag = sender.Auftrag("CQ DO6SJR JO31", "FT8", 14_074_000.0, 1_700.0,
                             time.time() + sender.VORLAUF_S + cat.PTT_VORLAUF_S - sender.STARTVERSATZ_S + 0.1, 0.9)
    fertig = threading.Event()
    a = sender.Aussendung(d, "cat", auftrag, beim_ende=lambda _a: fertig.set())
    a.starte()
    assert fertig.wait(15) and not a.fehler
    assert rig.f == 14_074_000                                                # Dial des Auftrags, nicht 14,074200


def test_rigctld_ohne_shell_path(monkeypatch, tmp_path):
    """Aus Dock/Finder gestartet fehlt /opt/homebrew/bin im PATH: rigctld wird trotzdem gefunden."""
    prog = tmp_path / "rigctld"
    prog.write_text("#!/bin/sh\n")
    prog.chmod(0o755)
    from hamtoolbox import nativ
    monkeypatch.setattr(nativ, "NATIV", tmp_path / "leer")         # ohne mitgeliefertes rigctld (Anwenderpaket)
    monkeypatch.setenv("PATH", str(tmp_path / "leer"))          # ohne Homebrew-Ordner (und ohne rigctld des Systems)
    monkeypatch.setattr(cat, "SUCHORDNER", (str(tmp_path),))
    assert cat.programm_pfad("rigctld") == str(prog)
    monkeypatch.setattr(cat, "SUCHORDNER", ())
    assert cat.programm_pfad("rigctld") is None


def test_mitgeliefertes_rigctld_zuerst(monkeypatch, tmp_path):
    """Windows-Paket: rigctld.exe liegt in _native und hat Vorrang vor PATH und Homebrew."""
    from hamtoolbox import nativ
    mit = tmp_path / "_native"
    mit.mkdir()
    prog = mit / ("rigctld.exe" if sys.platform == "win32" else "rigctld")
    prog.write_text("")
    monkeypatch.setattr(nativ, "NATIV", mit)
    monkeypatch.setattr(cat, "SUCHORDNER", ())
    assert cat.programm_pfad("rigctld") == str(prog)


class ProzessNachbau:
    def __init__(self):
        self.beendet = False

    def terminate(self):
        self.beendet = True

    def wait(self, _t=None):
        return 0

    def kill(self):
        self.beendet = True


def _selbststart(rig, monkeypatch, richtig: str | None):
    """rigctld-Start nachbauen: am Port `richtig` antwortet der Transceiver, sonst nicht."""
    prozesse = []

    def starten(modell, port, baud, adresse):
        rig.stumm = port != richtig
        prozesse.append(ProzessNachbau())
        return prozesse[-1]
    monkeypatch.setattr(cat, "rigctld_starten", starten)
    monkeypatch.setattr(cat, "port_suchen", lambda modell, baud, ports=None, ausser="": richtig)
    d = cat.CatTransceiver("cat:X6200", 0.0, {"rigctld": f"127.0.0.1:{rig.port}", "starten": 1,
                                              "port": "/dev/cu.usbmodem11"})
    d.rig.timeout = 0.3
    return d, prozesse


def test_falscher_port_wird_selbst_korrigiert(rig, monkeypatch):
    """Benutzerweg: im Dialog stand der falsche Port – der Treiber findet den richtigen, rigctld hängt nicht."""
    monkeypatch.setattr(cat, "_verbinden", _erst_nach_start(rig))
    d, prozesse = _selbststart(rig, monkeypatch, "/dev/cu.usbmodem13")
    d.oeffnen()
    assert d.e["port"] == "/dev/cu.usbmodem13" and d.port_korrigiert == "/dev/cu.usbmodem13"
    assert prozesse[0].beendet and not prozesse[1].beendet          # rigctld am falschen Port beendet
    d.schliessen()
    assert prozesse[1].beendet


def test_kein_transceiver_klare_meldung_und_nichts_haengt(rig, monkeypatch):
    monkeypatch.setattr(cat, "_verbinden", _erst_nach_start(rig))
    d, prozesse = _selbststart(rig, monkeypatch, None)
    with pytest.raises(GeraeteFehler, match="does not answer on /dev/cu.usbmodem11"):
        d.oeffnen()
    assert all(p.beendet for p in prozesse) and d.rig._sock is None


def _erst_nach_start(rig):
    """Verbindung zu rigctld erst möglich, nachdem es „gestartet“ wurde (wie in echt)."""
    echt = socket.create_connection

    def verbinden(adresse, timeout=None):
        if not hasattr(rig, "stumm"):
            raise ConnectionRefusedError("rigctld läuft noch nicht")
        return echt(adresse, timeout=timeout)
    return verbinden


def test_app_speichert_korrigierten_port(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    e.geraete = [konfiguration.Geraet("cat:X6200", "empfang+senden", "X6200", 0.0, {"port": "/dev/cu.usbmodem11"})]
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False

    class Geraet:
        port_korrigiert = "/dev/cu.usbmodem13"
    g = Geraet()
    f._cat_port_uebernehmen(g, "cat:X6200")
    assert e.geraet("cat:X6200").verstaerkung["port"] == "/dev/cu.usbmodem13" and g.port_korrigiert is None
    assert konfiguration.lade().geraet("cat:X6200").verstaerkung["port"] == "/dev/cu.usbmodem13"   # gespeichert
    assert "serial port saved" in f.statusBar().currentMessage()
    f.close()


def test_dialog_sucht_port_selbst(monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.ui import cat_dialog
    monkeypatch.setattr(cat_dialog, "port_suchen", lambda modell, baud: "/dev/cu.usbmodem13")
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau())
    d = cat_dialog.CatDialog()
    assert d.port.currentText() == ""                              # kein ungeprüfter Vorschlag
    ende = time.monotonic() + 3
    while d.port.currentText() != "/dev/cu.usbmodem13" and time.monotonic() < ende:
        app.processEvents()
        time.sleep(0.02)
    assert d.port.currentText() == "/dev/cu.usbmodem13" and "answers" in d.ergebnis.text()
    d.close()
    d.deleteLater()
    app.processEvents()


class _Port:
    def __init__(self, device, vid=None):
        self.device, self.vid = device, vid


def _comports(monkeypatch, ports):
    from serial.tools import list_ports
    monkeypatch.setattr(list_ports, "comports", lambda: ports)


def test_ports_windows(monkeypatch):
    """Windows: COM-Ports; USB (mit Kennung) zuerst, natürlich sortiert (COM9 vor COM10)."""
    _comports(monkeypatch, [_Port("COM1"), _Port("COM10", 0x1A86), _Port("COM9", 0x1A86), _Port("COM3", 0x10C4)])
    assert cat.usb_ports() == ["COM3", "COM9", "COM10"]
    assert cat.alle_ports() == ["COM3", "COM9", "COM10", "COM1"]
    assert cat.ist_usb("COM10") and not cat.ist_usb("COM1")


def test_ports_linux(monkeypatch):
    _comports(monkeypatch, [_Port("/dev/ttyS0"), _Port("/dev/ttyUSB1", 0x1A86), _Port("/dev/ttyUSB0", 0x1A86),
                            _Port("/dev/ttyACM0", 0x303A)])
    assert cat.usb_ports() == ["/dev/ttyACM0", "/dev/ttyUSB0", "/dev/ttyUSB1"]
    assert cat.alle_ports()[-1] == "/dev/ttyS0"


def test_ports_macos_wie_bisher(monkeypatch):
    """macOS: interne Ports ausgeblendet, Bluetooth-Lautsprecher hinten, USB auch ohne Kennung am Namen erkannt."""
    _comports(monkeypatch, [_Port("/dev/cu.debug-console"), _Port("/dev/cu.Bluetooth-Incoming-Port"),
                            _Port("/dev/cu.DenonDHT-S217"), _Port("/dev/cu.usbmodem13"), _Port("/dev/cu.usbmodem11")])
    assert cat.alle_ports() == ["/dev/cu.usbmodem11", "/dev/cu.usbmodem13", "/dev/cu.DenonDHT-S217"]
    assert cat.usb_ports() == ["/dev/cu.usbmodem11", "/dev/cu.usbmodem13"]


def test_suchreihenfolge_zweiter_port_zuerst_auch_ueber_10():
    """Doppel-Schnittstelle (X6200, CAT auf dem zweiten Port): der höhere Port zuerst – auch bei COM9/COM10."""
    assert cat.suchreihenfolge(["COM9", "COM10"]) == ["COM10", "COM9"]
    assert cat.suchreihenfolge(["/dev/cu.usbmodem11", "/dev/cu.usbmodem13"]) == ["/dev/cu.usbmodem13",
                                                                                  "/dev/cu.usbmodem11"]


LISTE = """ Rig #  Mfg                    Model                   Version         Status      Macro
     1  Hamlib                 Dummy                   20240709.0      Stable      RIG_MODEL_DUMMY
  1051  Yaesu                  FTX-1                   20251224.0      Beta        RIG_MODEL_FTX1
  3073  Icom                   IC-7300                 20240525.0      Stable      RIG_MODEL_IC7300
  3091  Xiegu                  X6200                   20250517.1      Stable      RIG_MODEL_X6200
 29001  ADAT www.adat.ch       ADT-200A                20191206.0      Stable      RIG_MODEL_ADT_200A
"""


def test_modellliste_aus_hamlib():
    m = cat.modellliste_lesen(LISTE)
    assert m == {1: "Hamlib Dummy", 1051: "Yaesu FTX-1", 3073: "Icom IC-7300", 3091: "Xiegu X6200",
                 29001: "ADAT www.adat.ch ADT-200A"}


def test_modellliste_ohne_rigctld_ist_notliste(monkeypatch):
    monkeypatch.setattr(cat, "_MODELL_CACHE", None)
    monkeypatch.setattr(cat, "programm_pfad", lambda name: None)
    assert cat.hamlib_modelle() == dict(sorted(cat.MODELLE.items(), key=lambda kv: (kv[1].lower(), kv[0])))
    monkeypatch.setattr(cat, "_MODELL_CACHE", None)


def test_dialog_alle_modelle_und_suche(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.ui import cat_dialog
    monkeypatch.setattr(cat, "_MODELL_CACHE", None)
    monkeypatch.setattr(cat, "hamlib_modelle", lambda: dict(sorted(cat.modellliste_lesen(LISTE).items(),
                                                                    key=lambda kv: kv[1].lower())))
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau())
    d = cat_dialog.CatDialog(werte={"port": "COM3"})
    assert d.modell.count() == 5 and d.modell.currentText() == "Xiegu X6200 (3091)"
    assert d.name.text() == "Xiegu X6200"                        # neuer Transceiver: Name folgt dem Modell
    d.modell.setCurrentIndex(d.modell.findData(1051))
    assert d.werte()["modell"] == 1051 and d.name.text() == "Yaesu FTX-1"
    d.name.setText("Mein FTX-1")
    d.name.textEdited.emit("Mein FTX-1")
    d.modell.setCurrentIndex(d.modell.findData(3073))
    assert d.name.text() == "Mein FTX-1"                         # eigener Name bleibt
    for eingabe, nr in (("ftx-1", 1051), ("7300", 3073), ("1051", 1051), ("3091 – Xiegu X6200", 3091),
                        ("Yaesu FTX-1 (1051)", 1051), ("gibt es nicht", 3091)):
        d.modell.setEditText(eingabe)
        assert d.werte()["modell"] == nr, eingabe
    d.close()


def test_dialog_sucht_nach_modellwechsel_neu(monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.ui import cat_dialog
    gesucht = []

    def suchen(modell, baud):
        gesucht.append(modell)
        return "COM7" if modell == 1051 else None
    monkeypatch.setattr(cat, "hamlib_modelle", lambda: cat.modellliste_lesen(LISTE))
    monkeypatch.setattr(cat_dialog, "port_suchen", suchen)
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau())
    d = cat_dialog.CatDialog()
    d.modell.setCurrentIndex(d.modell.findData(1051))
    ende = time.monotonic() + 3
    while d.port.currentText() != "COM7" and time.monotonic() < ende:
        app.processEvents()
        time.sleep(0.02)
    assert d.port.currentText() == "COM7" and gesucht[0] == 3091 and gesucht[-1] == 1051
    d.close()
    d.deleteLater()
    app.processEvents()


def test_dialog_modell_fehlt_im_hamlib(monkeypatch):
    """Älteres Hamlib (Ubuntu 24.04) kennt den X6200 nicht: das eingestellte Modell bleibt trotzdem gewählt."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.ui import cat_dialog
    ohne = {k: v for k, v in cat.modellliste_lesen(LISTE).items() if k != 3091}
    monkeypatch.setattr(cat, "hamlib_modelle", lambda: dict(sorted(ohne.items(), key=lambda kv: kv[1].lower())))
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau())
    d = cat_dialog.CatDialog(werte={"port": "COM3"})
    assert d.modell.currentData() == 3091 and d.modell.currentText() == "Xiegu X6200 (3091)"
    assert d.werte()["modell"] == 3091 and d.name.text() == "Xiegu X6200"
    d2 = cat_dialog.CatDialog(werte={"port": "COM3", "modell": 9999})
    assert d2.werte()["modell"] == 9999 and d2.modell.currentText() == "Hamlib model 9999 (9999)"
    d.close()
    d2.close()
