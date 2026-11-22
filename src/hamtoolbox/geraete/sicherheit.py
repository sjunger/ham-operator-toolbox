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


def bereich(f_hz: float) -> str | None:
    return next((n for a, b, n in SENDEBEREICHE if a <= f_hz <= b), None)


def pruefe(mitte_hz: float, belegt_von_hz: float, belegt_bis_hz: float) -> None:
    """Wirft SendeSperre, wenn Mitte oder belegter Bereich (inkl. Spiegel) außerhalb liegen."""
    spiegel_von = 2 * mitte_hz - belegt_bis_hz
    spiegel_bis = 2 * mitte_hz - belegt_von_hz
    for f in (mitte_hz, belegt_von_hz, belegt_bis_hz, spiegel_von, spiegel_bis):
        if bereich(f) is None:
            raise SendeSperre(f"Senden auf {f / 1e6:.6f} MHz nicht freigegeben "
                              f"(erlaubt: {', '.join(n for *_, n in SENDEBEREICHE)})")
