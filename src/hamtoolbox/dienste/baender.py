"""Bandtabelle: Vorlage im Paket, bearbeitbare Kopie im Konfigurationsordner."""

from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from hamtoolbox.dienste import pfade

DATEINAME = "baender.toml"


@dataclass(frozen=True)
class Band:
    name: str
    modus: str
    dial_hz: int
    experimentell: bool = False
    lo_hz: int = 0
    hinweis: str = ""
    sende_versatz_hz: int = 0     # Senden auf dial − Versatz (QO-100: Uplink = Downlink − 8089,5 MHz)
    bake_hz: int = 0              # Bake zur Nachführung der Konverterablage (QO-100: 10489,750 MHz)
    #: etablierte Nutzung, die der Bandplan nicht ganz abdeckt (APRS 432,500 an der Segmentgrenze):
    #: trotzdem anbieten („nur Empfang“; Senden, soweit der Contest-Modus es zulässt)
    bandplan_ausnahme: str = ""
    #: nur in diesen Ländern anbieten (DXCC-Hauptpräfix laut Rufzeichen, z. B. „DL“, „JA“, „K“, oder Kontinent
    #: „EU“, „NA“ …); leer = international
    laender: tuple[str, ...] = ()

    @property
    def schluessel(self) -> str:
        """Eindeutiger Schlüssel für gespeicherte Einstellungen."""
        return f"{self.name}|{self.modus}"

    @property
    def basis(self) -> str:
        """Band ohne Landeskürzel: „70 cm JA“ (nur in Japan angeboten) → „70 cm“."""
        kopf, _, ende = self.name.rpartition(" ")
        return kopf if kopf and ende.upper() in self.laender else self.name

    @property
    def abstimm_hz(self) -> int:
        """Frequenz am Gerät (bei Konvertern dial − lo)."""
        return self.dial_hz - self.lo_hz

    def sende_dial_hz(self, dial_hz: float) -> float:
        """Dial-Frequenz am Sendegerät zur angezeigten Dial-Frequenz (Duplex über Versatz, sonst wie Empfang)."""
        return dial_hz - self.sende_versatz_hz if self.sende_versatz_hz else dial_hz - self.lo_hz

    @property
    def anzeige(self) -> str:
        return f"{self.name} {self.modus}" + (" (experimental)" if self.experimentell else "")


class BandFehler(ValueError):
    pass


