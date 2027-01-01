"""Höchste erlaubte Sendeleistung je Band und Genehmigungsklasse – nur Anzeige und Warnung, keine Sperre: die App kennt
die wirkliche Leistung meist nicht (sie steht im Ausrüstungsprofil oder im Messprotokoll der Gerätefreigabe).

Quellen, gelesen im Original (01.01.2027):
* DL  AFuV Anlage 1 (BGBl. 2024 I Nr. 175); für Gäste die CEPT-Klasse A bzw. E
* K   47 CFR 97.313
* VE  ISED RBR-4, Abschnitt 10; Fußnoten 5.67A, 5.80A und C21
* VK  Amateur Stations Class Licence 2023, Schedule 2 („radiated power“ in pX = PEP bzw. pY = mittlere Leistung)
* G   Ofcom OFW611 (21.02.2024), Tabellen A bis C
* JA  Regierungserlass 245/2001, Artikel 3 (Grenze des Funkerzeugnisses; die Stationslizenz kann enger sein)
Für andere Länder und für Gäste außerhalb Deutschlands ist nichts hinterlegt, dort zeigt die App nichts an.
"""

from __future__ import annotations

from dataclasses import dataclass

from hamtoolbox.geraete import landesklassen

PEP, TRAEGER, MITTEL, ERP, EIRP = "PEP", "carrier", "mean", "ERP", "EIRP"


@dataclass(frozen=True)
class Grenze:
    watt: float
    art: str
    quelle: str
    hinweis: str = ""

    @property
    def abgestrahlt(self) -> bool:
        """Strahlungsleistung: hängt auch von Antenne und Kabel ab, die Senderleistung allein sagt nichts Sicheres."""
        return self.art in (ERP, EIRP)

    @property
    def text(self) -> str:
        return f"{watt_text(self.watt)} {self.art}"


def watt_text(watt: float) -> str:
    if watt < 1:
        return f"{watt * 1e3:.3g} mW"
    return f"{watt:.3g} W" if watt < 1000 else f"{watt:.0f} W"


# Zeilen: (von MHz, bis MHz, Werte je Klasse in der Reihenfolge der Klassen, Art, Hinweis); ein Wert None = Band nicht erlaubt.
# Die erste passende Zeile gilt.
_DL_WE = "At weekends 750 W PEP (class A) or 100 W PEP (class E)"
_DL = (
    (0.1357, 0.1378, (1, None, None), ERP, ""), (0.472, 0.479, (1, None, None), ERP, ""),
    (1.81, 1.85, (750, 100, None), PEP, ""), (1.85, 1.89, (75, 75, None), PEP, _DL_WE),
    (1.89, 2.0, (10, 10, None), PEP, _DL_WE), (3.5, 3.8, (750, 100, None), PEP, ""),
    (5.3515, 5.3665, (9.14, None, None), ERP, ""), (7.0, 7.2, (750, None, None), PEP, ""),
    (10.1, 10.15, (150, None, None), PEP, ""), (14.0, 14.35, (750, None, None), PEP, ""),
    (18.068, 18.168, (750, None, None), PEP, ""), (21.0, 21.45, (750, 100, None), PEP, ""),
    (24.89, 24.99, (750, None, None), PEP, ""), (28.0, 29.7, (750, 100, (10, ERP)), PEP, ""),
    (50.0, 50.4, (750, None, None), PEP, ""), (50.4, 52.0, (25, None, None), PEP, ""),
    (144, 146, (750, 75, (6.1, ERP)), PEP, ""), (430, 440, (750, 75, (6.1, ERP)), PEP, ""),
    (1247, 1263, (3.05, 3.05, None), ERP, ""), (1240, 1300, (750, 75, None), PEP, ""),
    (2320, 2450, (75, 5, None), PEP, ""), (3400, 3475, (75, 5, None), PEP, ""), (5650, 5850, (75, 5, None), PEP, ""),
    (10000, 10500, (75, 5, None), PEP, ""),
)

