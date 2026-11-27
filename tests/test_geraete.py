import queue
import struct
import threading
import time

import numpy as np
import pytest

from hamtoolbox.dsp.spektrum import Spektrum
from hamtoolbox.geraete import erzeuge, esp32c5, sicherheit
from hamtoolbox.geraete.basis import IqBlock, Zeitbezug
from hamtoolbox.geraete.datei import DateiQuelle, DateiSenke, lade_iq


def ton(n, f, rate, a=0.5):
    return (a * np.exp(2j * np.pi * f / rate * np.arange(n))).astype(np.complex64)


def test_sicherheit():
    sicherheit.pruefe(2_320_100_000, 2_320_090_000, 2_320_110_000)
    with pytest.raises(sicherheit.SendeSperre):
        sicherheit.pruefe(2_500_000_000, 2_500_000_000, 2_500_001_000)
    # Spiegel unterhalb der Bandkante
    with pytest.raises(sicherheit.SendeSperre):
        sicherheit.pruefe(2_320_010_000, 2_320_010_000, 2_320_030_000)
    # Durchlassbereich: Signal und Spiegel im Band, aber das Filter reicht unter 2320 MHz (Lage vom 23.11.)
    sicherheit.pruefe(2_320_191_500, 2_320_091_450, 2_320_091_680)
    with pytest.raises(sicherheit.SendeSperre):
        sicherheit.pruefe(2_320_191_500, 2_320_091_450, 2_320_091_680, durchlass_hz=1_750_000)
    sicherheit.pruefe(2_320_900_000, 2_320_091_450, 2_320_091_680, durchlass_hz=1_750_000)
    assert sicherheit.sendemitte(2_320_091_450, 2_320_091_680, 2_320_191_500, 1_750_000) == 2_320_900_000


def test_zeitbezug_nimmt_kleinsten_verzug():
    z = Zeitbezug(1000.0)
    z.melde(1000, 101.5)   # Block bis Index 1000 kam um 101,5 an → t0 ≤ 100,5
    z.melde(2000, 102.2)   # schneller angekommen → t0 ≤ 100,2
    assert z.utc(0) == pytest.approx(100.2)


def test_datei_senke_und_quelle(tmp_path):
    rate = 48_000.0
    x = ton(48_000, 1000, rate)
    pos = [0]

    def quelle(n):
        if pos[0] >= len(x):
            return None
        t = x[pos[0]:pos[0] + n]
        pos[0] += n
        return t

    fertig = threading.Event()
    senke = DateiSenke(f"datei:{tmp_path / 'probe'}")
    senke.starte_senden(2_320_065_000, rate, quelle, fertig.set)
    assert fertig.wait(5)
    y, r, f = lade_iq(tmp_path / "probe.sigmf-meta")
    assert r == rate and f == 2_320_065_000 and np.allclose(x, y, atol=1e-6)

    bloecke: queue.Queue = queue.Queue()
    q = DateiQuelle(f"datei:{tmp_path / 'probe.sigmf-meta'}?schleife=0", echtzeit=False)
    q.starte_empfang(0, 0, bloecke.put)
    time.sleep(0.5)
    q.stoppe_empfang()
    gesamt = []
    while not bloecke.empty():
        gesamt.append(bloecke.get())
    assert sum(len(b) for b in gesamt) == len(x)
    assert gesamt[1].index == len(gesamt[0].samples)


def test_datei_cs8_braucht_rate(tmp_path):
    (tmp_path / "a.cs8").write_bytes(bytes(100))
    with pytest.raises(Exception, match="Sample rate"):
        DateiQuelle(f"datei:{tmp_path / 'a.cs8'}").oeffnen()
    q = erzeuge(f"datei:{tmp_path / 'a.cs8'}?rate=2000000&f=2320000000")
    q.oeffnen()
    assert q.rate == 2e6 and q.mitte_hz == 2.32e9


def test_spektrum_findet_ton():
    rate = 250_000.0
    s = Spektrum(fft=4096, zeilen_pro_s=10)
    s.verarbeite(IqBlock(ton(250_000, 31_250, rate), 0, rate, 2.32e9, 0.0))
    zeilen = s.abholen()
    assert len(zeilen) >= 9
    achse = s.frequenzachse(2.32e9, rate)
    spitze = achse[np.argmax(zeilen[-1].db)]
    assert abs(spitze - (2.32e9 + 31_250)) < rate / 4096
    assert -10 < zeilen[-1].db.max() < 0  # Amplitude 0,5 → −6 dBFS


