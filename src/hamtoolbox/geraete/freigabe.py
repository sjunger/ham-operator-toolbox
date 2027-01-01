"""Freigabe sendefähiger Geräte je Band für den normalen Funkbetrieb (Nutzer 05.12.2026).

Funkgeräte mit CAT gelten als freigegeben (der Hersteller verantwortet die Konformität). Alle anderen sendefähigen
Geräte (HackRF, ESP32-C5, Selbstbau) senden ohne Freigabe nur im Labormodus über Kabel. Die Freigabe erteilt der
Funkamateur selbst je Band, gestützt auf ein Messprotokoll (Prüfplatz im Labormodus oder eigene Messung von Hand).
Die App bewertet das Protokoll gegen die Grenzwerte für unerwünschte Aussendungen (docs/grenzwerte-nebenaussendungen.md),
entscheidet aber nicht: die Verantwortung bleibt beim Inhaber der Genehmigung.

Protokoll je Band (in `Geraet.freigabe[band]`, JSON):
    {"datum": "2026-12-05", "pep_dbm": 5.0, "einstellung": {"txvga": 20}, "filter": "…", "messempfaenger": "…",
     "quelle": "test bench" | "manual", "bemerkung": "…", "freigegeben": true,
     "anteile": [{"name": "LO leakage", "f_hz": 144275500.0, "dbc": -43.0, "messgrenze": false}, …]}
    Dazu, wenn gemessen: "ruhe": [{"zustand": "receive" | "standby", "name": "LO frequency", "f_hz": …, "dbm": −80.0,
     "messgrenze": false}, …] – Aussendungen am Antennenanschluss im Empfang und in Bereitschaft, absolut in dBm.
`messgrenze`: der Wert ist nur eine obere Schranke (Anteil unter der Messgrenze des Messempfängers).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from hamtoolbox.geraete import sicherheit
from hamtoolbox.geraete.sicherheit import SendeSperre

#: Gerätearten, die ohne eigene Freigabe senden dürfen (Funkgeräte mit Herstellerkonformität)
OHNE_FREIGABE = ("cat", "ht")

#: Einstellungen, die die Sendeleistung erhöhen; im Betrieb höchstens so hoch wie bei der Freigabemessung
SENDEPEGEL = ("txvga", "txgain", "txpower_db")


def regelwerk(land: str | None = None) -> str:
    """Welche Grenzwerte gelten, nach dem Land der Aussendung (auch für Gäste); ohne eigene Regel "ITU" (RR Anhang 3)."""
    from hamtoolbox.geraete.landesklassen import familie
    land = sicherheit.bandplan.ORT.land if land is None else land
    if not land or land == "DL":
        return "DL"
    return {"K": "US", "G": "UK", "VE": "CA", "VK": "AU", "JA": "JA"}.get(familie(land), "ITU")


#: UK, AU und CA rechnen wie ITU: die CEPT-Empfehlung und die australische Lizenz nennen dieselben Zahlen, RBR-4 keine
REGELWERK_NAME = {"DL": "BNetzA Vfg. 33/2007", "US": "47 CFR § 97.307", "ITU": "ITU-R SM.329 / RR Appendix 3",
                  "UK": "CEPT ERC/REC 74-01, Annex 6", "AU": "Amateur Stations Class Licence 2023, s. 15",
                  "CA": "ITU-R SM.329 (RBR-4 has no figures)", "JA": "Radio Equipment Ordinance, Table 3"}


def _dbm(mikrowatt: float) -> float:
    return 10 * math.log10(mikrowatt * 1e-3)


def grenze_dbm(f_anteil_hz: float, f_sende_hz: float, pep_dbm: float, werk: str = "DL") -> float | None:
    """Höchstzulässige Leistung einer unerwünschten Aussendung bei `f_anteil_hz` in dBm (None: keine Zahl festgelegt).
    DL: Tabelle nach der Frequenz des Anteils, das höhere von dBc- und Absolutwert gilt. Sonst: nach Sendefrequenz."""
    f = f_anteil_hz / 1e6
    if werk == "DL":
        if f < 1.7:
            daempfung, absolut = 60.0, _dbm(0.25)
        elif f < 35:
            daempfung, absolut = 40.0, _dbm(0.25)
        elif f < 50:
            daempfung, absolut = 40.0 + 129.1 * math.log10(f / 35), _dbm(0.25)
        elif f <= 1000:
            daempfung, absolut = 60.0, _dbm(0.25)
        else:
            daempfung, absolut = 50.0, _dbm(1.0)
        return max(pep_dbm - daempfung, absolut)
    fs = f_sende_hz / 1e6
    if werk == "US":
        if fs < 30:
            return pep_dbm - 43.0
        if fs <= 225:
            if pep_dbm <= 10 * math.log10(25e3):              # 25 W
                return max(min(_dbm(25.0), pep_dbm - 40.0), _dbm(10.0))
            return pep_dbm - 60.0
        return None
    if werk == "JA":                                           # Nebenaussendungsbereich; Leistung = PEP angenommen
        watt = 10 ** (pep_dbm / 10) * 1e-3
        fest = _dbm(50.0)                                      # 50 µW
        if fs <= 30:
            return fest if watt <= 5 else min(_dbm(50e3), pep_dbm - 50.0)          # beides: ≤ 50 mW und 50 dB
        if fs <= 960 and 1 < watt <= 50:
            return pep_dbm - 60.0
        return fest if watt <= (1 if fs <= 960 else 10) else max(fest, pep_dbm - 70.0)
    return max(-13.0, pep_dbm - (50.0 if fs < 30 else 70.0))


def ruhegrenze_dbm(f_hz: float, werk: str = "DL") -> float | None:
    """Höchste Leistung am Antennenanschluss im Empfang und in Bereitschaft. DL (Vfg. 33/2007) und UK (CEPT ERC/REC
    74-01, Tabelle 16, 6.1.7): 2 nW bis 1 GHz, 20 nW darüber. Japan (Funkanlagenverordnung, Artikel 24): 4 nW, nur für
    Empfänger formuliert. Übrige Regelwerke: in den gelesenen Texten keine Zahl (None)."""
    if werk in ("DL", "UK"):
        return -57.0 if f_hz <= 1e9 else -47.0
    return _dbm(0.004) if werk == "JA" else None


@dataclass
class Bewertung:
    name: str
    f_hz: float
    dbc: float
    pegel_dbm: float
    grenze_dbm: float | None
    messgrenze: bool

    @property
    def reserve_db(self) -> float | None:
        return None if self.grenze_dbm is None else self.grenze_dbm - self.pegel_dbm

    @property
    def eingehalten(self) -> bool:
        return self.grenze_dbm is None or self.pegel_dbm <= self.grenze_dbm


def sendefrequenz(band: str) -> float:
    """Mitte des Bands (für Regeln nach Sendefrequenz, wenn das Protokoll keine Sendefrequenz nennt)."""
    for a, b, n in sicherheit.baender_der_region():
        if n == band:
            return (a + b) / 2
    return 0.0


def bewerte(protokoll: dict, band: str, werk: str | None = None) -> list[Bewertung]:
    werk = werk or regelwerk()
    pep = float(protokoll.get("pep_dbm", 0.0))
    f_sende = float(protokoll.get("f_hz") or sendefrequenz(band))
    aus = []
    for a in protokoll.get("anteile", []):
        f, dbc = float(a.get("f_hz", 0.0)), float(a.get("dbc", 0.0))
        aus.append(Bewertung(str(a.get("name", "")), f, dbc, pep + dbc, grenze_dbm(f, f_sende, pep, werk),
                             bool(a.get("messgrenze"))))
    return aus


def bewerte_ruhe(protokoll: dict, werk: str | None = None) -> list[Bewertung]:
    """Empfang und Bereitschaft; `dbc` ist hier der Abstand zur Sendeleistung (nur zur Anzeige)."""
    werk = werk or regelwerk()
    pep = float(protokoll.get("pep_dbm", 0.0))
    aus = []
    for a in protokoll.get("ruhe", []):
        f, dbm = float(a.get("f_hz", 0.0)), float(a.get("dbm", 0.0))
        zustand = str(a.get("zustand", ""))
        # Artikel 24 gilt für Empfangseinrichtungen, nicht für den Sender in Bereitschaft
        grenze = None if werk == "JA" and zustand != "receive" else ruhegrenze_dbm(f, werk)
        aus.append(Bewertung(f"{zustand.capitalize()}: {a.get('name', '')}", f, dbm - pep, dbm, grenze,
                             bool(a.get("messgrenze"))))
    return aus


def eingehalten(protokoll: dict, band: str, werk: str | None = None) -> bool:
    return bool(protokoll.get("anteile")) and all(
        b.eingehalten for b in bewerte(protokoll, band, werk) + bewerte_ruhe(protokoll, werk))


def braucht_freigabe(kennung: str) -> bool:
    return kennung.split(":", 1)[0] not in OHNE_FREIGABE


#: Freigaben der eingerichteten Geräte {kennung: {band: protokoll}}; None = keine Freigabeverwaltung (Messskripte,
#: Tests). Die App setzt sie beim Start und nach den Einstellungen, damit gilt die Sperre dort immer.
FREIGABEN: dict[str, dict] | None = None


def setze(geraete) -> None:
    global FREIGABEN
    FREIGABEN = {g.kennung: dict(getattr(g, "freigabe", {}) or {}) for g in geraete}


def pruefe(kennung: str, name: str, mitte_hz: float, einstellung: dict, kabeltest: bool = False) -> None:
    """Wirft SendeSperre, wenn das Gerät auf dem Band der Sendemitte nicht freigegeben ist (außer im Labormodus bzw.
    beim Kabeltest) oder mit höherem Sendepegel senden soll als bei der Freigabemessung."""
    if FREIGABEN is None or kabeltest or sicherheit.FREIGABE.labor or not braucht_freigabe(kennung):
        return
    band = sicherheit.amateurband(mitte_hz)
    band_name = band[2] if band else f"{mitte_hz / 1e6:.3f} MHz"
    p = (FREIGABEN.get(kennung) or {}).get(band_name)
    if not p or not p.get("freigegeben"):
        raise SendeSperre(f"{name} is not released for transmitting on {band_name}. Measure it in lab mode "
                          "(Lab → Test bench) and release the band under Settings → Devices → Release – "
                          "until then it transmits in lab mode via cable only")
    for k, gemessen in (p.get("einstellung") or {}).items():
        if k in SENDEPEGEL and k in einstellung and float(einstellung[k]) > float(gemessen):
            raise SendeSperre(f"{name}: {k} {einstellung[k]} is higher than at the release measurement on "
                              f"{band_name} ({gemessen}) – lower it or measure again")
