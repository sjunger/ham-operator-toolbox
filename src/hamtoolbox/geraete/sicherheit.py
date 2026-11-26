"""Sendefreigabe: Jeder Sender prüft vor dem Start, ob alle belegten Frequenzen – samt Spiegel und
Durchlassbereich des Sendegeräts – in einem Amateurfunkband liegen.

Die Prüfung ist eine Schutzschicht gegen Programmier- und Bedienfehler (keine Aussendung außerhalb der
Bänder, auch nicht mit dem Filterbereich des Sendegeräts). Dazu prüft `betrieb` jede Aussendung gegen
Genehmigungsklasse (AFuV) und IARU-Bandplan, siehe `bandplan`. Klasse A ist nur durch Gesetz und
Bandplan eingeschränkt.

Labor-Modus (`FREIGABE.labor`): Senden ausschließlich über Kabel mit Dämpfung. Bandplan und Klasse
entfallen, das Signal bleibt aber in einem Amateurfunkband (Prüfung wie beim Kabeltest).
"""

from __future__ import annotations

from dataclasses import dataclass

from hamtoolbox.geraete import bandplan

#: Amateurfunkbänder in Deutschland (AFuV, Klasse A; von Hz, bis Hz, Name). Lage der Empfangsabstimmung,
#: Sendefreigabe im Betrieb und Freigabe von Kabeltests.
AMATEURBAENDER: tuple[tuple[int, int, str], ...] = (
    (1_810_000, 2_000_000, "160 m"), (3_500_000, 3_800_000, "80 m"), (5_351_500, 5_366_500, "60 m"),
    (7_000_000, 7_200_000, "40 m"), (10_100_000, 10_150_000, "30 m"), (14_000_000, 14_350_000, "20 m"),
    (18_068_000, 18_168_000, "17 m"), (21_000_000, 21_450_000, "15 m"), (24_890_000, 24_990_000, "12 m"),
    (28_000_000, 29_700_000, "10 m"), (50_000_000, 52_000_000, "6 m"), (70_150_000, 70_200_000, "4 m"),
    (144_000_000, 146_000_000, "2 m"), (430_000_000, 440_000_000, "70 cm"), (1_240_000_000, 1_300_000_000, "23 cm"),
    (2_320_000_000, 2_450_000_000, "13 cm"), (3_400_000_000, 3_475_000_000, "9 cm"),
    (5_650_000_000, 5_850_000_000, "6 cm"), (10_000_000_000, 10_500_000_000, "3 cm"),
)


#: Sendebereiche: alle Amateurfunkbänder; Klasse und Bandplan prüft `betrieb`
SENDEBEREICHE = AMATEURBAENDER


class SendeSperre(PermissionError):
    pass


@dataclass
class Freigabe:
    """Laufzeitzustand der Sendefreigabe (vom Hauptfenster gesetzt)."""
    klasse: str = "A"
    labor: bool = False     # Labor-Modus: Senden nur über Kabel mit Dämpfung
    contest: bool = False   # Contest-Modus: Bandplan-Segmente nur als Empfehlung (siehe bandplan)


FREIGABE = Freigabe()


def betrieb(von_hz: float, bis_hz: float, bandbreite_hz: float, art: str, traeger_hz: float | None = None) -> None:
    """Wirft SendeSperre, wenn die Aussendung (belegter Bereich, Bandbreite, Art) nicht zu Genehmigungsklasse
    oder Bandplan passt. Im Labor-Modus entfällt die Prüfung (dort gilt `pruefe(..., kabeltest=True)`)."""
    if FREIGABE.labor:
        return
    grund = bandplan.pruefen(FREIGABE.klasse, von_hz, bis_hz, bandbreite_hz, art, FREIGABE.contest, traeger_hz)
    if grund:
        raise SendeSperre(grund)


#: Amateurfunkbänder (Zuweisungen nach ITU) in den Regionen 2 und 3 – für die Abstimmung; Senden dort erst mit
#: hinterlegtem Bandplan (bandplan.REGIONEN_MIT_BANDPLAN)
REGION_BAENDER: dict[int, tuple[tuple[int, int, str], ...]] = {
    2: ((1_800_000, 2_000_000, "160 m"), (3_500_000, 4_000_000, "80 m"), (5_351_500, 5_366_500, "60 m"),
        (7_000_000, 7_300_000, "40 m"), (10_100_000, 10_150_000, "30 m"), (14_000_000, 14_350_000, "20 m"),
        (18_068_000, 18_168_000, "17 m"), (21_000_000, 21_450_000, "15 m"), (24_890_000, 24_990_000, "12 m"),
        (28_000_000, 29_700_000, "10 m"), (50_000_000, 54_000_000, "6 m"), (144_000_000, 148_000_000, "2 m"),
        (420_000_000, 450_000_000, "70 cm"), (1_240_000_000, 1_300_000_000, "23 cm")),
    3: ((1_800_000, 2_000_000, "160 m"), (3_500_000, 3_900_000, "80 m"), (5_351_500, 5_366_500, "60 m"),
        (7_000_000, 7_200_000, "40 m"), (10_100_000, 10_150_000, "30 m"), (14_000_000, 14_350_000, "20 m"),
        (18_068_000, 18_168_000, "17 m"), (21_000_000, 21_450_000, "15 m"), (24_890_000, 24_990_000, "12 m"),
        (28_000_000, 29_700_000, "10 m"), (50_000_000, 54_000_000, "6 m"), (144_000_000, 148_000_000, "2 m"),
        (430_000_000, 440_000_000, "70 cm"), (1_240_000_000, 1_300_000_000, "23 cm")),
}


