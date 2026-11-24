"""Datei-Quelle und Datei-Senke als vollwertige Geräte (Entwicklung und Tests ohne Hardware).

Quelle: SigMF (`.sigmf-meta` + `.sigmf-data`, Formate ci8/ci16/cf32), `.npy` (complex),
`.cs8` (HackRF, int8 I/Q) und I/Q-WAV (2 Kanäle). Abgespielt wird in Echtzeit, auf Wunsch in
Schleife. Rate und Mittenfrequenz kommen aus den Metadaten oder aus der Kennung:
`datei:/pfad/aufnahme.cs8?rate=2000000&f=2320000000&schleife=1`.

Senke: schreibt SigMF (cf32) mit Mittenfrequenz, Rate und Zeitstempel.
"""

from __future__ import annotations

import json
import threading
import time
import wave
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

from hamtoolbox import __version__
from hamtoolbox.geraete.basis import (Faehigkeiten, GeraeteFehler, IqBlock, RxQuelle, SendeQuelle, TxSenke)

BLOCK = 16384


def _sigmf_daten_pfad(meta: Path) -> Path:
    return meta.with_name(meta.name[: -len(".sigmf-meta")] + ".sigmf-data")


def lade_iq(pfad: Path, rate: float | None = None, mitte_hz: float | None = None
            ) -> tuple[np.ndarray, float, float]:
    """Ganze Datei als complex64 laden. Rückgabe (Samples, Rate, Mittenfrequenz)."""
    name = pfad.name.lower()
    if name.endswith(".sigmf-meta") or name.endswith(".sigmf-data"):
        meta_pfad = pfad if name.endswith(".sigmf-meta") else pfad.with_name(name[:-5] + "meta")
        meta = json.loads(meta_pfad.read_text(encoding="utf-8"))
        g = meta["global"]
        typ = g["core:datatype"]
        roh_pfad = _sigmf_daten_pfad(meta_pfad)
        if typ in ("ci8", "ci8_le"):
            r = np.fromfile(roh_pfad, np.int8).astype(np.float32) / 128.0
        elif typ in ("ci16_le", "ci16"):
            r = np.fromfile(roh_pfad, "<i2").astype(np.float32) / 32768.0
        elif typ in ("cf32_le", "cf32"):
            r = np.fromfile(roh_pfad, "<f4")
        else:
            raise GeraeteFehler(f"SigMF-Format {typ} wird nicht unterstützt")
        x = (r[0::2] + 1j * r[1::2]).astype(np.complex64)
        caps = meta.get("captures", [{}])
        return x, float(g["core:sample_rate"]), float(caps[0].get("core:frequency", mitte_hz or 0.0))
    if name.endswith(".npy"):
        x = np.load(pfad).astype(np.complex64)
    elif name.endswith(".cs8"):
        r = np.fromfile(pfad, np.int8).astype(np.float32) / 128.0
        x = (r[0::2] + 1j * r[1::2]).astype(np.complex64)
    elif name.endswith(".wav"):
        with wave.open(str(pfad), "rb") as w:
            if w.getnchannels() != 2 or w.getsampwidth() != 2:
                raise GeraeteFehler("I/Q-WAV braucht 2 Kanäle mit 16 bit")
            rate = rate or float(w.getframerate())
            r = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768.0
        x = (r[0::2] + 1j * r[1::2]).astype(np.complex64)
    else:
        raise GeraeteFehler(f"Unbekanntes Dateiformat: {pfad.name}")
    if not rate:
        raise GeraeteFehler(f"Abtastrate für {pfad.name} unbekannt (in der Kennung ?rate=… angeben)")
    return x, float(rate), float(mitte_hz or 0.0)


def zerlege_kennung(kennung: str) -> tuple[Path, dict[str, str]]:
    teile = urlsplit(kennung)
    pfad = kennung[len("datei:"):].split("?", 1)[0] if kennung.startswith("datei:") else teile.path
    werte = {k: v[0] for k, v in parse_qs(teile.query).items()}
    return Path(pfad).expanduser(), werte


