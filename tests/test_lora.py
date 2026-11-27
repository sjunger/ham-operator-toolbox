"""(Aus SatSDR übernommen; ohne den ISS-Doppler-Gesamttest.) M17: LoRa – Kodierung (gegen Zahlenbeispiele der Quellen), Empfänger, Plugin, Einrichtung.

Quellenkürzel wie in docs/reference/lora_notizen.md ([R18] Robyns 2018, [S24] Sensors 2024,
[T20] Tapparel 2020). Echte Mitschnitte handelsüblicher Chips fehlen noch – die Bit-Konventionen
in ``lora/conventions.py`` sind deshalb erst gegen die eigenen Rundreisen geprüft.
"""

import numpy as np
import pytest

from hamtoolbox.modi.lora import coding, phy
from hamtoolbox.modi.lora.modulator import frame_iq
from hamtoolbox.modi.lora.phy import LoraParams
from hamtoolbox.modi.lora.receiver import LoraReceiver, SfReceiver
from hamtoolbox.modi.lora.filter import PolyphaseResampler, plan_decimation

RNG = np.random.default_rng(17)
FS = 2_400_000.0


def receive(x, bw, rate, sfs=(7, 8, 9, 10, 11, 12), block=20_000, **opts):
    got = []
    r = LoraReceiver(bw, rate, got.append, sfs=sfs, **opts)
    for i in range(0, len(x), block):
        r.feed(x[i:i + block])
    return got, r


def channel(payload, p, rate, cfo_hz=0.0, lead_s=0.05, snr_db=None, seed=1, drift_hz_s=0.0):
    rng = np.random.default_rng(seed)
    x = np.concatenate((np.zeros(int(lead_s * rate), complex), frame_iq(payload, p, rate),
                        np.zeros(int(0.4 * rate) + 8 * p.n * int(rate / p.bandwidth + 1), complex)))
    t = np.arange(len(x)) / rate
    x = x * np.exp(2j * np.pi * (cfo_hz * t + 0.5 * drift_hz_s * t * t))
    if snr_db is not None:  # SNR in der LoRa-Bandbreite
        sigma = np.sqrt(10 ** (-snr_db / 10) * rate / p.bandwidth / 2)
        x = x + sigma * (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x)))
    return x.astype(np.complex64)


# --- Kodierung gegen die Quellen ------------------------------------------------------

def test_verschachtelung_wie_robyns_bild_2():
    """[R18] Bild 2 (SF 7, CR 4): Chipwerte → Codewörter, Bit für Bit."""
    chips = [int(x, 2) for x in ("1100100", "1101010", "0010100", "0101010", "0001110", "1011110",
                                  "1000111", "1100110")]
    expected = ["01110010", "11101000", "10100011", "00000000", "00101110", "11010001", "11111111"]
    assert [f"{c:08b}" for c in coding.deinterleave(chips, 7, 8)] == expected
    assert coding.interleave([int(e, 2) for e in expected], 7, 8) == chips


def test_hamming_wie_robyns_bild_7():
    """[R18] Bild 7: Daten 0x1 mit CR 4 → 1101 0001 (Prüfbits in Bit 4–7, Daten in Bit 0–3)."""
    assert f"{coding.hamming_encode(0x1, 4):08b}" == "11010001"


@pytest.mark.parametrize("cr", [1, 2, 3, 4])
def test_hamming_systematisch_und_korrektur(cr):
    for v in range(16):
        w = coding.hamming_encode(v, cr)
        assert w & 0xF == v  # systematisch ([S24])
        assert coding.hamming_decode(w, cr) == (v, True)
        if cr >= 3:  # 4/7 und 4/8 korrigieren ein Bit
            for b in range(4 + cr):
                assert coding.hamming_decode(w ^ (1 << b), cr) == (v, True)
    if cr == 1:  # 4/5: einfache Parität
        assert all(bin(coding.hamming_encode(v, 1)).count("1") % 2 == 0 for v in range(16))


def test_weissung_lfsr_polynom():
    """[S24] Gl. (10): P(x) = 1 + x³ + x⁴ + x⁵ + x⁷ – die Folge erfüllt die Rekursion."""
    w = coding.whitening(64)
    bits = [(b >> 7) & 1 for b in w]  # jeweils nachgeschobenes Bit steht eine Stufe weiter vorn
    seq = np.unpackbits(np.frombuffer(w, dtype=np.uint8))
    assert len(bits) == 64 and len(set(w)) > 32  # nicht entartet
    for i in range(1, 64):  # jedes Byte = vorheriges << 1 | Rückkopplung
        assert (w[i] >> 1) == (w[i - 1] & 0x7F)
    del seq