# --- nachgebildeter ESP32-C5 ---------------------------------------------------------------------

class NachgebildeterC5(esp32c5.Verbindung):
    """Beantwortet Anfragen wie die Firmware und liefert im Empfangsmodus Blöcke mit einem Ton."""

    def __init__(self, luecke_bei: int | None = None):
        self.raus = bytearray()
        self.lock = threading.Lock()
        self.modus = 0
        self.index = 0
        self.luecke_bei = luecke_bei
        self.freq = 0
        self.tx_sitzungen = 0

    def write(self, data: bytes) -> None:
        pos = 0
        while pos + esp32c5.HDR.size <= len(data):
            magic, req, flags, wert, laenge, _ = esp32c5.HDR.unpack_from(data, pos)
            nutz = data[pos + esp32c5.HDR.size:pos + esp32c5.HDR.size + laenge]
            pos += esp32c5.HDR.size + laenge
            if magic != esp32c5.SER_MAGIC or req in (0, esp32c5.SER_TX_DATA):
                continue
            antwort = b""
            if req == esp32c5.REQ["GET_INFO"]:
                antwort = esp32c5.INFO.pack(1380209477, 1, 72, b"osmosdr_serial 0.2.0", 100_000_000,
                                            6_000_000_000, 250_000, 5, 78, 15, 4096, 32767, 0)
            elif req == esp32c5.REQ["SET_MODE"]:
                self.modus = wert
                if wert == 2:
                    self.tx_sitzungen += 1
            elif req == esp32c5.REQ["SET_FREQ"]:
                self.freq = struct.unpack("<Q", nutz)[0]
            elif req == esp32c5.REQ["GET_STATS"]:
                werte = [0] * len(esp32c5.STATS_NAMEN)
                werte[esp32c5.STATS_NAMEN.index("tx_sessions")] = self.tx_sitzungen
                antwort = esp32c5.STATS.pack(*werte)
            elif req == esp32c5.REQ["GET_CAL"]:
                antwort = esp32c5.CAL_HDR.pack(0, 0, 315, 0, 0, 0).ljust(esp32c5.CAL_SIZE, b"\0")
            with self.lock:
                self.raus += esp32c5.HDR.pack(esp32c5.SER_MAGIC, req, 0, 0, len(antwort), 0) + antwort

    def read(self, n: int) -> bytes:
        if self.modus == 1:
            n_s = (esp32c5.BLOCK_BYTES - esp32c5.BLK.size) // 2
            if self.luecke_bei is not None and self.index == self.luecke_bei:
                self.index += 500  # verlorene Samples
            ph = 2 * np.pi * 0.1 * np.arange(self.index, self.index + n_s)
            v = np.empty(2 * n_s, np.int8)
            v[0::2], v[1::2] = np.round(60 * np.cos(ph)), np.round(60 * np.sin(ph))
            blk = esp32c5.BLK.pack(esp32c5.BLOCK_MAGIC, 0, n_s, self.index) + v.tobytes()
            self.index += n_s
            with self.lock:
                self.raus += b"\x99" + blk  # ein Störbyte vorweg: Neusynchronisation prüfen
            time.sleep(0.002)
        with self.lock:
            d, self.raus = bytes(self.raus[:n]), self.raus[n:]
        if not d:
            time.sleep(0.005)
        return d

    def close(self) -> None:
        pass


def test_esp32c5_empfang_und_luecken():
    nach = NachgebildeterC5(luecke_bei=2040 * 3)
    c5 = esp32c5.ESP32C5("esp32c5:sim", ppm=1.0, verbindung=nach)
    c5.oeffnen()
    assert c5.info.firmware == "osmosdr_serial 0.2.0"
    assert c5.temperatur() == pytest.approx(31.5)
    bloecke: list[IqBlock] = []
    c5.starte_empfang(2_320_065_000, 250_000, bloecke.append)
    assert nach.freq == round(2_320_065_000 / (1 + 1e-6))  # ppm-Ausgleich
    time.sleep(0.3)
    c5.stoppe_empfang()
    c5.schliessen()
    assert len(bloecke) > 5
    assert bloecke[0].t_utc is not None
    lueckenhaft = [b for b in bloecke if b.luecke]
    assert len(lueckenhaft) == 1 and lueckenhaft[0].index == 2040 * 3 + 500
    assert abs(np.abs(bloecke[0].samples).mean() - 60 / 128) < 0.02


