"""QSOs an Logserver und lokale Logprogramme übertragen.

Internet (je QSO):
- QRZ.com Logbook: POST https://logbook.qrz.com/api, KEY, ACTION=INSERT, ADIF; Erfolg „RESULT=OK“ (oder REPLACE).
  Braucht ein QRZ-Abonnement (XML oder höher).
- Club Log: POST https://clublog.org/realtime.php, email, password, callsign, adif, api (Anwendungsschlüssel von
  Club Log); Erfolg „OK“, „Dupe“ oder „Updated QSO“. Bei „Login rejected“ oder HTTP 403 nicht wiederholen (sonst
  sperrt Club Log die IP-Adresse) – der Upload wird dann abgeschaltet.
- eQSL: POST (multipart) https://www.eQSL.cc/qslcard/importADIF.cfm mit der ADIF-Datei im Feld Filename sowie
  EQSL_USER und EQSL_PSWD (nicht in der URL); Spitzname der QTH über APP_EQSL_QTH_NICKNAME; Erfolg
  „Result: n out of n records added“, Duplikat gilt als erledigt.
- LoTW: über das installierte TQSL (signiert mit dem Zertifikat): tqsl -d -u -a compliant -x -l <Standort> <Datei>;
  Rückgabe 0 = hochgeladen, 8/9 = (teils) Duplikate.
- DCL (DARC): keine öffentliche Upload-Schnittstelle – ADIF-Datei für den Upload auf dcl.darc.de.

Lokal (UDP, z. B. Log4OM, N1MM, GridTracker, JTAlert → Ham Radio Deluxe, DXKeeper):
- WSJT-X-Protokoll (QDataStream, Schema 2): Heartbeat (0), „QSO Logged“ (5) und „Logged ADIF“ (12), Standardport
  2237.
- ADIF über UDP (z. B. QSO-Weiterleitung des HRD Logbook), Port frei wählbar (Vorgabe 2333).
"""

from __future__ import annotations

import logging
import socket
import struct
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from hamtoolbox import __version__
from hamtoolbox.dienste import adif, logbuch

log = logging.getLogger(__name__)

QRZ_URL = "https://logbook.qrz.com/api"
CLUBLOG_URL = "https://clublog.org/realtime.php"
EQSL_URL = "https://www.eQSL.cc/qslcard/importADIF.cfm"
TQSL_MAC = "/Applications/TQSL.app/Contents/MacOS/tqsl"
DCL_URL = "https://dcl.darc.de"


@dataclass
class Zugaenge:
    """Zugangsdaten und Schalter (Teil der Einstellungen)."""
    qrz_schluessel: str = ""
    qrz_auto: bool = False
    clublog_email: str = ""
    clublog_passwort: str = ""          # am besten ein Anwendungspasswort von Club Log
    clublog_api: str = ""               # Anwendungsschlüssel (bei Club Log zu beantragen)
    clublog_auto: bool = False
    eqsl_benutzer: str = ""
    eqsl_passwort: str = ""
    eqsl_qth: str = ""                  # Spitzname der QTH bei mehreren Konten
    eqsl_auto: bool = False
    tqsl_pfad: str = TQSL_MAC
    lotw_standort: str = ""             # Station Location in TQSL
    lotw_auto: bool = False
    udp_wsjtx: bool = False             # WSJT-X-Protokoll an lokale Programme
    udp_wsjtx_ziel: str = "127.0.0.1:2237"
    udp_adif: bool = False              # ADIF-Text an z. B. HRD Logbook
    udp_adif_ziel: str = "127.0.0.1:2333"
    gesperrt: list = field(default_factory=list)   # Dienste nach Anmeldefehler abgeschaltet


@dataclass
class Ergebnis:
    ok: bool
    meldung: str
    abschalten: bool = False             # Zugang falsch: automatischen Upload abschalten


def _post(url: str, daten: dict, zeitlimit: float = 15.0) -> tuple[int, str]:
    anfrage = urllib.request.Request(url, data=urllib.parse.urlencode(daten).encode(),
                                     headers={"User-Agent": f"HAM-Operator-Toolbox/{__version__}"})
    try:
        with urllib.request.urlopen(anfrage, timeout=zeitlimit) as a:
            return a.status, a.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace") if exc.fp else str(exc)