def test_gray():
    for v in range(4096):
        assert coding.gray_inverse(coding.gray(v)) == v
        assert bin(coding.gray(v) ^ coding.gray(v + 1)).count("1") == 1


def test_kopfpruefsumme_belegt_nur_5_bit_und_erkennt_fehler():
    for length in (0, 1, 17, 255):
        for cr in (1, 2, 3, 4):
            for crc in (False, True):
                c = coding.header_checksum(length, cr, crc)
                assert c < 32  # [R18]: nur 5 LSB belegt
                nib = coding.header_nibbles(length, cr, crc)
                assert coding.parse_header(nib).ok
                bad = list(nib)
                bad[1] ^= 1
                assert not coding.parse_header(bad).ok


def test_nutzlast_crc_eigenschaft_aus_s24():
    """[S24]: sind nur die letzten 2 Byte ≠ 0, ist die CRC gleich diesen 2 Byte in umgekehrter Folge."""
    data = bytes(5) + bytes([0xA5, 0x3C])
    assert phy._crc_bytes(coding.payload_crc(data)) == bytes([0x3C, 0xA5])


# --- Rahmen (ohne Funk) -------------------------------------------------------------

@pytest.mark.parametrize("sf", [7, 9, 10, 12])
@pytest.mark.parametrize("cr", [1, 2, 3, 4])
def test_rahmen_rundreise(sf, cr):
    for explicit in (True, False):
        for crc in (True, False):
            for length in (1, 13, 255):
                p = LoraParams(sf, 125_000.0, cr, crc, explicit)
                payload = bytes(RNG.integers(0, 256, length, dtype=np.uint8))
                symbols = phy.encode(payload, p)
                assert len(symbols) == phy.symbols_for(length, p)
                d = phy.decode(symbols, p, None if explicit else length)
                assert d.payload == payload and d.crc_ok in ((True,) if crc else (None,))


def test_ldro_ab_16_ms_symboldauer():
    assert not LoraParams(10, 125_000.0).low_data_rate
    assert LoraParams(11, 125_000.0).low_data_rate  # 16,4 ms
    assert LoraParams(10, 62_500.0).low_data_rate  # 16,4 ms
    assert not LoraParams(12, 500_000.0).low_data_rate


def test_kopf_mit_reduzierter_rate_uebersteht_symbolfehler_1():
    p = LoraParams(9, 125_000.0, 4, True, True)
    payload = b"SatSDR LoRa"
    symbols = phy.encode(payload, p)
    noisy = [(s + 1) % p.n if i < 8 else s for i, s in enumerate(symbols)]
    assert phy.decode(noisy, p).payload == payload


def test_resampler_rational():
    rate = FS / 9
    t = np.arange(int(rate * 0.1)) / rate
    x = np.exp(2j * np.pi * 21_000 * t).astype(np.complex64)
    r = PolyphaseResampler(15, 16)
    y = np.concatenate([r.process(x[i:i + 1234]) for i in range(0, len(x), 1234)])
    assert y == pytest.approx(PolyphaseResampler(15, 16).process(x)[:len(y)])
    f = np.angle(y[300:][1:] * np.conj(y[300:][:-1])).mean() * rate * 15 / 16 / (2 * np.pi)
    assert f == pytest.approx(21_000.0, abs=0.5)


# --- Empfänger ------------------------------------------------------------------------

@pytest.mark.parametrize("bw, sf", [(62_500.0, 7), (125_000.0, 7), (125_000.0, 12), (250_000.0, 9),
                                     (62_500.0, 10), (125_000.0, 8)])
def test_ablage_und_zeitversatz_raster(bw, sf):
    """Frequenzablage −3,5…−2,6 Bin × Zeitversatz ganz/½/Bruch Chip, bei Kanalrate des RSPduo."""
    rate = plan_decimation(FS, 2 * bw)[1]
    p = LoraParams(sf, bw, 2, True, True)
    payload = bytes(range(24))
    bin_hz = bw / p.n
    misses = []
    for lead in (0.05, 0.0531, 0.0517):
        for frac in (-0.5, -0.3, -0.1, 0.1, 0.3):
            cfo = (-3 + frac) * bin_hz
            got, _ = receive(channel(payload, p, rate, cfo, lead), bw, rate, sfs=(sf,))
            if not (got and got[0].decoded.payload == payload):
                misses.append((lead, frac))
            else:
                # bei genau ½ Bin sind (Ablage ±½, Zeit ∓½ Chip) gleichwertig → Anzeige auf ½ Bin genau;
                # mit LDRO (reduzierte Rate verzeiht ±1 Symbol) auf 1 Bin
                tol = 1.05 if p.low_data_rate else 0.55
                assert got[0].cfo_hz == pytest.approx(cfo, abs=tol * bin_hz)
    assert misses == []


