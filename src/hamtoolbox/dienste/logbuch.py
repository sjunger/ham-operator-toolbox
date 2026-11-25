"""Logbuch über der ADIF-Logdatei (`hamtoolbox_log.adi`): lesen, ändern, löschen, exportieren, importieren
(ohne Doppel), Upload-Status je QSO (Standardfelder ADIF 3.1.4), Abfragen für Filter (gearbeitet am Tag, auf
Band/Betriebsart).

Upload-Status je Dienst (ADIF-Standardfelder):
QRZ.com  QRZCOM_QSO_UPLOAD_STATUS / QRZCOM_QSO_UPLOAD_DATE
Club Log CLUBLOG_QSO_UPLOAD_STATUS / CLUBLOG_QSO_UPLOAD_DATE
eQSL     EQSL_QSL_SENT / EQSL_QSLSDATE
LoTW     LOTW_QSL_SENT / LOTW_QSLSDATE
DCL      DCL_QSL_SENT / DCL_QSLSDATE
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from hamtoolbox.dienste import adif

DIENSTE = {
    "qrz": ("QRZ.com", "QRZCOM_QSO_UPLOAD_STATUS", "QRZCOM_QSO_UPLOAD_DATE"),
    "clublog": ("Club Log", "CLUBLOG_QSO_UPLOAD_STATUS", "CLUBLOG_QSO_UPLOAD_DATE"),
    "eqsl": ("eQSL", "EQSL_QSL_SENT", "EQSL_QSLSDATE"),
    "lotw": ("LoTW", "LOTW_QSL_SENT", "LOTW_QSLSDATE"),
    "dcl": ("DCL", "DCL_QSL_SENT", "DCL_QSLSDATE"),
}

#: Reihenfolge beim Schreiben (übrige Felder alphabetisch dahinter)
REIHENFOLGE = ("CALL", "QSO_DATE", "TIME_ON", "QSO_DATE_OFF", "TIME_OFF", "BAND", "FREQ", "MODE", "SUBMODE",
               "RST_SENT", "RST_RCVD", "GRIDSQUARE", "NAME", "QTH", "STATION_CALLSIGN", "MY_GRIDSQUARE", "TX_PWR",
               "COMMENT")


def schluessel(r: dict) -> tuple:
    """Doppelerkennung: Rufzeichen, Datum, Uhrzeit auf die Minute, Band, Betriebsart."""
    return (r.get("CALL", "").upper(), r.get("QSO_DATE", ""), r.get("TIME_ON", "")[:4], r.get("BAND", "").lower(),
            r.get("MODE", "").upper(), r.get("SUBMODE", "").upper())


def datensatz(r: dict) -> str:
    felder = [k for k in REIHENFOLGE if r.get(k)] + sorted(k for k in r if k not in REIHENFOLGE and r[k])
    return "".join(adif._feld(k, str(r[k])) for k in felder) + "<EOR>\n"


def aus_qso(q: adif.Qso) -> dict:
    """adif.Qso → Datensatz (wie adif.datensatz)."""
    return adif.lesen_text(adif.kopf() + adif.datensatz(q))[0]


@dataclass
class Logbuch:
    pfad: Path

    @staticmethod
    def standard() -> "Logbuch":
        return Logbuch(adif.datei())

    def lesen(self) -> list[dict]:
        return adif.lesen(self.pfad) if self.pfad.exists() else []

    def schreiben(self, saetze: list[dict]) -> None:
        tmp = self.pfad.with_suffix(".tmp")
        tmp.write_text(adif.kopf() + "".join(datensatz(r) for r in saetze), encoding="utf-8")
        tmp.replace(self.pfad)

    def hinzufuegen(self, r: dict) -> None:
        neu = not self.pfad.exists()
        with open(self.pfad, "a", encoding="utf-8") as fh:
            if neu:
                fh.write(adif.kopf())
            fh.write(datensatz(r))

    def loeschen(self, indizes: list[int]) -> int:
        saetze = self.lesen()
        weg = set(indizes)
        self.schreiben([r for i, r in enumerate(saetze) if i not in weg])
        return len(weg & set(range(len(saetze))))

    def status_setzen(self, indizes: list[int], dienst: str, wert: str = "Y") -> None:
        _, feld, datum = DIENSTE[dienst]
        saetze = self.lesen()
        heute = time.strftime("%Y%m%d", time.gmtime())
        for i in indizes:
            if 0 <= i < len(saetze):
                saetze[i][feld] = wert
                saetze[i][datum] = heute
        self.schreiben(saetze)

    def offen(self, dienst: str) -> list[int]:
        """Indizes der QSOs, die für den Dienst noch nicht hochgeladen sind."""
        _, feld, _ = DIENSTE[dienst]
        return [i for i, r in enumerate(self.lesen()) if r.get(feld, "").upper() != "Y"]

    # --- Export / Import -----------------------------------------------------------------------
    def exportieren(self, ziel: Path, indizes: list[int] | None = None) -> int:
        saetze = self.lesen()
        auswahl = saetze if indizes is None else [saetze[i] for i in indizes if 0 <= i < len(saetze)]
        Path(ziel).write_text(adif.kopf() + "".join(datensatz(r) for r in auswahl), encoding="utf-8")
        return len(auswahl)

    def importieren(self, quelle: Path) -> tuple[int, int]:
        """ADIF-Datei übernehmen; Doppel (gleicher Schlüssel) werden übersprungen. → (neu, doppelt)."""
        vorhanden = {schluessel(r) for r in self.lesen()}
        neu, doppelt = [], 0
        for r in adif.lesen(Path(quelle)):
            if not r.get("CALL"):
                continue
            k = schluessel(r)
            if k in vorhanden:
                doppelt += 1
                continue
            vorhanden.add(k)
            neu.append(r)
        if neu:
            alle = self.lesen() + neu
            alle.sort(key=lambda r: (r.get("QSO_DATE", ""), r.get("TIME_ON", "")))
            self.schreiben(alle)
        return len(neu), doppelt

    # --- Abfragen für Filter -------------------------------------------------------------------
    def gearbeitet(self, tag: str | None = None, band: str | None = None, modus: str | None = None) -> set[str]:
        """Rufzeichen, gearbeitet am UTC-Tag (JJJJMMTT) und/oder auf Band/Betriebsart (ADIF-Schreibweise)."""
        aus = set()
        for r in self.lesen():
            if tag and r.get("QSO_DATE") != tag:
                continue
            if band and r.get("BAND", "").lower() != band.lower():
                continue
            if modus and modus.upper() not in (r.get("MODE", "").upper(), r.get("SUBMODE", "").upper()):
                continue
            aus.add(r.get("CALL", "").upper())
        return aus
