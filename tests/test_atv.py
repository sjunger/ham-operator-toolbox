"""AM-/FM-ATV: PAL-FBAS, Modulation, Empfang, Bandplan und Senden über die Datei-Senke."""

import numpy as np
import pytest

from hamtoolbox.geraete import bandplan as bp
from hamtoolbox.modi.atv import pal
from hamtoolbox.modi.atv.modulation import AM, FM, AtvParameter, Demodulator, Modulator


def _bild(breite: int) -> np.ndarray:
    yy, xx = np.mgrid[0:576, 0:breite]
    b = np.zeros((576, breite, 3), np.uint8)
    b[..., 0] = xx * 255 // breite
    b[..., 1] = yy * 255 // 575
    b[..., 2] = ((xx // 40 + yy // 40) % 2) * 200
    return b


def _luma(b: np.ndarray) -> np.ndarray:
    b = b.astype(float)
    return 0.299 * b[..., 0] + 0.587 * b[..., 1] + 0.114 * b[..., 2]


def _auf_breite(b: np.ndarray, breite: int) -> np.ndarray:
    from PIL import Image
    return np.asarray(Image.fromarray(b).resize((breite, 576), Image.BILINEAR))


FARBBALKEN = np.array([[191, 191, 191], [191, 191, 0], [0, 191, 191], [0, 191, 0], [191, 0, 191], [191, 0, 0],
                       [0, 0, 191], [0, 0, 0]], np.uint8)


def _balken(breite: int) -> np.ndarray:
    b = np.zeros((576, breite, 3), np.uint8)
    for i, f in enumerate(FARBBALKEN):
        b[:, i * breite // 8:(i + 1) * breite // 8] = f
    return b


def test_fbas_rundlauf_und_synchronimpulse():
    g = pal.FbasErzeuger(10e6)
    b = _bild(g.breite)
    x = np.concatenate([g.vollbild(b) for _ in range(3)])
    assert x.min() == pytest.approx(pal.SYNC_V, abs=0.02)
    r = pal.Rasterung(10e6, g.breite)
    bild = r.einspeisen(x[123_456:])
    assert bild is not None and r.halbbilder >= 3 and bild.shape == (576, g.breite, 3)
    assert np.abs(_luma(bild) - _luma(b)).mean() < 4


@pytest.mark.parametrize("art", [AM, FM])
def test_modulation_rundlauf_mit_rauschen_und_ablage(art):
    par = AtvParameter(art)
    mod, dem = Modulator(par), Demodulator(par)
    b = _bild(mod.breite)
    x = np.concatenate([mod.vollbild(b) for _ in range(3)])
    rng = np.random.default_rng(1)
    x = x * np.exp(2j * np.pi * 20e3 * np.arange(len(x)) / par.rate)            # Frequenzablage
    x = x + 0.02 * (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) + 0.05   # Rauschen, Gleichanteil
    r = pal.Rasterung(par.rate, 520)
    bild = r.einspeisen(dem(x[150_000:]))
    assert bild is not None and r.farbe_erkannt
    assert np.abs(_luma(bild) - _luma(_auf_breite(b, 520))).mean() < 9
    assert np.abs(x).max() < 1.2


@pytest.mark.parametrize("art", [AM, FM])
def test_farbbalken(art):
    par = AtvParameter(art)
    mod, dem = Modulator(par), Demodulator(par)
    x = np.concatenate([mod.vollbild(_balken(mod.breite)) for _ in range(3)])
    x = x * np.exp(2j * np.pi * 20e3 * np.arange(len(x)) / par.rate)
    bild = pal.Rasterung(par.rate, 520).einspeisen(dem(x[150_000:])).astype(int)
    for i, soll in enumerate(FARBBALKEN):
        m = int((i + 0.5) * 520 / 8)
        ist = bild[200:400, m - 5:m + 5].reshape(-1, 3).mean(0)
        assert np.abs(ist - soll).max() < 10, (i, soll, ist)
    ohne = pal.Rasterung(par.rate, 520, farbe=False)
    sw = ohne.einspeisen(dem(x[150_000:]))
    assert not ohne.farbe_erkannt and np.ptp(sw.astype(int), axis=2).max() == 0


@pytest.mark.parametrize("art", [AM, FM])
def test_ton_1khz(art):
    from hamtoolbox.modi.atv.ton import TonDemodulator
    par = AtvParameter(art)
    mod = Modulator(par)
    x = np.concatenate([mod.vollbild(_bild(mod.breite)) for _ in range(15)])
    x = x * np.exp(2j * np.pi * 20e3 * np.arange(len(x)) / par.rate) + 0.01
    t = TonDemodulator(par)
    a = np.concatenate([t(x[i:i + 262_144]) for i in range(0, len(x), 262_144)])
    assert abs(len(a) - 0.6 * 48_000) < 6_000
    a = a[9_600:]
    s = np.abs(np.fft.rfft(a * np.hanning(len(a))))
    f = np.fft.rfftfreq(len(a), 1 / 48_000)
    assert abs(f[s.argmax()] - 1000) < 5
    ton, rest = s[(f > 900) & (f < 1100)].max(), s[(f > 200) & ((f < 900) | (f > 1100)) & (f < 15_000)].max()
    assert 20 * np.log10(ton / rest) > 40


@pytest.mark.parametrize("art", [AM, FM])
def test_spektrum_im_belegten_bereich(art):
    from scipy import signal as sp
    par = AtvParameter(art)
    mod = Modulator(par)
    x = np.concatenate([mod.vollbild(_bild(mod.breite)) for _ in range(2)])
    f, p = sp.welch(x, fs=par.rate, nperseg=4096, return_onesided=False)
    p = 10 * np.log10(p / p.max())
    von, bis = par.belegt(par.traeger_ablage)
    assert p[(f < von - 0.2e6) | (f > bis + 0.2e6)].max() < -40


def test_bandplan_fernsehen():
    am, fm = AtvParameter(AM), AtvParameter(FM)
    von, bis = am.belegt(434.25e6)
    assert bp.pruefen("A", von, bis, am.bandbreite, "tv", traeger_hz=434.25e6) is None
    assert bp.pruefen("N", von, bis, am.bandbreite, "tv", traeger_hz=434.25e6) is None
    assert bp.pruefen("A", von - 2e6, bis - 2e6, am.bandbreite, "tv", traeger_hz=432.25e6)    # SSB/MGM-Segment
    von, bis = fm.belegt(1280e6)
    assert bp.pruefen("E", von, bis, fm.bandbreite, "fmtv", traeger_hz=1280e6) is None         # 23 cm: 18 MHz
    assert bp.pruefen("E", von, bis, fm.bandbreite, "tv", traeger_hz=1280e6)                   # AM/digital: 7 MHz
    von, bis = fm.belegt(437e6)
    assert bp.pruefen("A", von, bis, fm.bandbreite, "fmtv", traeger_hz=437e6)                  # 70 cm zu schmal


def test_quelle_und_empfang_im_rundlauf():
    import time

    from hamtoolbox.modi.atv.betrieb import AtvEmpfang, AtvQuelle
    par = AtvParameter(AM)
    q = AtvQuelle(par, bild=_bild(Modulator(par).breite))
    e = AtvEmpfang(par, 520)
    try:
        ende = time.time() + 60
        while time.time() < ende and e.stand.bilder < 2:
            # nur abholen, was schon moduliert ist: auf langsamen Rechnern (CI, Emulation) füllt die Quelle sonst
            # Lücken mit Nullen, und der Test prüfte die Rechenleistung statt des Rundlaufs
            if q._n_puffer < 200_000:
                time.sleep(0.005)
                continue
            e.block(q(200_000))
        assert e.stand.bilder >= 2 and e.bild()[1].shape == (576, 520, 3)
        ende = time.time() + 10
        while time.time() < ende and e.stand.ton_pegel < 0.1:
            time.sleep(0.05)
        assert e.stand.ton_pegel > 0.1 and len(e.ton_holen()) > 0
    finally:
        q.beenden()
        e.beenden()


@pytest.mark.parametrize("art, f_traeger", [(AM, 434.25e6), (FM, 2340e6)])
def test_reiter_empfang_aus_datei_und_senden(tmp_path, art, f_traeger):
    import time

    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    par = AtvParameter(art)
    mod = Modulator(par)
    x = np.concatenate([mod.vollbild(_bild(mod.breite)) for _ in range(6)])
    np.save(tmp_path / "atv.npy", x)
    kennung = f"datei:{tmp_path / 'atv.npy'}?rate={par.rate:.0f}&f={par.mitte(f_traeger):.0f}&schleife=1"
    senke = f"senke:{tmp_path / 'tx'}"
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.geraete += [konfiguration.Geraet(kennung, "empfang", "Datei"), konfiguration.Geraet(senke, "senden", "Senke")]
    e.sitzung.empfaenger, e.sitzung.sender = kennung, senke
    f = Hauptfenster(e, ntp_pruefen=False)
    f.atv.art.setCurrentText(art)
    f.atv.frequenz.setValue(f_traeger / 1e6)
    f.atv.rx_ton.setChecked(False)                    # im Test keine Tonausgabe
    f.atv.rx_start.click()
    assert f._atv_rx is not None
    ende = time.time() + 30
    while time.time() < ende and f._atv_rx[1].stand.bilder < 2:
        app.processEvents()
        time.sleep(0.05)
    assert f._atv_rx[1].stand.bilder >= 2
    app.processEvents()
    f._atv_empfang_anzeigen()
    assert f.atv.rx_bild.pixmap() is not None and "picture" in f.atv.rx_werte.text()
    f._atv_empfang_stoppen()
    assert f._atv_rx is None and f.atv.rx_start.isEnabled()
    # Senden über die Datei-Senke (ffmpeg-Testbild)
    from hamtoolbox.modi.datv.empfaenger import ffmpeg_pfad
    if ffmpeg_pfad():
        f.atv.senden.click()
        assert f._atv is not None, f.atv.zustand.text()
        ende = time.time() + 10
        while time.time() < ende and f._atv[1].vollbilder < 3:
            app.processEvents()
            time.sleep(0.05)
        assert f._atv[1].vollbilder >= 3
        f._atv_stoppen()
        assert f._atv is None and f.atv.zustand.text() == "Stopped"
    f.close()


@pytest.mark.parametrize("art", [AM, FM])
def test_ton_aus_videodatei(tmp_path, art):
    """Videodatei mit 440-Hz-Ton: der Empfänger hört 440 Hz (nicht den 1-kHz-Testton)."""
    import subprocess
    import time

    from hamtoolbox.modi.atv.betrieb import AtvEmpfang, AtvQuelle, ffmpeg_befehl, ton_befehl
    from hamtoolbox.modi.datv.empfaenger import ffmpeg_pfad
    ff = ffmpeg_pfad()
    if not ff:
        pytest.skip("ffmpeg fehlt")
    video = tmp_path / "v.mp4"
    subprocess.run([ff, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25", "-f", "lavfi",
                    "-i", "sine=frequency=440:sample_rate=48000", "-t", "3", "-c:v", "libx264", "-c:a", "aac",
                    "-shortest", str(video)], check=True)
    par = AtvParameter(art)
    q = AtvQuelle(par, ffmpeg_befehl(ff, Modulator(par).breite, "DO6SJR", "JO31JF", video),
                  tonbefehl=ton_befehl(ff, video))
    e = AtvEmpfang(par, 520)
    audio = []
    try:
        # Erst zählen, wenn Bild und Ton der Datei laufen: ffmpeg startet unter Last spät, vorher kommt nur Stille
        ende, laeuft = time.time() + 60, False
        while time.time() < ende and sum(len(a) for a in audio) < 48_000:
            e.block(q(int(par.rate * 0.04)))
            time.sleep(0.03)
            a = e.ton_holen()
            if laeuft:
                audio.append(a)
            laeuft = laeuft or (q.vollbilder > 0 and q._audio_n > 0)
    finally:
        q.beenden()
        e.beenden()
    # Über das ganze Audio gemittelt (Welch, ohne Einschwingen) und nur im Sprachband: unter Last (ganze Testsuite) fehlen
    # Vollbilder, das gibt kurze breitbandige Störungen mit tiefen Anteilen; die letzten 0,5 s allein wackelten (bis
    # 01.12.2026). Geprüft wird, dass der Ton der Datei (440 Hz) ankommt und nicht der 1-kHz-Ersatzton.
    from scipy import signal as sp
    f, s = sp.welch(np.concatenate(audio)[9_600:], fs=48_000, nperseg=4_800)
    p440 = s[np.abs(f - 440) < 20].max()
    p1k = s[np.abs(f - 1_000) < 20].max()
    assert q.dateiton and p440 > 3 * p1k            # Dateiton ≥ 5 dB über 1 kHz (Ersatzton läge weit darüber)
    assert ton_befehl(ff, None) is None and ton_befehl(ff, tmp_path / "bild.png") is None


def test_preemphase_ccir405():
    from scipy import signal as sp

    from hamtoolbox.modi.atv.modulation import ccir405
    b, a = ccir405(20e6)
    _, h = sp.freqz(b, a, worN=[1e4, 1.51e6, 5e6], fs=20e6)
    db = 20 * np.log10(np.abs(h))
    assert db[0] == pytest.approx(-11.0, abs=0.1) and abs(db[1]) < 0.2 and 2.0 < db[2] < 3.1
    b2, a2 = ccir405(20e6, invers=True)
    _, h2 = sp.freqz(b2, a2, worN=[1e4, 1.51e6, 5e6], fs=20e6)
    assert np.allclose(np.abs(h * h2), 1.0, atol=1e-3)


def test_kennungsbild_wird_nicht_ueberschrieben(tmp_path, monkeypatch):
    """Zwei Aussendungen zugleich: das Bild darf nie halb geschrieben gelesen werden; Rufzeichen mit Schrägstrich."""
    import tempfile

    from PIL import Image

    from hamtoolbox.modi.datv.sender import kennung_bild
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    a = kennung_bild("DO6SJR/P", "JO31JF")
    stand = a.stat().st_mtime_ns, a.stat().st_ino
    assert kennung_bild("DO6SJR/P", "JO31JF") == a and (a.stat().st_mtime_ns, a.stat().st_ino) == stand
    b = kennung_bild("DO6SJR", "JO31JF")
    assert b != a and sorted(tmp_path.iterdir()) == sorted([a, b])
    for pfad in (a, b):
        Image.open(pfad).load()