# Klassen: Full, Intermediate, Foundation
_UK = (
    (0.1357, 0.1378, (1, 1, 1), ERP, ""), (0.472, 0.479, (5, None, None), EIRP, ""),
    (1.81, 1.85, (1000, 100, 25), PEP, ""), (1.85, 2.0, (32, 32, 25), PEP, ""), (3.5, 3.8, (1000, 100, 25), PEP, ""),
    (5.2585, 5.4065, (100, None, None), PEP, "Not more than 200 W EIRP"), (7.0, 7.2, (1000, 100, 25), PEP, ""),
    (10.1, 10.15, (400, 100, 25), PEP, ""), (14.0, 14.35, (1000, 100, 25), PEP, ""),
    (18.068, 18.168, (1000, 100, 25), PEP, ""), (21.0, 21.45, (1000, 100, 25), PEP, ""),
    (24.89, 24.99, (1000, 100, 25), PEP, ""), (28.0, 29.7, (1000, 100, 25), PEP, ""), (50, 51, (1000, 100, 25), PEP, ""),
    (51, 52, (100, 100, 25), PEP, ""), (70.0, 70.5, (160, 100, 25), PEP, ""), (144, 146, (1000, 100, 25), PEP, ""),
    (430, 432, (40, 40, 25), ERP, ""), (432, 440, (400, 100, 25), PEP, ""), (1240, 1325, (400, 100, None), PEP, ""),
    (2310, 2400, (400, 100, None), PEP, ""), (2400, 2450, (400, 100, 2), PEP, ""), (3400, 3410, (400, 100, None), PEP, ""),
    (5650, 5850, (400, 100, 2), PEP, ""), (10000, 10500, (400, 100, 1), PEP, ""),
    (24000, 24050, (1000, 100, None), PEP, ""), (24050, 24250, (400, 100, None), PEP, ""),
    (47000, 47200, (1000, 100, None), PEP, ""), (75875, 76000, (1000, 100, None), PEP, ""),
    (77500, 78000, (1000, 100, None), PEP, ""), (75500, 81000, (400, 100, None), PEP, ""),
    (122250, 123000, (400, 100, None), PEP, ""), (134000, 136000, (1000, 100, None), PEP, ""),
    (136000, 141000, (400, 100, None), PEP, ""), (248000, 250000, (1000, 100, None), PEP, ""),
    (241000, 248000, (400, 100, None), PEP, ""),
)

# Klassen: Advanced, Standard, Foundation. Sprache in SSB darf mehr, die App sendet keine.
_AU_SSB = "SSB voice: 400 W PEP (Advanced), 100 W PEP (Standard). The licence speaks of radiated power"
_VK = ((0.1357, 0.1378, (1, None, None), EIRP, ""), (0.472, 0.479, (5, None, None), EIRP, ""),
       (1.8, 10500, (120, 30, (10, PEP)), MITTEL, _AU_SSB))


def _usa(mhz: float, name: str, region: int) -> Grenze:
    q = "47 CFR 97.313"
    anfaenger = name in ("Novice", "Technician")
    if 0.1357 <= mhz <= 0.1378:
        return Grenze(1, EIRP, q, "Transmitter not more than 1500 W PEP")
    if 0.472 <= mhz <= 0.479:
        return Grenze(5, EIRP, q, "1 W EIRP in Alaska within 800 km of Russia. Transmitter not more than 500 W PEP")
    if 5.3 <= mhz <= 5.41:
        return Grenze(9.15 if 5.3515 <= mhz <= 5.3665 else 100, ERP, q)
    if 10.1 <= mhz <= 10.15 or (region in (1, 3) and 7.05 <= mhz <= 7.075) or (anfaenger and mhz <= 28.5):
        return Grenze(200, PEP, q)
    if name == "Novice" and 222 <= mhz <= 225:
        return Grenze(25, PEP, q)
    if name == "Novice" and 1240 <= mhz <= 1300:
        return Grenze(5, PEP, q)
    return Grenze(1500, PEP, q, "50 W PEP in some areas near military sites" if 420 <= mhz <= 450 or 902 <= mhz <= 928 else "")


