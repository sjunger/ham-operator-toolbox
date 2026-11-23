"""Sendefreigabe: Jeder Sender prüft vor dem Start, ob alle belegten Frequenzen in einem
erlaubten Bereich liegen. Die Bereiche entsprechen der Klasse E (Deutschland) für die Bänder,
die HAM Operator Toolbox bisher bedient; weitere Bänder werden mit den CAT-Geräten (Phase 4) ergänzt.

Die Prüfung ist eine Schutzschicht gegen Programmier- und Bedienfehler. Verantwortlich für jede
Aussendung bleibt der Funkamateur.
"""

from __future__ import annotations

#: (von Hz, bis Hz, Name)
SENDEBEREICHE: tuple[tuple[int, int, str], ...] = (
    (2_320_000_000, 2_450_000_000, "13 cm"),
    (5_650_000_000, 5_850_000_000, "6 cm"),
)


class SendeSperre(PermissionError):
    pass


#: Abstand der Durchlasskante zur Bandkante (Hz)
RAND_HZ = 25_000.0


def bereich(f_hz: float) -> str | None:
    return next((n for a, b, n in SENDEBEREICHE if a <= f_hz <= b), None)


def _grenzen(f_hz: float) -> tuple[int, int, str] | None:
    return next(((a, b, n) for a, b, n in SENDEBEREICHE if a <= f_hz <= b), None)


def pruefe(mitte_hz: float, belegt_von_hz: float, belegt_bis_hz: float, durchlass_hz: float = 0.0) -> None:
    """Wirft SendeSperre, wenn Mitte, belegter Bereich (inkl. Spiegel) oder der Durchlassbereich des
    Sendegeräts (Mitte ± durchlass/2: Breitbandrauschen, DAC-Abbilder) nicht ganz in einem Band liegen."""
    spiegel_von = 2 * mitte_hz - belegt_bis_hz
    spiegel_bis = 2 * mitte_hz - belegt_von_hz
    punkte = [mitte_hz, belegt_von_hz, belegt_bis_hz, spiegel_von, spiegel_bis]
    if durchlass_hz > 0:
        punkte += [mitte_hz - durchlass_hz / 2, mitte_hz + durchlass_hz / 2]
    band = _grenzen(mitte_hz)
    for f in punkte:
        if band is None or not band[0] <= f <= band[1]:
            raise SendeSperre(f"Senden auf {f / 1e6:.6f} MHz nicht freigegeben "
                              f"(erlaubt: {', '.join(n for *_, n in SENDEBEREICHE)})")


def sendemitte(belegt_von_hz: float, belegt_bis_hz: float, wunsch_hz: float, durchlass_hz: float,
               rand_hz: float = RAND_HZ) -> float:
    """Mitte des Sendegeräts: so nah wie möglich an `wunsch_hz`, aber so, dass der ganze Durchlassbereich
    (mit `rand_hz` Abstand) im Band liegt und das Signal innerhalb des Durchlassbereichs bleibt."""
    band = _grenzen(belegt_von_hz)
    if band is None or not band[0] <= belegt_bis_hz <= band[1]:
        raise SendeSperre(f"Senden auf {belegt_von_hz / 1e6:.6f} MHz nicht freigegeben "
                          f"(erlaubt: {', '.join(n for *_, n in SENDEBEREICHE)})")
    if durchlass_hz <= 0:
        return wunsch_hz
    halb = durchlass_hz / 2
    mitte = min(max(wunsch_hz, band[0] + halb + rand_hz), band[1] - halb - rand_hz)
    if belegt_von_hz < mitte - halb + rand_hz or belegt_bis_hz > mitte + halb - rand_hz:
        raise SendeSperre(f"Signal bei {belegt_von_hz / 1e6:.6f} MHz liegt zu nah an der Bandkante {band[2]}: "
                          f"der Durchlassbereich des Sendegeräts ({durchlass_hz / 1e3:.0f} kHz) passt nicht ins Band")
    return mitte
