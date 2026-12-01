"""Vorverzerrung des HackRF gegen den Spiegel (ohne Hardware)."""

import numpy as np

from hamtoolbox.geraete.hackrf import vorverzerren


def _spiegel_db(y, f_sig, rate):
    s = np.abs(np.fft.fft(y * np.hanning(len(y)))) ** 2
    f = np.fft.fftfreq(len(y), 1 / rate)
    p = lambda f0: s[np.abs(f - f0) < 50].sum()              # noqa: E731
    return 10 * np.log10(p(-f_sig) / p(f_sig))


def test_vorverzerrung_hebt_den_spiegel_auf():
    rate, f_sig = 2_000_000, -100_000.0
    t = np.arange(200_000) / rate
    x = (0.9 * np.exp(2j * np.pi * f_sig * t)).astype(np.complex64)
    e = 0.75 * np.exp(1j * 0.6)                                  # Fehler des Senders: Spiegel −2,5 dB
    sender = lambda z: z + e * np.conj(z)                        # noqa: E731
    assert _spiegel_db(sender(x), f_sig, rate) > -3
    y = sender(vorverzerren(x, e))
    assert _spiegel_db(y, f_sig, rate) < -60                     # aufgehoben
    assert np.max(np.abs(vorverzerren(x, e))) <= 1.0
    assert np.allclose(y, x * (1 - abs(e)), atol=1e-5)          # Nutzsignal um (1 − |k|) schwächer