def _post_datei(url: str, felder: dict, dateifeld: str, dateiname: str, inhalt: bytes,
                zeitlimit: float = 15.0) -> tuple[int, str]:
    """multipart/form-data: Textfelder und eine Datei."""
    import uuid
    grenze = uuid.uuid4().hex
    teile = []
    for k, v in felder.items():
        teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="{dateifeld}"; filename="{dateiname}"\r\n'
                 f'Content-Type: text/plain\r\n\r\n'.encode() + inhalt + b"\r\n")
    teile.append(f"--{grenze}--\r\n".encode())
    anfrage = urllib.request.Request(url, data=b"".join(teile), headers={
        "User-Agent": f"HAM-Operator-Toolbox/{__version__}", "Content-Type": f"multipart/form-data; boundary={grenze}"})
    try:
        with urllib.request.urlopen(anfrage, timeout=zeitlimit) as a:
            return a.status, a.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace") if exc.fp else str(exc)


def _modus_fuer(dienst: str, satz: dict) -> dict:
    """LQ8 steht noch nicht in der ADIF-Liste. Nach lq8.org nehmen LoTW und QRZ.com es als DATA/LQ8 an, eQSL nur als
    MFSK ohne Untermodus (Stand 01.01.2027). Im eigenen Log bleibt MFSK/LQ8."""
    if satz.get("SUBMODE", "").upper() != "LQ8":
        return satz
    if dienst in ("lotw", "qrz"):
        return {**satz, "MODE": "DATA"}
    if dienst == "eqsl":
        return {k: v for k, v in satz.items() if k != "SUBMODE"}
    return satz


def qrz(schluessel: str, satz: dict, url: str = QRZ_URL) -> Ergebnis:
    try:
        code, text = _post(url, {"KEY": schluessel, "ACTION": "INSERT", "ADIF": logbuch.datensatz(satz)})
    except OSError as exc:
        return Ergebnis(False, f"QRZ.com not reachable: {exc}")
    werte = dict(t.split("=", 1) for t in text.strip().split("&") if "=" in t)
    erg = werte.get("RESULT", "").upper()
    if erg in ("OK", "REPLACE"):
        return Ergebnis(True, f"QRZ.com: logged (LOGID {werte.get('LOGID', '?')})")
    if erg == "AUTH" or "invalid api key" in text.lower():
        return Ergebnis(False, f"QRZ.com: key without permission ({werte.get('REASON', text.strip())})", True)
    if "duplicate" in werte.get("REASON", "").lower():
        return Ergebnis(True, "QRZ.com: already in the log")
    return Ergebnis(False, f"QRZ.com: {werte.get('REASON', text.strip()) or code}")


def clublog(email: str, passwort: str, rufzeichen: str, api: str, satz: dict, url: str = CLUBLOG_URL) -> Ergebnis:
    try:
        code, text = _post(url, {"email": email, "password": passwort, "callsign": rufzeichen,
                                 "adif": logbuch.datensatz(satz), "api": api})
    except OSError as exc:
        return Ergebnis(False, f"Club Log not reachable: {exc}")
    import re
    if re.search(r"\bOK\b", text) or re.search(r"\bDupe\b", text) or "Updated QSO" in text:
        return Ergebnis(True, f"Club Log: {text.strip()[:80]}")
    if code == 403 or text.startswith("Login rejected"):
        return Ergebnis(False, f"Club Log: login rejected – upload disabled ({text.strip()[:80]})", True)
    return Ergebnis(False, f"Club Log: HTTP {code} {text.strip()[:120]}")


