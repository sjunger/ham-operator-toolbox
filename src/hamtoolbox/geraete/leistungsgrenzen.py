"""Höchste erlaubte Sendeleistung je Band und Genehmigungsklasse – nur Anzeige und Warnung, keine Sperre: die App kennt
die wirkliche Leistung meist nicht (sie steht im Ausrüstungsprofil oder im Messprotokoll der Gerätefreigabe).

Quellen, gelesen im Original (01.01.2027):
* DL  AFuV Anlage 1 (BGBl. 2024 I Nr. 175); für Gäste die CEPT-Klasse A bzw. E
* K   47 CFR 97.313
* VE  ISED RBR-4, Abschnitt 10; Fußnoten 5.67A, 5.80A und C21
* VK  Amateur Stations Class Licence 2023, Schedule 2 („radiated power“ in pX = PEP bzw. pY = mittlere Leistung)
* G   Ofcom OFW611 (21.02.2024), Tabellen A bis C
* JA  Regierungserlass 245/2001, Artikel 3 (Grenze des Funkerzeugnisses; die Stationslizenz kann enger sein)
* OE  Frequenznutzungsverordnung, Anlage 4 (BGBl. II Nr. 61/2023)
* HB  VVNF Artikel 6 (Hilfstabelle des BAKOM, 27.10.2025)
* F   ARCEP-Beschluss 19-1412 (Region 1); eine spätere Änderung ist nicht ausgeschlossen
* PA  Regeling gebruik van frequentieruimte met meldingsplicht 2015, Bijlage 1 (Auszug von radio-examen.nl, Mai 2026)
In DL, OE, HB, F und PA gilt die Tabelle auch für Gäste mit CEPT-Klasse (T/R 61-01 und ECC/REC (05)06: es gelten die
Vorschriften des Gastlands). Für alle anderen Länder ist nichts hinterlegt, dort zeigt die App nichts an.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from hamtoolbox.geraete import landesklassen

PEP, TRAEGER, MITTEL, ERP, EIRP = "PEP", "carrier", "mean", "ERP", "EIRP"


@dataclass(frozen=True)
class Grenze:
    watt: float
    art: str
    quelle: str
    hinweis: str = ""
    mit_bewilligung: float = 0.0         # bis hierhin mit besonderer Bewilligung (Österreich)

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

# Länder ohne eigene Klassen in der App: volle Genehmigung, Einsteiger (CEPT A, E).
_OE_X = "Level C or High Power in your licence allows more, up to 1000 W PEP"
_OE_EME = "High Power (up to 1000 W PEP, on application) only for EME and meteor scatter with at least 15 dBd antenna gain"
_OE = (
    (0.1357, 0.1378, (1, None), ERP, ""), (0.472, 0.479, (1, None), EIRP, ""), (1.81, 1.85, (200, 100), PEP, ""),
    (1.85, 2.0, (100, 100), PEP, ""), (3.5, 3.8, (200, 100), PEP, _OE_X), (5.3515, 5.3665, (15, None), EIRP, ""),
    (7.0, 7.2, (200, None), PEP, _OE_X), (10.1, 10.15, (200, None), PEP, ""), (14.0, 14.35, (200, None), PEP, _OE_X),
    (18.068, 18.168, (200, None), PEP, _OE_X), (21.0, 21.45, (200, 100), PEP, _OE_X), (24.89, 24.99, (200, None), PEP, _OE_X),
    (28.0, 29.7, (200, 100), PEP, _OE_X), (50, 52, (200, None), PEP, ""),
    (52, 54, (100, None), PEP, "For research and development projects only"),
    (144, 146, (200, 100), PEP, _OE_EME), (430, 439.1, (200, 100), PEP, _OE_EME), (439.1, 440, (None, None), PEP, ""),
    (1240, 1300, (10, None), PEP, ""), (10368, 10370, (10_000, None), EIRP, ""), (2304, 250_000, (200, None), PEP, ""),
)
_HB = (
    (0.1357, 0.1378, (1, None), ERP, ""), (0.472, 0.479, (5, None), EIRP, ""), (5.3515, 5.3665, (15, None), EIRP, ""),
    (1.81, 29.7, (1000, 100), PEP, ""), (50, 52, (100, None), PEP, ""), (70.0, 70.5, (25, None), ERP, ""),
    (144, 440, (1000, 50), PEP, ""), (1240, 1260, (1000, None), PEP, "Use must be reported to OFCOM first"),
    (1260, 1300, (1000, None), PEP, ""), (2300, 2450, (100, None), PEP, "More than 20 W must be reported to OFCOM first"),
    (5650, 10500, (100, None), PEP, ""), (24000, 250_000, (10, None), PEP, ""),
)
_F = (
    (0.1357, 0.1378, (1, None), EIRP, ""), (0.472, 0.479, (1, None), EIRP, ""), (5.3515, 5.3665, (15, None), EIRP, ""),
    (1.81, 24.99, (500, None), PEP, ""), (28.0, 29.7, (250, None), PEP, ""), (50, 250_000, (120, None), PEP, ""),
)
_PA = (
    (0.1357, 0.1378, (400, None), PEP, ""), (0.472, 0.479, (100, None), PEP, ""), (5.3515, 5.3665, (15, None), EIRP, ""),
    (1.81, 29.7, (400, 100), PEP, ""), (50, 50.45, (120, None), PEP, ""), (50.45, 52, (30, None), PEP, ""),
    (70.0, 70.5, (50, None), PEP, ""), (144, 440, (400, 25), PEP, ""), (1240, 250_000, (120, None), PEP, ""),
)
#: Land → (Tabelle, Quelle)
_CEPT = {"OE": (_OE, "Frequenznutzungsverordnung, Annex 4"), "HB": (_HB, "VVNF, Art. 6 (OFCOM, October 2025)"),
         "F": (_F, "ARCEP decision 19-1412"), "PA": (_PA, "Regeling gebruik van frequentieruimte 2015, Annex 1")}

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

# Klassen: Advanced, Standard, Foundation. Sprache in SSB darf mehr, die App sendet keine; AM-Fernsehen (C3F) siehe `grenze`.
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
           wochenende: bool = False, am_tv: bool = False) -> Grenze | None:
    """Grenze bei `hz` für `klasse` (A/E/N oder „K:General“); None: nicht hinterlegt oder dort nicht erlaubt.
    `traeger`: Telegrafie, FM und andere Aussendungen, die nicht in SSB laufen (Kanada). `wochenende`: 160 m in Deutschland.
    `am_tv`: Fernsehen in AM (C3F), in Australien mit mehr Leistung."""
    mhz = hz / 1e6
    if (land or "DL") == "DL":
        k = landesklassen.im_ausland(klasse)
        if k not in ("A", "E", "N") or (k == "N" and ":" in klasse):
            return None
        if wochenende and 1.85 < mhz <= 2.0 and k in ("A", "E"):
            return Grenze(750 if k == "A" else 100, PEP, "AFuV, Annex 1, No. 15",
                          "Weekend rule; on weekdays 75 W PEP (1850–1890 kHz) or 10 W PEP (above)")
        return _tabelle(_DL, mhz, "AEN".index(k), "AFuV, Annex 1")
    if land.upper().lstrip("*") in _CEPT:
        from hamtoolbox.geraete import gastland
        tabelle, quelle = _CEPT[land.upper().lstrip("*")]
        k = landesklassen.im_ausland(klasse)
        erlaubt = gastland.baender(land, k) if k in ("A", "E") else None
        if not erlaubt or not any(a <= hz <= b for a, b in erlaubt):
            return None
        g = _tabelle(tabelle, mhz, "AE".index(k), quelle)
        if g and g.hinweis in (_OE_X, _OE_EME):         # Österreich: nur Bewilligungsklasse 1 kann mehr beantragen
            return replace(g, mit_bewilligung=1000.0) if k == "A" else replace(g, hinweis="")
        return g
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
        if am_tv and k.name == "Advanced" and 1.8 <= mhz <= 10500:
            return Grenze(400, PEP, "Amateur Stations Class Licence 2023, Schedule 2", "For AM television (C3F)")
        return _tabelle(_VK, mhz, spalte, "Amateur Stations Class Licence 2023, Schedule 2")
    if f == "G":
        return _tabelle(_UK, mhz, spalte, "Ofcom OFW611, 2024")
    return _japan(mhz, k.name) if f == "JA" else None


def bewerten(g: Grenze, watt: float) -> str:
    """„ok“, „hoch“ (über der Grenze), „pruefen“ (über dem Zahlenwert einer Strahlungsleistung oder nur mit besonderer
    Bewilligung erlaubt) oder „“ (Leistung unbekannt). 1 % Spielraum für gerundete Angaben."""
    if watt <= 0:
        return ""
    if watt <= g.watt * 1.01:
        return "ok"
    return "pruefen" if g.abgestrahlt or watt <= g.mit_bewilligung * 1.01 else "hoch"


#: Farben der Anzeige: rot über der Grenze, orange zu prüfen
FARBE = {"hoch": "#b00020", "pruefen": "#a05a00"}


def stil(stand: str) -> str:
    """Stylesheet für das Anzeigefeld."""
    f = FARBE.get(stand)
    return f"background:{f}; color:white; padding:2px 6px; border-radius:3px" if f else "color: gray"


def anzeige(g: Grenze, watt: float, herkunft: str = "", unbekannt: str = "") -> tuple[str, str, str]:
    """(Text, Tooltip, Stand) für die Oberfläche. `herkunft`: woher die Leistung bekannt ist; `unbekannt`: wo man sie
    einträgt."""
    stand = bewerten(g, watt)
    eigene = f"{watt_text(watt)}" + (f" ({herkunft})" if herkunft else "")
    zeilen = [f"Highest power allowed for your licence class here: {g.text} ({g.quelle})."]
    if g.hinweis:
        zeilen.append(g.hinweis + ".")
    if stand == "hoch":
        zeilen.append(f"Your power is {eigene}. Reduce it at the transmitter.")
    elif stand == "pruefen" and g.abgestrahlt:
        zeilen.append(f"Your transmitter power is {eigene}. The limit applies to the radiated power: check antenna gain and "
                      "cable loss.")
    elif stand == "pruefen":
        zeilen.append(f"Your power is {eigene}. Check that your licence allows it.")
    elif stand == "ok":
        zeilen.append(f"Your transmitter power: {eigene}.")
        if g.abgestrahlt:
            zeilen.append("The limit applies to the radiated power, including antenna gain and cable loss.")
    elif unbekannt:
        zeilen.append(f"Your power is not known to the program. {unbekannt}")
    zeilen.append("This is a reminder only, it does not block transmitting.")
    text = f"max {g.text}" if stand in ("", "ok") else f"{watt_text(watt)} > max {g.text}"
    return text, "\n".join(zeilen), stand
