"""Transverter an einem CAT-Transceiver: mehrere je Gerät, jeder für einen Frequenzbereich (Nutzer 05.12.2026).

Die App rechnet überall mit der wahren Frequenz (HF, z. B. 144,174 MHz): Bandprüfung, Log, Spots, Anzeige. Nur an der
Grenze zum Transceiver wird auf die Zwischenfrequenz (ZF, z. B. 28,174 MHz) umgerechnet. Meist liegt der Oszillator
unter der HF (ZF = HF − LO). Kehrlage: LO über der HF, ZF = LO − HF; die ZF sinkt, wenn die HF steigt, und die
Seitenbänder sind vertauscht – der Treiber stellt das Gerät dann auf LSB statt USB, das Audio bleibt gleich.

Im Geräteeintrag (`verstaerkung["transverter"]`) als Text ohne Komma und Gleichheitszeichen, je Transverter
„HF von/HF bis/ZF von/Korrektur Hz/Leistung“, durch Semikolon getrennt: „144/146/28/0/0.1;432/434/28/-350/“.
Bei Kehrlage folgt als sechstes Feld ein „k“.
Leistung: Anteil 0 … 1 der Transceiverleistung am Transvertereingang, leer = nicht über CAT einstellen.
"""

from __future__ import annotations

from dataclasses import dataclass

from hamtoolbox.geraete import sicherheit

#: Vorschläge für neue Einträge: Bezeichnung, HF von, HF bis, ZF von (MHz)
VORLAGEN = (("2 m", 144.0, 146.0, 28.0), ("70 cm", 432.0, 434.0, 28.0), ("23 cm", 1296.0, 1298.0, 144.0),
            ("13 cm", 2320.0, 2322.0, 144.0), ("9 cm", 3400.0, 3402.0, 144.0), ("6 cm", 5760.0, 5762.0, 144.0),
            ("3 cm", 10368.0, 10370.0, 144.0))


@dataclass(frozen=True)
class Transverter:
    hf_von_hz: float
    hf_bis_hz: float
    zf_von_hz: float
    korrektur_hz: float = 0.0          # Abweichung des Transverter-Oszillators (+ = schwingt zu hoch)
    leistung: float | None = None      # Steuerleistung über CAT (0 … 1), None = nicht einstellen
    kehrlage: bool = False             # Oszillator über der HF

    @property
    def lo_hz(self) -> float:
        return self.hf_von_hz + (self.zf_von_hz if self.kehrlage else -self.zf_von_hz) + self.korrektur_hz

    @property
    def name(self) -> str:
        b = sicherheit.amateurband(self.hf_von_hz) or sicherheit.amateurband(self.hf_bis_hz)
        return b[2] if b else f"{self.hf_von_hz / 1e6:g} MHz"

    def zf(self, hf_hz: float) -> float:
        return self.lo_hz - hf_hz if self.kehrlage else hf_hz - self.lo_hz

    def hf(self, zf_hz: float) -> float:
        return self.lo_hz - zf_hz if self.kehrlage else zf_hz + self.lo_hz

    def deckt(self, hf_hz: float) -> bool:
        return self.hf_von_hz <= hf_hz <= self.hf_bis_hz

    def deckt_zf(self, zf_hz: float) -> bool:
        return self.deckt(self.hf(zf_hz))


def fehler(liste: list[Transverter]) -> str | None:
    """Erster Fehler der Liste als Meldung für den Nutzer, None = in Ordnung."""
    for t in liste:
        wo = f"{t.hf_von_hz / 1e6:g}–{t.hf_bis_hz / 1e6:g} MHz"
        if t.hf_bis_hz <= t.hf_von_hz:
            return f"{wo}: “RF to” must be higher than “RF from”"
        if t.zf_von_hz <= 0 or t.lo_hz <= 0:
            return f"{wo}: the radio frequency (IF) must be lower than the band frequency (RF)"
        if sicherheit.amateurband(t.hf_von_hz) is None and sicherheit.amateurband(t.hf_bis_hz) is None:
            return f"{wo} is outside the amateur bands"
        if sicherheit.amateurband(t.zf_von_hz) is None:
            return f"{wo}: radio frequency (IF) {t.zf_von_hz / 1e6:g} MHz is outside the amateur bands"
    s = sorted(liste, key=lambda t: t.hf_von_hz)
    for a, b in zip(s, s[1:]):
        if b.hf_von_hz < a.hf_bis_hz:
            return (f"{a.hf_von_hz / 1e6:g}–{a.hf_bis_hz / 1e6:g} MHz and {b.hf_von_hz / 1e6:g}–{b.hf_bis_hz / 1e6:g} "
                    "MHz overlap")
    return None


def lesen(text: object) -> list[Transverter]:
    """Text aus dem Geräteeintrag; wirft ValueError, statt einen unlesbaren Eintrag still zu übergehen (die App würde
    sonst ohne Umrechnung auf der HF abstimmen)."""
    aus = []
    for teil in str(text or "").split(";"):
        if not teil.strip():
            continue
        f = [x.strip() for x in teil.split("/")]
        if len(f) not in (5, 6) or len(f) == 6 and f[5] not in ("", "k"):
            raise ValueError(f"Transverter entry “{teil.strip()}” is not readable")
        try:
            aus.append(Transverter(float(f[0]) * 1e6, float(f[1]) * 1e6, float(f[2]) * 1e6, float(f[3] or 0),
                                   float(f[4]) if f[4] else None, len(f) == 6 and f[5] == "k"))
        except ValueError as exc:
            raise ValueError(f"Transverter entry “{teil.strip()}” is not readable") from exc
    if (m := fehler(aus)) is not None:
        raise ValueError(f"Transverter {m}")
    return aus


def schreiben(liste: list[Transverter]) -> str:
    return ";".join("/".join((f"{t.hf_von_hz / 1e6:.12g}", f"{t.hf_bis_hz / 1e6:.12g}", f"{t.zf_von_hz / 1e6:.12g}",
                              f"{t.korrektur_hz:g}", "" if t.leistung is None else f"{t.leistung:g}") + (("k",) if t.kehrlage else ()))
                    for t in liste)
