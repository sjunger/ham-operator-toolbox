"""Kanal: weiche Nachführung (EME-Doppler, Bakennachführung) muss phasenstetig sein."""

import numpy as np

from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.geraete.basis import IqBlock


def _durchlauf(nachfuehren: bool) -> np.ndarray:
    rate, mitte, dial = 2_000_000.0, 144_100_000.0, 144_116_000.0
    doppler = -325.0                             # Signal kommt um den Doppler verschoben an
    f_ton = dial + doppler + 1000.0 - mitte      # Ton 1000 Hz über dem (verschobenen) Dial
    k = Kanal(dial)
    n, index, aus = 200_000, 0, []
    for blk in range(150):                       # 15 s
        if nachfuehren:
            # wie die App: jede 0,1 s ein wenig anders (Doppler ändert sich langsam)
            k.setze_dial_weich(dial + doppler + 0.02 * blk)
        t = (index + np.arange(n)) / rate
        x = (0.5 * np.exp(2j * np.pi * f_ton * t)).astype(np.complex64)
        k.verarbeite(IqBlock(x, index, rate, mitte, 1000.0 + index / rate))
        index += n
        aus.append(k.abholen())
    return np.concatenate(aus)


def test_weiche_nachfuehrung_ohne_phasenspruenge():
    y = _durchlauf(True)[24_000:]                # Einschwingen überspringen
    # Ton bei ≈ 1000 Hz; Phasendifferenz je Probe ≈ 2π·1000/12000, ohne Sprünge
    d = np.angle(y[1:] * np.conj(y[:-1]))
    soll = 2 * np.pi * 1000 / 12_000
    assert np.max(np.abs(d - np.median(d))) < 0.05
    assert abs(np.median(d) - soll) < 0.01
    assert np.std(np.abs(y)) / np.mean(np.abs(y)) < 0.05