def eqsl(benutzer: str, passwort: str, satz: dict, qth: str = "", url: str = EQSL_URL) -> Ergebnis:
    s = dict(satz)
    if qth:
        s["APP_EQSL_QTH_NICKNAME"] = qth
    try:
        code, text = _post_datei(url, {"EQSL_USER": benutzer, "EQSL_PSWD": passwort}, "Filename", "hamtoolbox.adi",
                                 (adif.kopf() + logbuch.datensatz(s)).encode("utf-8"))
    except OSError as exc:
        return Ergebnis(False, f"eQSL not reachable: {exc}")
    import re
    m = re.search(r"Result:\s*(\d+)\s+out of\s+(\d+)\s+records added", text)
    if code == 200 and m and m.group(1) == m.group(2) and int(m.group(2)) > 0:
        return Ergebnis(True, "eQSL: logged")
    if "Duplicate" in text:
        return Ergebnis(True, "eQSL: already present")
    if "No match on eQSL_User/eQSL_Pswd" in text or "Missing eQSL" in text:
        return Ergebnis(False, "eQSL: user or password wrong", True)
    fehler = re.search(r"(Error:[^<\n]*|Warning:[^<\n]*)", text)
    return Ergebnis(False, f"eQSL: {fehler.group(1).strip() if fehler else f'HTTP {code}'}")


def lotw(tqsl: str, standort: str, saetze: list[dict], zeitlimit: float = 180.0) -> Ergebnis:
    """Mit TQSL signieren und hochladen (Datei, Batch-Betrieb)."""
    if not Path(tqsl).exists():
        return Ergebnis(False, f"TQSL not found ({tqsl}) – https://lotw.arrl.org (install TQSL)")
    if not standort:
        return Ergebnis(False, "LoTW: Station Location (TQSL) missing in the settings")
    with tempfile.TemporaryDirectory() as tmp:
        datei = Path(tmp) / "hamtoolbox_lotw.adi"
        datei.write_text(adif.kopf() + "".join(logbuch.datensatz(r) for r in saetze), encoding="utf-8")
        try:
            p = subprocess.run([tqsl, "-d", "-u", "-a", "compliant", "-x", "-l", standort, str(datei)],
                               capture_output=True, text=True, timeout=zeitlimit)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return Ergebnis(False, f"TQSL: {exc}")
    texte = {0: "uploaded", 1: "aborted", 2: "rejected by LoTW", 3: "unexpected reply", 4: "TQSL error",
             5: "TQSLlib error", 6: "file not readable", 7: "output file not writable",
             8: "everything already uploaded (duplicates)", 9: "partly uploaded, partly duplicates",
             10: "command error", 11: "LoTW not reachable"}
    letzte = (p.stderr.strip().splitlines() or [""])[-1]
    return Ergebnis(p.returncode in (0, 8, 9), f"LoTW: {texte.get(p.returncode, f'Code {p.returncode}')} {letzte}"
                    .strip())