@pytest.mark.parametrize("sf, snr_db", [(7, -7.0), (9, -12.0), (12, -18.0)])
def test_empfindlichkeit_wie_datenblatt(sf, snr_db):
    """Semtech nennt für 125 kHz etwa −7,5 (SF 7), −12,5 (SF 9), −20 dB (SF 12)."""
    bw = 125_000.0
    p = LoraParams(sf, bw, 4, True, True)
    ok = 0
    for seed in range(3):
        payload = bytes(RNG.integers(0, 256, 16, dtype=np.uint8))
        got, _ = receive(channel(payload, p, 2 * bw, 731.0, snr_db=snr_db, seed=seed), bw, 2 * bw, sfs=(sf,))
        ok += bool(got) and got[0].decoded.payload == payload
    assert ok == 3


def test_kein_fehlalarm_in_rauschen():
    rng = np.random.default_rng(5)
    x = (rng.standard_normal(int(2.0 * 250_000)) + 1j * rng.standard_normal(int(2.0 * 250_000))).astype(np.complex64)
    got, r = receive(x, 125_000.0, 250_000.0)
    assert got == []


@pytest.mark.parametrize("sf, bw, rate_hz_s", [(8, 125_000.0, 200.0), (11, 62_500.0, 100.0),
                                                (12, 125_000.0, 100.0), (12, 62_500.0, 50.0)])
def test_drift_ohne_dopplernachfuehrung(sf, bw, rate_hz_s):
    p = LoraParams(sf, bw, 1, True, True)
    payload = bytes(range(40))
    got, _ = receive(channel(payload, p, 2 * bw, 300.0, drift_hz_s=rate_hz_s), bw, 2 * bw, sfs=(sf,), block=8192)
    assert [f.decoded.payload for f in got] == [payload]


def test_gemisch_aller_spreizfaktoren_automatisch():
    bw = 125_000.0
    rate = plan_decimation(FS, 2 * bw)[1]
    parts, sent = [], {}
    for sf in (7, 9, 11, 12):
        payload = bytes(RNG.integers(0, 256, 24, dtype=np.uint8))
        sent[sf] = payload
        parts += [np.zeros(int(0.05 * rate), complex), frame_iq(payload, LoraParams(sf, bw, 2, True, True), rate)]
    x = np.concatenate(parts + [np.zeros(int(0.5 * rate), complex)])
    x = x * np.exp(2j * np.pi * 1234.0 * np.arange(len(x)) / rate)
    x = x + 0.05 * (np.random.default_rng(3).standard_normal(len(x)) + 1j * np.random.default_rng(4).standard_normal(len(x)))
    got, _ = receive(x.astype(np.complex64), bw, rate)
    assert {f.params.sf: f.decoded.payload for f in got} == sent


def test_sync_wort_wird_erkannt_und_gefiltert():
    bw = 125_000.0
    p = LoraParams(8, bw, 1, True, True, sync_word=0x34)
    x = channel(b"LoRaWAN-Sync", p, 2 * bw)
    got, _ = receive(x, bw, 2 * bw, sfs=(8,))
    assert [f.sync_word for f in got] == [0x34]
    got, r = receive(x, bw, 2 * bw, sfs=(8,), sync_word=0x12)
    assert got == [] and r.rejected >= 1


def test_implizite_kopfzeile():
    bw = 125_000.0
    p = LoraParams(9, bw, 3, True, explicit=False)
    payload = b"implizit"
    got, _ = receive(channel(payload, p, 2 * bw), bw, 2 * bw, sfs=(9,), explicit=False, length=len(payload),
                     cr=3, crc=True)
    assert [f.decoded.payload for f in got] == [payload]


def test_einzelner_empfaenger_blockweise_wie_am_stueck():
    bw = 125_000.0
    p = LoraParams(10, bw, 2, True, True)
    x = channel(b"Bloecke", p, 2 * bw, 500.0)
    for block in (777, 50_000):
        got = []
        r = SfReceiver(10, bw, got.append)
        for i in range(0, len(x), block):
            r.feed(x[i:i + block])
        assert [f.decoded.payload for f in got] == [b"Bloecke"]


# --- Gesamtkette, Plugin, Datei, Einrichtung ----------------------------------------------
