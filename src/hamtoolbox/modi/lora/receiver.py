"""LoRa-Empfänger auf komplexem Basisband (Rate = 2 × Bandbreite): Präambel, Synchronisation, Symbole.

Ablauf je Spreizfaktor (eigene Darstellung, Verfahren nach [T20] III, docs/reference/lora_notizen.md):
1. Fenster zu N Chips entspreizen (× konjugierter Up-Chirp), FFT, Spitze; Präambel = mehrere
   Fenster mit gleicher Spitze (±1).
2. Gleiche Spitze k_up ↔ (Frequenzablage − Zeitversatz); Down-Chirps (× Up-Chirp entspreizt) liefern
   k_down ↔ (Frequenzablage + Zeitversatz) → beide getrennt.
3. Feinfrequenz aus der Phasendrehung der Präambelspitze von Symbol zu Symbol (±½ Bin eindeutig).
4. Datensymbole: Fenster ausgerichtet, Ablage herausgedreht, argmax; Restablage je Symbol aus der
   Spitzenform nachgeführt (Restdoppler, Quarzdrift).
Abtastphase (½ Chip) wird aus der Präambelenergie gewählt.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from hamtoolbox.modi.lora import phy
from hamtoolbox.modi.lora.phy import LoraParams
from hamtoolbox.modi.lora.filter import FirDecimator, lowpass_taps

OS = 2  # Abtastwerte je Chip am Eingang
MIN_PREAMBLE = 5  # so viele gleiche Fenster gelten als Präambel
# Spitzenleistung gegen mittlere Leistung des Spektrums; Rauschen allein erreicht im Maximum ~ln N.
# Bewusst niedrig: fünf gleiche Spitzen in Folge sind durch Zufall praktisch ausgeschlossen.
PEAK_RATIO = 3.0
DRIFT_GAIN = 0.15  # Nachführung der Ablage je Symbol aus der Spitzenform
DRIFT_RATE_GAIN = 0.01  # … und der Driftrate (2. Ordnung, folgt Doppler-Rampen)


@dataclass
class LoraFrame:
    params: LoraParams
    decoded: phy.Decoded
    sync_word: int
    cfo_hz: float
    snr_db: float
    start: int  # Abtastwert (Eingang) des Präambelendes


def band_filter(bandwidth: float) -> FirDecimator:
    """Tiefpass auf ±B/2 bei Rate 2·B, damit beim Ausdünnen auf B kein Rauschen ins Band faltet."""
    return FirDecimator(lowpass_taps(OS * bandwidth, 0.5 * bandwidth, 0.62 * bandwidth, 50.0))


def _chirps(n: int) -> tuple[np.ndarray, np.ndarray]:
    k = np.arange(n)
    up = np.exp(2j * np.pi * (k * k / (2.0 * n) - 0.5 * k))
    return up, np.conj(up)


class SfReceiver:
    """Empfänger für einen Spreizfaktor; ``feed`` nimmt Basisband mit 2 × Bandbreite."""

    def __init__(self, sf: int, bandwidth: float, on_frame: Callable[[LoraFrame], None],
                 cr: int = 1, explicit: bool = True, crc: bool = True, length: int | None = None,
                 sync_word: int | None = None, prefiltered: bool = False):
        self.sf, self.n = sf, 1 << sf
        self.bandwidth = bandwidth
        self.on_frame = on_frame
        self.cr, self.explicit, self.crc, self.length = cr, explicit, crc, length
        self.sync_filter = sync_word
        self._up, self._down = _chirps(self.n)
        # Tiefpass auf ±B/2 (Rate 2·B), damit beim Ausdünnen auf B kein Rauschen ins Band faltet
        self._lp = None if prefiltered else band_filter(bandwidth)
        self._delay = 0 if self._lp is None else (len(self._lp.taps) - 1) // 2
        self._buf = np.zeros(0, dtype=np.complex64)
        self._offset = 0  # absoluter Index von _buf[0]
        self._pos = 0  # Suchposition (in _buf)
        self._peaks: list[int] = []
        self.frames = 0
        self.rejected = 0

    # --- Hilfen ------------------------------------------------------------------------
    def _window(self, start: int, phase: int = 0, step_cfo: float = 0.0, t0: int = 0) -> np.ndarray | None:
        """N Chips ab ``start`` (Eingangsabtastwert), jede OS-te Probe, optional Ablage herausgedreht."""
        idx = start + phase + OS * np.arange(self.n)
        if idx[-1] >= len(self._buf) or idx[0] < 0:
            return None
        w = self._buf[idx]
        if step_cfo:
            w = w * np.exp(-2j * np.pi * step_cfo * (t0 + np.arange(self.n)) / self.n)
        return w

    def _spectrum(self, w: np.ndarray, down: bool = False) -> np.ndarray:
        return np.fft.fft(w * (self._up if down else self._down))

    # --- Strom -------------------------------------------------------------------------
    def feed(self, x: np.ndarray) -> None:
        x = np.asarray(x, dtype=np.complex64)
        y = x if self._lp is None else self._lp.process(x).astype(np.complex64)
        self._buf = np.concatenate((self._buf, y))
        step = OS * self.n
        while self._pos + step <= len(self._buf):
            w = self._window(self._pos)
            spec = np.abs(self._spectrum(w)) ** 2
            k = int(np.argmax(spec))
            strong = spec[k] > PEAK_RATIO * np.mean(spec)
            self._peaks = (self._peaks + [k])[-MIN_PREAMBLE:] if strong else []
            if len(self._peaks) == MIN_PREAMBLE and self._consistent(self._peaks):
                result = self._try_frame(self._pos - (MIN_PREAMBLE - 1) * step, self._peaks)
                self._peaks = []
                if result is None:
                    self._pos += step
                    continue
                if result == "wait":  # Rahmen noch nicht vollständig im Puffer: Präambel erneut finden
                    self._pos -= (MIN_PREAMBLE - 1) * step
                    return
                self._pos = result
                continue
            self._pos += step
        # Puffer kürzen (Reserve für einen langen Rahmen: 300 Symbole)
        keep = OS * self.n * 300
        if self._pos > keep:
            cut = self._pos - keep
            self._buf = self._buf[cut:]
            self._offset += cut
            self._pos -= cut

    def _consistent(self, peaks: list[int]) -> bool:
        """Gleiche Spitze (±1) oder gleichmäßig wandernde Spitze (Drift ≤ 2 Bins je Symbol)."""
        n = self.n
        d = [((b - a + n // 2) % n) - n // 2 for a, b in zip(peaks, peaks[1:])]
        slope = int(np.median(d))
        return abs(slope) <= 2 and all(abs(x - slope) <= 1 for x in d)

    # --- Synchronisation und Rahmen ------------------------------------------------------
    def _spec_cfo(self, start: int, phase: int, cfo: float, down: bool = False,
                  drift: float = 0.0) -> np.ndarray | None:
        """Spektrum eines Fensters; Ablage ``cfo`` (Bins) und Drift (Bins je Symbol) herausgedreht."""
        w = self._window(start, phase)
        if w is None:
            return None
        k = np.arange(self.n)
        corr = np.exp(-2j * np.pi * (cfo * k + drift * k * k / (2.0 * self.n)) / self.n)
        return self._spectrum(w * corr, down)

    def _try_frame(self, first: int, peaks: list[int]):
        n, step = self.n, OS * self.n
        # 1) gebrochene Ablage und Drift aus der Phasendrehung von Fenster zu Fenster – unabhängig von
        #    Zeitversatz und Abtastphase; muss vor der Phasenwahl kommen (Frequenz und Zeit sind bei
        #    Chirps gekoppelt, eine verschmierte Spitze würde die falsche Phase wählen)
        vals = []
        for i in range(MIN_PREAMBLE):
            sp = self._spec_cfo(first + i * step, 0, 0.0)
            if sp is None:
                return "wait"
            vals.append(sp[int(np.argmax(np.abs(sp)))])
        v = np.array(vals)
        # gewichtet über komplexe Produkte (schwache/teilweise Fenster zählen weniger):
        # z_i = v_{i+1}·v_i* dreht um 2π·Ablage, z_{i+1}·z_i* um 2π·Drift je Symbol
        z = v[1:] * np.conj(v[:-1])
        mid = float(np.angle(np.sum(z))) / (2.0 * np.pi)
        drift = float(np.angle(np.sum(z[1:] * np.conj(z[:-1])))) / (2.0 * np.pi) if len(z) >= 2 else 0.0
        w = np.abs(z)
        center = float(np.sum(w * (np.arange(len(z)) + 0.5)) / max(np.sum(w), 1e-20))

        def frac_at(pos: float) -> float:
            """Gebrochene Ablage (Bins) bei Fensteranfang ``pos`` – linear aus der Präambel."""
            j = (pos - first) / step
            return float(mid + drift * (j - center))

        # 2) Abtastphase: größte Präambelenergie nach Herausdrehen der Ablage
        best_phase, best_e = 0, -1.0
        for ph in range(OS):
            e = 0.0
            for i in range(MIN_PREAMBLE):
                sp = self._spec_cfo(first + i * step, ph, frac_at(first + i * step), drift=drift)
                e += float(np.max(np.abs(sp)))
            if e > best_e:
                best_phase, best_e = ph, e
        # 3) Up-Spitze → grob ausrichten (Spitze k ↔ N − k Chips zu früh)
        sp = sum(np.abs(self._spec_cfo(first + i * step, best_phase, frac_at(first + i * step), drift=drift))
                 for i in range(MIN_PREAMBLE))
        k_up = int(np.argmax(sp))
        base = first + OS * ((n - k_up) % n)
        # Feinausrichtung: Restspitze −1/0/+1 der ausgerichteten Fenster auf genau 0 bringen
        acc = np.zeros(3)
        for i in range(1, MIN_PREAMBLE):
            spa = self._spec_cfo(base + i * step, best_phase, frac_at(base + i * step), drift=drift)
            if spa is None:
                break
            m = np.abs(spa)
            acc += [m[-1], m[0], m[1]]
        k0 = int(np.argmax(acc)) - 1
        base -= OS * k0
        # 4) Präambelende: Fenster mit Spitze bei 0 überspringen. Erst nach einem echten Präambelfenster
        #    zählt ein abweichendes Fenster als Sync (das erste ausgerichtete Fenster kann noch vor der
        #    Präambel beginnen).
        pos, count, seen = base, 0, False
        while True:
            sp = self._spec_cfo(pos, best_phase, frac_at(pos), drift=drift)
            if sp is None:
                return "wait"
            mag = np.abs(sp) ** 2
            k = int(np.argmax(mag))
            if min(k, n - k) <= 1 and mag[k] > PEAK_RATIO * np.mean(mag):
                seen = True
            elif seen:
                break
            pos += step
            count += 1
            if count > 4096:
                return None
        sync_pos, down_pos = pos, pos + 2 * step
        # 4b) Ablage und Drift aus allen vollständigen, ausgerichteten Präambelfenstern neu schätzen
        #     (das erste Erkennungsfenster liegt oft nur teilweise in der Präambel)
        full = [q for q in (base + i * step for i in range(count)) if q >= base + step]  # erstes auslassen
        if len(full) >= 3:
            vals = []
            for q in full:
                sp = self._spec_cfo(q, best_phase, 0.0)
                near = [sp[-1], sp[0], sp[1]]  # ausgerichtet: Spitze bei 0 (± Rundung)
                vals.append(near[int(np.argmax(np.abs(near)))])
            v = np.array(vals)
            z = v[1:] * np.conj(v[:-1])
            mid2 = float(np.angle(np.sum(z))) / (2.0 * np.pi)
            drift = float(np.angle(np.sum(z[1:] * np.conj(z[:-1])))) / (2.0 * np.pi) if len(z) >= 3 else 0.0
            w = np.abs(z)
            c_idx = float(np.sum(w * (np.arange(len(z)) + 0.5)) / max(np.sum(w), 1e-20))
            ref = full[0]

            def frac_at(pos: float, _m=mid2, _d=drift, _c=c_idx, _r=ref) -> float:  # noqa: F811
                return float(_m + _d * ((pos - _r) / step - _c))
        # 5) Down-Chirps: Spitze D. Nach Ausrichtung und Herausdrehen der gebrochenen Ablage gilt
        #    C'' = e'' (Up-Spitze 0) und D = C'' + e'' = 2e''. (Die Phasendrehung von Fenster zu Fenster
        #    misst bei periodischen Chirps nur die Frequenzablage, nicht den Zeitversatz.)
        options = []
        for ph in (best_phase, 1 - best_phase):
            d1 = self._spec_cfo(down_pos, ph, frac_at(down_pos), down=True, drift=drift)
            d2 = self._spec_cfo(down_pos + step, ph, frac_at(down_pos + step), down=True, drift=drift)
            if d1 is None or d2 is None:
                return "wait"
            sd = np.abs(d1) ** 2 + np.abs(d2) ** 2
            k_down = int(np.argmax(sd))
            if sd[k_down] < PEAK_RATIO * np.mean(sd):
                continue
            kd = k_down if k_down < n // 2 else k_down - n
            options.append((kd % 2 != 0, -float(sd[k_down]), ph, float(kd)))
        if not options:
            self.rejected += 1
            return None
        options.sort()
        tried = []
        # Kandidaten: ganzzahlige Ablage und Zeitversatz je um den Messwert c = D/2. Nahe ½ Bin ist der
        # Bruchteil der Ablage ±½ zweideutig, bei ½ Chip Zeitversatz die Down-Spitze – deshalb
        # Ablage ±1 Bin und Zeit ±½ Chip getrennt prüfen; Kopfprüfsumme und CRC entscheiden.
        grid = sorted(((dc, dt) for dc in (0.0, -1.0, 1.0) for dt in (0.0, -0.5, 0.5)),
                      key=lambda g: abs(g[0]) + abs(g[1]))
        for _, _, ph, d in options:
            c = d / 2.0
            for dc, dt in grid:
                key = (ph, round(c + dc, 3), round(c + dt, 3))
                if key in tried:
                    continue
                tried.append(key)
                result = self._frame_at(sync_pos, down_pos, ph, c + dc, frac_at, drift, commit=False,
                                        timing=c + dt)
                if result == "wait":
                    return result
                if isinstance(result, tuple) and result[0] == "ok":
                    return self._frame_at(sync_pos, down_pos, ph, c + dc, frac_at, drift, commit=True,
                                          timing=c + dt)
        self.rejected += 1
        return None

    def _frame_at(self, sync_pos: int, down_pos: int, phase: int, c_int: float, frac_at, drift: float,
                  commit: bool = True, timing: float | None = None):
        """``c_int`` = ganzzahlige Ablage (Bins), ``timing`` = Zeitversatz in Chips (Standard = c_int)."""
        n, step = self.n, OS * self.n
        shift = int(round(OS * (c_int if timing is None else timing)))  # auf ½ Chip gerundet
        sync_vals = []
        for i in range(2):
            pos = sync_pos + shift + i * step
            sp = self._spec_cfo(pos, phase, c_int + frac_at(pos), drift=drift)
            if sp is None:
                return "wait"
            sync_vals.append(int(np.argmax(np.abs(sp))))
        sync_word = ((round(sync_vals[0] / 8) & 0xF) << 4) | (round(sync_vals[1] / 8) & 0xF)
        if self.sync_filter is not None and sync_word != self.sync_filter:
            self.rejected += 1
            return None
        data_pos = down_pos + int(round(OS * 2.25 * n)) + shift
        return self._decode_from(data_pos, phase, c_int + frac_at(data_pos), drift, sync_word, commit)

    def _demod(self, pos: int, phase: int, state: list[float], count: int, snr: list[float]) -> list[int] | None:
        """``state`` = [Ablage, Drift] in Bins bzw. Bins/Symbol; wird nachgeführt (2. Ordnung)."""
        n, step = self.n, OS * self.n
        cfo, drift = state
        out = []
        for i in range(count):
            sp = self._spec_cfo(pos + i * step, phase, cfo, drift=drift)
            if sp is None:
                return None
            mag = np.abs(sp)
            k = int(np.argmax(mag))
            out.append(k)
            # Restablage aus der Spitzenform (Nachbarbins)
            a, b, c = mag[(k - 1) % n], mag[k], mag[(k + 1) % n]
            delta = float(np.clip(0.5 * (c - a) / max(2 * b - a - c, 1e-12), -0.5, 0.5)) if b > 0 else 0.0
            drift += DRIFT_RATE_GAIN * delta
            cfo += drift + DRIFT_GAIN * delta
            noise = (np.sum(mag ** 2) - b * b) / (n - 1)
            snr.append(10 * np.log10(max(b * b / max(noise, 1e-20) / n, 1e-12)))
        state[0], state[1] = cfo, drift
        return out

    def _decode_from(self, pos: int, phase: int, cfo: float, drift: float, sync_word: int,
                     commit: bool = True):
        """commit=False: nur prüfen → ("ok", Ende) oder ("bad", pos); commit=True: Rahmen melden."""
        n, step = self.n, OS * self.n
        snr: list[float] = []
        state = [cfo, drift]
        p = LoraParams(self.sf, self.bandwidth, self.cr, self.crc, self.explicit, sync_word=sync_word)
        if self.explicit:
            hs = self._demod(pos, phase, list(state), 8, [])
            if hs is None:
                return "wait"
            header, _ = phy.decode_header(hs, p)
            if not header.ok:
                return ("bad", pos)  # kein gültiger Kopf: anderen Kandidaten versuchen
            p = LoraParams(self.sf, self.bandwidth, header.cr, header.crc, True, sync_word=sync_word)
            total = phy.symbols_for(header.length, p)
            length = header.length
        else:
            length = self.length or 0
            total = phy.symbols_for(length, p)
        symbols = self._demod(pos, phase, state, total, snr)
        if symbols is None:
            return "wait"
        decoded = phy.decode(symbols, p, None if self.explicit else length)
        end = pos + total * step
        good = not (decoded.crc_ok is False or (not decoded.payload and length))
        if not commit:
            return ("ok", end) if good else ("bad", pos)
        if not good:
            self.rejected += 1
        else:
            self.frames += 1
            hz = cfo * self.bandwidth / n
            self.on_frame(LoraFrame(p, decoded, sync_word, hz, float(np.median(snr)) if snr else 0.0,
                                    max(0, self._offset + pos - self._delay)))
        return end


class LoraReceiver:
    """Gesamtempfänger für eine Bandbreite: IQ beliebiger Rate → 2·B → Empfänger je Spreizfaktor."""

    def __init__(self, bandwidth: float, input_rate: float, on_frame: Callable[[LoraFrame], None],
                 sfs: tuple[int, ...] = (7, 8, 9, 10, 11, 12), **options):
        self.bandwidth = float(bandwidth)
        self.on_frame = on_frame
        self.sfs = tuple(sfs)
        self.options = options
        self.receivers = [SfReceiver(sf, self.bandwidth, on_frame, prefiltered=True, **options) for sf in self.sfs]
        self._filter = band_filter(self.bandwidth)
        self.set_input_rate(input_rate)

    def set_input_rate(self, rate: float) -> None:
        from fractions import Fraction

        from hamtoolbox.modi.lora.filter import PolyphaseResampler

        self.input_rate = float(rate)
        ratio = Fraction(OS * self.bandwidth / self.input_rate).limit_denominator(1000)
        self._resampler = None if ratio == 1 else PolyphaseResampler(ratio.numerator, ratio.denominator)

    @property
    def frames(self) -> int:
        return sum(r.frames for r in self.receivers)

    @property
    def rejected(self) -> int:
        return sum(r.rejected for r in self.receivers)

    def feed(self, iq: np.ndarray) -> None:
        x = np.asarray(iq, dtype=np.complex64)
        if self._resampler is not None:
            x = self._resampler.process(x)
        x = self._filter.process(x).astype(np.complex64)
        for r in self.receivers:
            r.feed(x)