def _band_aus(eintrag: dict, nr: int) -> Band:
    try:
        name = str(eintrag["name"]).strip()
        modus = str(eintrag["modus"]).strip().upper()
        if modus.startswith("Q65") and not modus.startswith("Q65-"):
            modus = "Q65-" + modus[3:]
        dial = float(eintrag["dial_mhz"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BandFehler(f"Entry {nr}: name, modus and dial_mhz are required ({exc})") from exc
    if not name or not modus or dial <= 0:
        raise BandFehler(f"Entry {nr}: invalid values")
    lo = float(eintrag.get("lo_mhz", 0.0))
    if lo < 0 or lo >= dial:
        raise BandFehler(f"Entry {nr}: lo_mhz must be lower than dial_mhz")
    versatz = float(eintrag.get("sende_versatz_mhz", 0.0))
    bake = float(eintrag.get("bake_mhz", 0.0))
    laender = eintrag.get("laender", [])
    if isinstance(laender, str):
        laender = laender.replace(",", " ").split()
    return Band(name, modus, int(round(dial * 1e6)), bool(eintrag.get("experimentell", False)),
                int(round(lo * 1e6)), str(eintrag.get("hinweis", "")), int(round(versatz * 1e6)),
                int(round(bake * 1e6)), str(eintrag.get("bandplan_ausnahme", "")),
                tuple(str(x).strip().upper() for x in laender if str(x).strip()))


def lade_text(text: str) -> list[Band]:
    daten = tomllib.loads(text)
    baender = [_band_aus(e, i + 1) for i, e in enumerate(daten.get("band", []))]
    if not baender:
        raise BandFehler("The band table contains no [[band]] entry")
    schluessel = [b.schluessel for b in baender]
    doppelt = {s for s in schluessel if schluessel.count(s) > 1}
    if doppelt:
        raise BandFehler(f"Duplicate entries: {', '.join(sorted(doppelt))}")
    return baender


def vorlage_text() -> str:
    return resources.files("hamtoolbox.data").joinpath(DATEINAME).read_text(encoding="utf-8")


def benutzer_datei() -> Path:
    return pfade.config_dir() / DATEINAME


def _version(text: str) -> int:
    try:
        return int(tomllib.loads(text).get("version", 1))
    except (tomllib.TOMLDecodeError, TypeError, ValueError):
        return 1


def _bloecke(text: str) -> list[str]:
    """Die [[band]]-Abschnitte einer Vorlage als Text (für das Ergänzen)."""
    teile = text.split("[[band]]")[1:]
    return ["[[band]]" + "\n".join(z for z in b.rstrip().splitlines() if not z.startswith("# ---")) + "\n"
            for b in teile]


def entfernte(text: str) -> list[str]:
    """Schlüssel („Band|MODUS“) von Vorlage-Einträgen, die der Nutzer gelöscht hat (`entfernt = [...]`)."""
    try:
        return [str(x) for x in tomllib.loads(text).get("entfernt", [])]
    except tomllib.TOMLDecodeError:
        return []


#: Falsche Frequenzen früherer Vorlagen: Schlüssel → (behoben in Version, alt, neu)
_BERICHTIGT = {"2 m JA|PACKET": (27, 144_640_000, 144_660_000)}         # 144,64 ist in Japan der 9600-Bd-Kanal


def _berichtigen(text: str, v_alt: int) -> str:
    """Nur unveränderte Vorlagewerte berichtigen; vom Nutzer geänderte Frequenzen bleiben."""
    import re
    teile = text.split("[[band]]")
    for i, teil in enumerate(teile[1:], 1):
        try:
            b = lade_text("[[band]]" + teil)[0]
        except (BandFehler, tomllib.TOMLDecodeError):
            continue
        seit, alt, neu = _BERICHTIGT.get(b.schluessel, (0, 0, 0))
        if v_alt < seit and b.dial_hz == alt:
            teile[i] = re.sub(r"(?m)^(\s*dial_mhz\s*=\s*)[\d._]+", lambda m: m[1] + _mhz(neu), teil, count=1)
    return "[[band]]".join(teile)


def ergaenzen(benutzer: str, vorlage: str) -> str:
    """Neue Einträge einer neueren Vorlage an die Benutzertabelle anhängen; vorhandene (auch geänderte)
    Einträge bleiben, die Version wird angehoben. In der Liste `entfernt` gemerkte Einträge kommen nicht zurück."""
    v_alt, v_neu = _version(benutzer), _version(vorlage)
    if v_alt >= v_neu:
        return benutzer
    benutzer = _berichtigen(benutzer, v_alt)
    vorhanden = {b.schluessel for b in lade_text(benutzer)} | set(entfernte(benutzer))
    neu = []
    for block in _bloecke(vorlage):
        b = lade_text(block)[0]
        if b.schluessel not in vorhanden:
            neu.append(block)
    zeilen = benutzer.splitlines()
    if any(z.startswith("version") for z in zeilen):
        zeilen = [f"version = {v_neu}" if z.startswith("version") else z for z in zeilen]
        text = "\n".join(zeilen) + "\n"
    else:
        # Version vor dem ersten Abschnitt einfügen (TOML: Schlüssel der obersten Ebene zuerst)
        i = benutzer.find("[[band]]")
        text = benutzer[:i] + f"version = {v_neu}\n\n" + benutzer[i:]
    if neu:
        text += f"\n# --- added from default version {v_neu} " + "-" * 50 + "\n" + "\n".join(neu)
    return text


def lade() -> list[Band]:
    """Bandtabelle aus dem Konfigurationsordner; beim ersten Mal wird die Vorlage dorthin kopiert,
    bei einer neueren Vorlage werden neue Einträge ergänzt."""
    ziel = benutzer_datei()
    if not ziel.exists():
        with resources.as_file(resources.files("hamtoolbox.data").joinpath(DATEINAME)) as quelle:
            shutil.copyfile(quelle, ziel)
    text = ziel.read_text(encoding="utf-8")
    neu = ergaenzen(text, vorlage_text())
    if neu != text:
        ziel.write_text(neu, encoding="utf-8")
    return lade_text(neu)


#: Ersatz ohne cty.dat (nur die Länder der Vorlage): Rufzeichenanfang → (DXCC-Präfix, Kontinent)
_LAND_ERSATZ = [(r"^D[A-R]", "DL", "EU"), (r"^LX", "LX", "EU"), (r"^OE", "OE", "EU"), (r"^P[A-I]", "PA", "EU"),
                (r"^(J[A-S]|7[J-N]|8[J-N])", "JA", "AS"), (r"^(A[A-L]|[KNW])", "K", "NA"), (r"^VK", "VK", "OC"),
                (r"^([GM]|2[A-Z])", "G", "EU"), (r"^(V[AEOY]|C[F-K]|CY)", "VE", "NA"),
                (r"^(HS|E2)", "HS", "AS")]


def land_ersatz(ruf: str) -> tuple[str | None, str | None]:
    import re
    teile = [t for t in (ruf or "").upper().split("/") if t and t not in ("P", "M", "MM", "AM", "QRP", "A")
             and not t.isdigit()]
    if not teile:
        return None, None
    # Präfix des Gastlands (ON/DO6SJR, DO6SJR/ON): kürzerer Teil, sonst das Rufzeichen selbst
    r = min(teile, key=len) if len(teile) > 1 and len(min(teile, key=len)) <= 4 else teile[0]
    for muster, praefix, kontinent in _LAND_ERSATZ:
        if re.match(muster, r):
            return praefix, kontinent
    if len(teile) > 1 and r != teile[0] or len(teile) > 1 and len(r) <= 4:
        return r, None                          # Präfix eines Gastlands, das die Ersatztabelle nicht kennt
    return None, None


def orte(ruf: str, laender=None) -> tuple[str | None, str | None, bool]:
    """(Land der Aussendung, Kontinent, eigenes Land?) zum Rufzeichen; `laender`: cty.dat (dienste.laender) oder None.
    „ON/DO6SJR“ → Belgien als Gast, „G0ABC“ → England im eigenen Land."""
    from hamtoolbox.dienste.profile import grundrufzeichen
    from hamtoolbox.geraete.landesklassen import familie

    def land(r: str) -> tuple[str | None, str | None]:
        g = laender.gebiet(r) if laender is not None else None
        return (g.praefix.lstrip("*"), g.kontinent) if g else land_ersatz(r)
    if not ruf:
        return None, None, False
    praefix, kontinent = land(ruf)
    heimat = land(grundrufzeichen(ruf))[0]
    return praefix, kontinent, bool(praefix) and familie(heimat) == familie(praefix)


def im_land(b: Band, praefix: str | None, kontinent: str | None) -> bool:
    """Eintrag für das eigene Land anbieten? Internationale Einträge immer, länderspezifische nur im Land
    (Land unbekannt: nur internationale)."""
    if not b.laender:
        return True
    if not praefix:
        return False
    return praefix.upper().lstrip("*") in b.laender or (kontinent or "").upper() in b.laender


def fuer_land(baender: list[Band], praefix: str | None, kontinent: str | None) -> list[Band]:
    return [b for b in baender if im_land(b, praefix, kontinent)]


# --- Bearbeiten (Einstellungen → Bänder und Betriebsarten) --------------------------------------------------
def _toml_text(t: str) -> str:
    return '"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _mhz(hz: int) -> str:
    return f"{hz / 1e6:.6f}".rstrip("0").rstrip(".")


def als_text(baender: list[Band], version: int, entfernt: list[str] | None = None) -> str:
    """Bandtabelle als TOML (Reihenfolge wie übergeben)."""
    z = ["# Band table of HAM Operator Toolbox – edited in Settings → Bands and modes.",
         "# Fields see default (hamtoolbox/data/baender.toml). Frequencies in MHz (dial, USB).", "",
         f"version = {version}"]
    if entfernt:
        z.append("entfernt = [" + ", ".join(_toml_text(x) for x in sorted(set(entfernt))) + "]")
    for b in baender:
        z += ["", "[[band]]", f"name = {_toml_text(b.name)}", f"modus = {_toml_text(b.modus)}",
              f"dial_mhz = {_mhz(b.dial_hz)}"]
        if b.experimentell:
            z.append("experimentell = true")
        if b.lo_hz:
            z.append(f"lo_mhz = {_mhz(b.lo_hz)}")
        if b.sende_versatz_hz:
            z.append(f"sende_versatz_mhz = {_mhz(b.sende_versatz_hz)}")
        if b.bake_hz:
            z.append(f"bake_mhz = {_mhz(b.bake_hz)}")
        if b.hinweis:
            z.append(f"hinweis = {_toml_text(b.hinweis)}")
        if b.bandplan_ausnahme:
            z.append(f"bandplan_ausnahme = {_toml_text(b.bandplan_ausnahme)}")
        if b.laender:
            z.append("laender = [" + ", ".join(_toml_text(x) for x in b.laender) + "]")
    return "\n".join(z) + "\n"


def speichern(baender: list[Band], entfernt: list[str] | None = None, ziel: Path | None = None) -> Path:
    """Benutzertabelle schreiben (vorher Sicherung `baender.toml.bak`). Gelöschte Vorlage-Einträge werden in
    `entfernt` gemerkt, damit eine neuere Vorlage sie nicht wieder ergänzt."""
    ziel = ziel or benutzer_datei()
    vorlage = lade_text(vorlage_text())
    schluessel = {b.schluessel for b in baender}
    weg = sorted({k for k in (entfernt or []) if k not in schluessel} |
                 {b.schluessel for b in vorlage if b.schluessel not in schluessel})
    text = als_text(baender, _version(vorlage_text()), weg)
    lade_text(text)                                   # Prüfung: lesbar, keine Doppelten
    if ziel.exists():
        shutil.copyfile(ziel, ziel.with_name(ziel.name + ".bak"))
    ziel.write_text(text, encoding="utf-8")
    return ziel


def pruefen(b: Band, klasse: str = "A", contest: bool = False) -> tuple[str, str]:
    """Bewertung eines Eintrags: ("fehler", Grund) – nicht speicherbar; ("aus", Grund) – wird nicht angeboten
    (Bandplan); ("empfang", Grund) – nur Empfang; ("ok", "")."""
    from hamtoolbox.geraete import sicherheit
    from hamtoolbox.modi import betriebsarten as ba
    from hamtoolbox.modi import sender
    if not ba.gueltig(b.modus):
        return "fehler", f"Mode {b.modus} unknown"
    if b.lo_hz and b.lo_hz >= b.dial_hz:
        return "fehler", "Converter oscillator must be below the dial frequency"
    if not b.lo_hz:
        # keine Abstimmung außerhalb der Amateurbänder: Dial und belegter Audiobereich im selben Band
        try:
            unten, oben = ba.belegt(b.modus)
        except (KeyError, ValueError):
            unten, oben = 0.0, 3_000.0
        if ba.feste_audio(b.modus):
            von, bis = b.dial_hz + unten, b.dial_hz + oben
        else:
            von, bis = b.dial_hz + 200.0 + min(0.0, unten), b.dial_hz + 3_000.0 + max(0.0, oben)
        band = sicherheit.amateurband(b.dial_hz)
        if band is None or sicherheit.amateurband(von) != band or sicherheit.amateurband(bis) != band:
            return "fehler", "is not completely within an amateur radio band (dial to end of the audio range)"
    anbieten, grund = sender.sendebewertung(b, klasse, contest)
    if not anbieten:
        return "aus", "Band plan does not provide for the mode here – offered only in lab mode"
    if grund:
        return "empfang", grund
    return "ok", ""