def test_esp32c5_senden_mit_bandsperre():
    c5 = esp32c5.ESP32C5("esp32c5:sim", verbindung=NachgebildeterC5())
    with pytest.raises(sicherheit.SendeSperre):
        c5.starte_senden(2_500_000_000, 125_000, lambda n: None)


def test_kanal_stetig_und_unabhaengig_von_bloecken():
    from hamtoolbox.dsp.kanal import AUSGANG, Kanal
    rate = 250_000.0
    dial = 2_320_065_000.0
    mitte = dial - 25_000
    x = ton(250_000, 25_000 + 1500, rate)  # Signal bei Dial + 1500 Hz
    ergebnisse = []
    for groesse in (2040, 16384):
        k = Kanal(dial)
        for i in range(0, len(x), groesse):
            k.verarbeite(IqBlock(x[i:i + groesse], i, rate, mitte, None))
        ergebnisse.append(k.abholen())
    a, b = ergebnisse
    n = min(len(a), len(b))
    assert n > 0.9 * AUSGANG
    assert np.allclose(a[:n], b[:n], atol=1e-4)
    # Ton bei +1500 Hz, stetig (Phasenzuwachs konstant)
    dphi = np.angle(a[200:n] * np.conj(a[199:n - 1]))
    assert np.allclose(dphi, 2 * np.pi * 1500 / AUSGANG, atol=1e-3)


def test_empfangsmitte_bleibt_im_amateurband():
    for dial in (1_840_000, 3_573_000, 5_357_000, 7_074_000, 10_136_000, 14_074_000, 18_100_000, 21_074_000,
                 24_915_000, 28_074_000, 50_313_000, 70_154_000, 144_174_000, 432_174_000, 1_296_174_000,
                 2_320_065_000, 5_760_065_000):
        m = sicherheit.empfangsmitte(dial, 300_000)
        band = sicherheit.amateurband(dial)
        assert band[0] <= m <= band[1], dial
        assert not dial - 1_000 <= m <= dial + 3_000, dial      # Gleichanteil nicht im Nutzbereich
    assert sicherheit.empfangsmitte(739_540_000, 300_000) == 739_840_000   # LNB-ZF: kein Amateurband


def test_kabeltest_freigabe():
    # 20 m FT8 über Kabel: Mitte und Signal im Amateurband, Filterbreite egal
    m = sicherheit.sendemitte(14_075_450, 14_075_550, 14_175_500, 1_750_000, kabeltest=True)
    assert m == 14_175_500
    sicherheit.pruefe(m, 14_075_450, 14_075_550, 1_750_000, kabeltest=True)
    m30 = sicherheit.sendemitte(10_137_450, 10_137_550, 10_237_500, 1_750_000, kabeltest=True)
    assert 10_100_000 <= m30 <= 10_150_000
    m60 = sicherheit.sendemitte(5_358_450, 5_358_550, 5_458_500, 1_750_000, kabeltest=True)
    assert 5_351_500 <= m60 <= 5_366_500 and abs(m60 - 5_358_500) >= 2_000
    with pytest.raises(sicherheit.SendeSperre):     # ohne Kabeltest: nicht genehmigt
        sicherheit.pruefe(m, 14_075_450, 14_075_550, 1_750_000)
    with pytest.raises(sicherheit.SendeSperre):     # auch im Kabeltest nur Amateurbänder
        sicherheit.sendemitte(14_500_000, 14_500_100, 14_600_000, 1_750_000, kabeltest=True)


def test_kabeltest_bevorzugt_ganzen_durchlass_im_band():
    """Wo das Band breit genug ist (13 cm, 2 m), liegt auch im Kabeltest der ganze Filterbereich im Band."""
    for sig, band in ((2_320_066_500, (2_320_000_000, 2_450_000_000)), (144_175_500, (144_000_000, 146_000_000))):
        m = sicherheit.sendemitte(sig - 50, sig + 100, sig + 100_000, 1_750_000, kabeltest=True)
        assert band[0] <= m - 875_000 and m + 875_000 <= band[1]