# --- lokal: UDP ---------------------------------------------------------------------------------
def _ziel(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host or "127.0.0.1", int(port)


def _q_text(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack(">I", len(b)) + b


def _q_zeit(t: datetime) -> bytes:
    """QDateTime (QDataStream ab Qt 5): Julianischer Tag (qint64), ms seit Mitternacht (quint32), 1 = UTC."""
    jd = t.toordinal() + 1721425
    ms = ((t.hour * 60 + t.minute) * 60 + t.second) * 1000 + t.microsecond // 1000
    return struct.pack(">qIB", jd, ms, 1)


MAGIC, SCHEMA, KENNUNG = 0xADBCCBDA, 2, "HAM-Operator-Toolbox"


def _kopf(typ: int) -> bytes:
    return struct.pack(">III", MAGIC, SCHEMA, typ) + _q_text(KENNUNG)


def _zeit(datum: str, uhr: str) -> datetime:
    uhr = (uhr + "000000")[:6]
    return datetime.strptime(datum + uhr, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)


def wsjtx_nachrichten(satz: dict) -> list[bytes]:
    """Heartbeat, „QSO Logged“ (5) und „Logged ADIF“ (12) zu einem Datensatz."""
    herz = _kopf(0) + struct.pack(">I", 3) + _q_text(__version__) + _q_text("")
    an = _zeit(satz.get("QSO_DATE", "19700101"), satz.get("TIME_ON", "000000"))
    ab = _zeit(satz.get("QSO_DATE_OFF", satz.get("QSO_DATE", "19700101")), satz.get("TIME_OFF", satz.get("TIME_ON", "")))
    freq = int(round(float(satz.get("FREQ", "0") or 0) * 1e6))
    modus = satz.get("SUBMODE") or satz.get("MODE", "")
    qso = (_kopf(5) + _q_zeit(ab) + _q_text(satz.get("CALL", "")) + _q_text(satz.get("GRIDSQUARE", ""))
           + struct.pack(">Q", freq) + _q_text(modus) + _q_text(satz.get("RST_SENT", ""))
           + _q_text(satz.get("RST_RCVD", "")) + _q_text(satz.get("TX_PWR", "")) + _q_text(satz.get("COMMENT", ""))
           + _q_text(satz.get("NAME", "")) + _q_zeit(an) + _q_text(satz.get("OPERATOR", ""))
           + _q_text(satz.get("STATION_CALLSIGN", "")) + _q_text(satz.get("MY_GRIDSQUARE", "")) + _q_text("")
           + _q_text("") + _q_text(satz.get("PROP_MODE", "")))
    adif_text = adif.kopf() + logbuch.datensatz(satz)
    return [herz, qso, _kopf(12) + _q_text(adif_text)]


def udp_wsjtx(ziel: str, satz: dict) -> Ergebnis:
    try:
        host, port = _ziel(ziel)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            for n in wsjtx_nachrichten(satz):
                s.sendto(n, (host, port))
    except (OSError, ValueError) as exc:
        return Ergebnis(False, f"WSJT-X UDP {ziel}: {exc}")
    return Ergebnis(True, f"WSJT-X UDP sent to {ziel}")


def udp_adif(ziel: str, satz: dict) -> Ergebnis:
    try:
        host, port = _ziel(ziel)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(logbuch.datensatz(satz).encode("utf-8"), (host, port))
    except (OSError, ValueError) as exc:
        return Ergebnis(False, f"ADIF UDP {ziel}: {exc}")
    return Ergebnis(True, f"ADIF UDP sent to {ziel}")


# --- zusammen ------------------------------------------------------------------------------------
def senden(dienst: str, z: Zugaenge, saetze: list[dict], rufzeichen: str = "") -> list[Ergebnis]:
    """Datensätze an einen Dienst; je Datensatz ein Ergebnis (LoTW: ein Ergebnis für alle)."""
    saetze = [_modus_fuer(dienst, s) for s in saetze]
    if dienst == "lotw":
        return [lotw(z.tqsl_pfad, z.lotw_standort, saetze)]
    aus = []
    for s in saetze:
        if dienst == "qrz":
            aus.append(qrz(z.qrz_schluessel, s))
        elif dienst == "clublog":
            aus.append(clublog(z.clublog_email, z.clublog_passwort, s.get("STATION_CALLSIGN") or rufzeichen,
                               z.clublog_api, s))
        elif dienst == "eqsl":
            aus.append(eqsl(z.eqsl_benutzer, z.eqsl_passwort, s, z.eqsl_qth))
        elif dienst == "udp_wsjtx":
            aus.append(udp_wsjtx(z.udp_wsjtx_ziel, s))
        elif dienst == "udp_adif":
            aus.append(udp_adif(z.udp_adif_ziel, s))
        else:
            raise ValueError(dienst)
        if aus[-1].abschalten:
            break
    return aus


def eingerichtet(dienst: str, z: Zugaenge) -> bool:
    return {"qrz": bool(z.qrz_schluessel), "clublog": bool(z.clublog_email and z.clublog_passwort and z.clublog_api),
            "eqsl": bool(z.eqsl_benutzer and z.eqsl_passwort), "lotw": bool(z.lotw_standort),
            "udp_wsjtx": z.udp_wsjtx, "udp_adif": z.udp_adif}.get(dienst, False)


def automatisch(z: Zugaenge) -> list[str]:
    """Dienste, an die jedes neue QSO sofort geht."""
    an = [d for d, f in (("qrz", z.qrz_auto), ("clublog", z.clublog_auto), ("eqsl", z.eqsl_auto),
                         ("lotw", z.lotw_auto), ("udp_wsjtx", z.udp_wsjtx), ("udp_adif", z.udp_adif)) if f]
    return [d for d in an if eingerichtet(d, z) and d not in z.gesperrt]