class DateiQuelle(RxQuelle):
    """Spielt eine I/Q-Datei in Echtzeit ab (oder so schnell wie möglich mit `echtzeit=False`)."""

    def __init__(self, kennung: str, ppm: float = 0.0, echtzeit: bool = True):
        super().__init__(ppm)
        self.kennung = kennung
        self.pfad, werte = zerlege_kennung(kennung)
        self.name = f"Datei {self.pfad.name}"
        self._rate_vorgabe = float(werte["rate"]) if "rate" in werte else None
        self._f_vorgabe = float(werte["f"]) if "f" in werte else None
        self.schleife = werte.get("schleife", "1") not in ("0", "nein", "false")
        # Zeit des ersten Samples: ?t0=Unixzeit (z. B. für Aufnahmen mit Slotbezug); sonst „jetzt“
        self.t0 = float(werte["t0"]) if "t0" in werte else None
        self.echtzeit = echtzeit and werte.get("echtzeit", "1") not in ("0", "nein", "false")
        self._daten: np.ndarray | None = None
        self.rate = 0.0
        self.mitte_hz = 0.0
        self._faden: threading.Thread | None = None
        self._halt = threading.Event()

    @property
    def faehigkeiten(self) -> Faehigkeiten:
        return Faehigkeiten(True, False, 0, 1e12, (self.rate,) if self.rate else (), hinweis="Aufnahme")

    def oeffnen(self) -> None:
        if not self.pfad.exists():
            raise GeraeteFehler(f"Datei nicht gefunden: {self.pfad}")
        self._daten, self.rate, self.mitte_hz = lade_iq(self.pfad, self._rate_vorgabe, self._f_vorgabe)

    def starte_empfang(self, mitte_hz: float, rate: float, beim_block: Callable[[IqBlock], None]) -> None:
        # Mitte und Rate stehen in der Datei fest; die Wünsche werden nur angezeigt
        if self._daten is None:
            self.oeffnen()
        self.stoppe_empfang()
        self._halt.clear()
        self._faden = threading.Thread(target=self._lauf, args=(beim_block,), name="datei-quelle", daemon=True)
        self._faden.start()

    def _lauf(self, beim_block: Callable[[IqBlock], None]) -> None:
        x = self._daten
        assert x is not None
        t_start = self.t0 if self.t0 is not None else time.time()
        t_wand = time.time()
        index = 0
        pos = 0
        while not self._halt.is_set():
            if pos >= len(x):
                if not self.schleife:
                    break
                pos = 0
            teil = x[pos:pos + BLOCK]
            beim_block(IqBlock(teil, index, self.rate, self.mitte_hz, t_start + index / self.rate))
            pos += len(teil)
            index += len(teil)
            if pos >= len(x) and self.schleife and self.t0 is not None:
                break  # mit festem Zeitbezug nicht wiederholen
            if self.echtzeit:
                warten = t_wand + index / self.rate - time.time()
                if warten > 0:
                    self._halt.wait(warten)

    def stoppe_empfang(self) -> None:
        self._halt.set()
        if self._faden and self._faden.is_alive() and self._faden is not threading.current_thread():
            self._faden.join(timeout=2)
        self._faden = None

    def setze_frequenz(self, mitte_hz: float) -> None:
        pass  # Datei hat eine feste Mitte

    @property
    def empfaengt(self) -> bool:
        return bool(self._faden and self._faden.is_alive())


class DateiSenke(TxSenke):
    """Schreibt das Sendesignal als SigMF (cf32) – zum Prüfen von Encodern ohne Hardware."""

    def __init__(self, kennung: str, ppm: float = 0.0):
        super().__init__(ppm)
        self.kennung = kennung
        self.pfad, _ = zerlege_kennung(kennung)
        self.name = f"Datei-Senke {self.pfad.name}"
        self._faden: threading.Thread | None = None
        self._halt = threading.Event()
        self.geschrieben = 0

    @property
    def faehigkeiten(self) -> Faehigkeiten:
        return Faehigkeiten(False, True, 0, 1e12, ())

    def starte_senden(self, mitte_hz: float, rate: float, quelle: SendeQuelle,
                      beim_ende: Callable[[], None] | None = None,
                      belegt_hz: tuple[float, float] | None = None, kabeltest: bool = False) -> None:
        self.stoppe_senden()
        self._halt.clear()
        self.geschrieben = 0
        basis = self.pfad
        if basis.name.endswith(".sigmf-meta") or basis.name.endswith(".sigmf-data"):
            basis = basis.with_name(basis.name.rsplit(".sigmf-", 1)[0])
        meta = basis.with_name(basis.name + ".sigmf-meta")
        daten = basis.with_name(basis.name + ".sigmf-data")
        meta.parent.mkdir(parents=True, exist_ok=True)
        jetzt = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        meta.write_text(json.dumps({
            "global": {"core:datatype": "cf32_le", "core:sample_rate": rate, "core:version": "1.0.0",
                       "core:recorder": f"HAM Operator Toolbox {__version__}", "core:description": "Sendesignal"},
            "captures": [{"core:sample_start": 0, "core:frequency": mitte_hz, "core:datetime": jetzt}],
            "annotations": []}, indent=1), encoding="utf-8")

        def lauf():
            with open(daten, "wb") as fh:
                while not self._halt.is_set():
                    teil = quelle(BLOCK)
                    if teil is None:
                        break
                    v = np.empty(2 * len(teil), "<f4")
                    v[0::2], v[1::2] = teil.real, teil.imag
                    fh.write(v.tobytes())
                    self.geschrieben += len(teil)
            if beim_ende:
                beim_ende()

        self._faden = threading.Thread(target=lauf, name="datei-senke", daemon=True)
        self._faden.start()

    def stoppe_senden(self) -> None:
        self._halt.set()
        if self._faden and self._faden.is_alive() and self._faden is not threading.current_thread():
            self._faden.join(timeout=5)
        self._faden = None

    @property
    def sendet(self) -> bool:
        return bool(self._faden and self._faden.is_alive())