def amateurband(f_hz: float) -> tuple[int, int, str] | None:
    baender = REGION_BAENDER.get(bandplan.ORT.region, AMATEURBAENDER)
    return next(((a, b, n) for a, b, n in baender if a <= f_hz <= b), None)


def empfangsmitte(dial_hz: float, abstand_hz: float, nutz_hz: float = 3_000.0, mindest_hz: float = 8_000.0) -> float:
    """Mitte des Empfängers: bevorzugt Dial + Abstand. Liegt die Dial-Frequenz in einem Amateurband, bleibt
    die Mitte in diesem Band (keine Abstimmung außerhalb), mit mindestens `mindest_hz` Abstand zum
    Nutzbereich Dial … Dial + nutz_hz (Gleichanteil abseits des Signals). Außerhalb der Amateurbänder
    (z. B. ZF hinter einem LNB) bleibt es bei Dial + Abstand."""
    wunsch = dial_hz + abstand_hz
    band = amateurband(dial_hz)
    if band is None or band[0] <= wunsch <= band[1]:
        return wunsch
    # schmale Bänder (60 m: 15 kHz): Abstand und Rand schrittweise verkleinern
    for mindest in (mindest_hz, 4_000.0, 2_000.0):
        for rand in (5_000.0, 1_000.0):
            oben = dial_hz + nutz_hz + mindest
            if oben <= band[1] - rand:
                return float(band[1] - rand) if oben <= band[1] - rand - 1 and band[1] - rand - (dial_hz + nutz_hz) <= abs(abstand_hz) else oben
            unten = dial_hz - mindest
            if unten >= band[0] + rand:
                return unten
    raise SendeSperre(f"Kein Platz für die Empfängermitte im Band {band[2]} um {dial_hz / 1e6:.6f} MHz")


#: Abstand der Durchlasskante zur Bandkante (Hz)
RAND_HZ = 25_000.0


def bereich(f_hz: float) -> str | None:
    return next((n for a, b, n in SENDEBEREICHE if a <= f_hz <= b), None)


def _grenzen(f_hz: float) -> tuple[int, int, str] | None:
    return next(((a, b, n) for a, b, n in SENDEBEREICHE if a <= f_hz <= b), None)


def pruefe(mitte_hz: float, belegt_von_hz: float, belegt_bis_hz: float, durchlass_hz: float = 0.0,
           kabeltest: bool = False) -> None:
    """Wirft SendeSperre, wenn Mitte, belegter Bereich (inkl. Spiegel) oder der Durchlassbereich des
    Sendegeräts (Mitte ± durchlass/2: Breitbandrauschen, DAC-Abbilder) nicht ganz in einem Band liegen.

    `kabeltest=True` (nur Messskripte, Aussendung ausschließlich über Kabel mit Dämpfung): Mitte und
    Signal müssen in einem Amateurband liegen; Spiegel und Durchlassbereich werden nicht verlangt,
    weil der Filter des HackRF (1,75 MHz) breiter ist als die meisten KW-Bänder."""
    if kabeltest:
        band = amateurband(mitte_hz)
        for f in (mitte_hz, belegt_von_hz, belegt_bis_hz):
            if band is None or not band[0] <= f <= band[1]:
                raise SendeSperre(f"Kabeltest: {f / 1e6:.6f} MHz liegt nicht im selben Amateurband wie die Mitte")
        return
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
               rand_hz: float = RAND_HZ, kabeltest: bool = False) -> float:
    """Mitte des Sendegeräts: so nah wie möglich an `wunsch_hz`, aber so, dass der ganze Durchlassbereich
    (mit `rand_hz` Abstand) im Band liegt und das Signal innerhalb des Durchlassbereichs bleibt."""
    if kabeltest:
        band = amateurband(belegt_von_hz)
        if band is None or not band[0] <= belegt_bis_hz <= band[1]:
            raise SendeSperre(f"Kabeltest: {belegt_von_hz / 1e6:.6f} MHz liegt in keinem Amateurband")
        lo, hi = band[0], band[1]
        # zuerst wie im Betrieb: ganzer Durchlassbereich im Band, wenn das Band breit genug ist
        halb = durchlass_hz / 2
        if durchlass_hz > 0 and hi - lo >= durchlass_hz + 2 * rand_hz:
            mitte = min(max(wunsch_hz, lo + halb + rand_hz), hi - halb - rand_hz)
            if mitte - halb + rand_hz <= belegt_von_hz and belegt_bis_hz <= mitte + halb - rand_hz:
                return mitte
        # schmale Bänder (KW, 6 m): Mitte im Band halten, mindestens 8 kHz neben dem Signal
        if lo <= wunsch_hz <= hi:
            return wunsch_hz
        for abstand in (8_000, 4_000, 2_000):        # 60 m: nur 15 kHz breit
            for m in (belegt_bis_hz + abstand, belegt_von_hz - abstand):
                if lo <= m <= hi:
                    return m
        raise SendeSperre("Kabeltest: kein Platz für die Sendemitte im Band")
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