def _kanada(mhz: float, name: str, traeger: bool) -> Grenze:
    q = "ISED RBR-4, section 10"
    if 0.1357 <= mhz <= 0.1378:
        return Grenze(1, EIRP, "ISED RBR-4, footnote 5.67A")
    if 0.472 <= mhz <= 0.479:
        return Grenze(1, EIRP, "ISED RBR-4, footnote 5.80A", "The footnote allows administrations to permit 5 W EIRP")
    if 5.3 <= mhz <= 5.41:
        return Grenze(100, ERP, "ISED RBR-4, footnote C21")
    if name == "Advanced":
        return Grenze(750, TRAEGER, q) if traeger else Grenze(2250, PEP, q)
    return Grenze(190, TRAEGER, q) if traeger else Grenze(560, PEP, q)


def _japan(mhz: float, name: str) -> Grenze | None:
    watt = {"2nd Class": 200, "3rd Class": 50, "4th Class": 10 if mhz <= 30 else 20}.get(name)
    return None if watt is None else Grenze(watt, PEP, "Cabinet Order 245/2001, Article 3",
                                            "The licence of your station can set a lower limit")


def _tabelle(zeilen, mhz: float, spalte: int, quelle: str) -> Grenze | None:
    for von, bis, werte, art, hinweis in zeilen:
        if von <= mhz <= bis:
            w = werte[spalte]
            if w is None:
                return None
            return Grenze(*w, quelle, hinweis) if isinstance(w, tuple) else Grenze(w, art, quelle, hinweis)
    return None


def grenze(hz: float, klasse: str, land: str = "DL", eigen: bool = False, region: int = 1, traeger: bool = False,
           wochenende: bool = False) -> Grenze | None:
    """Grenze bei `hz` für `klasse` (A/E/N oder „K:General“); None: nicht hinterlegt oder dort nicht erlaubt.
    `traeger`: Telegrafie, FM und andere Aussendungen, die nicht in SSB laufen (Kanada). `wochenende`: 160 m in Deutschland."""
    mhz = hz / 1e6
    if (land or "DL") == "DL":
        k = landesklassen.im_ausland(klasse)
        if k not in ("A", "E", "N") or (k == "N" and ":" in klasse):
            return None
        if wochenende and 1.85 < mhz <= 2.0 and k in ("A", "E"):
            return Grenze(750 if k == "A" else 100, PEP, "AFuV, Annex 1, No. 15",
                          "Weekend rule; on weekdays 75 W PEP (1850–1890 kHz) or 10 W PEP (above)")
        return _tabelle(_DL, mhz, "AEN".index(k), "AFuV, Annex 1")
    r = landesklassen.land(land) if eigen else None
    if r is None:
        return None
    k = landesklassen.finde(klasse if ":" in klasse else landesklassen.passend(land, klasse))
    if k is None or k not in r.klassen or not any(z.von <= hz <= z.bis for z in k.zeilen):
        return None
    spalte = r.klassen.index(k)
    f = landesklassen.familie(land)
    if f == "K":
        return _usa(mhz, k.name, region)
    if f == "VE":
        return _kanada(mhz, k.name, traeger)
    if f == "VK":
        return _tabelle(_VK, mhz, spalte, "Amateur Stations Class Licence 2023, Schedule 2")
    if f == "G":
        return _tabelle(_UK, mhz, spalte, "Ofcom OFW611, 2024")
    return _japan(mhz, k.name) if f == "JA" else None


def bewerten(g: Grenze, watt: float) -> str:
    """„ok“, „hoch“ (über der Grenze), „pruefen“ (über dem Zahlenwert einer Strahlungsleistung) oder „“ (Leistung
    unbekannt). 1 % Spielraum für gerundete Angaben."""
    if watt <= 0:
        return ""
    return "ok" if watt <= g.watt * 1.01 else "pruefen" if g.abgestrahlt else "hoch"
