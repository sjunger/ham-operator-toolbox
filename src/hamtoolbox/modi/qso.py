"""QSO-Ablauf für FT8/FT4 wie WSJT-X „Auto Seq“ (ohne Oberfläche, gut testbar).

Tx1 = Anruf mit Locator, Tx2 = Rapport, Tx3 = R+Rapport, Tx4 = RR73, Tx5 = 73, Tx6 = CQ.

- Antwort auf meinen CQ („EIGEN DX JO62“) → Tx2
- Rapport an mich („EIGEN DX -12“) → Tx3
- R-Rapport an mich („EIGEN DX R-12“) → Tx4 (RR73); QSO gilt nach dem Senden als vollständig
- RR73/RRR an mich → Tx5 (73); QSO nach dem Senden vollständig
- 73 an mich, nachdem ich RR73 gesendet habe → fertig

LQ8 (`lq8=True`) kommt mit vier Aussendungen aus: CQ (Tx6) – Anruf mit Locator und Rapport (Tx1) – R+Rapport (Tx3) –
73 (Tx5). Wer CQ gerufen hat, wiederholt R+Rapport, bis das 73 der Gegenstation da ist; erst dann ist das QSO vollständig.

Nach einem vollständigen QSO wird Enable Tx abgeschaltet und ein Logeintrag angeboten.
Watchdog: nach `watchdog_aussendungen` Aussendungen ohne Fortschritt wird Enable Tx abgeschaltet.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from hamtoolbox.modi.ftx import Dekodierung
from hamtoolbox.modi.nachrichten import contest, lq8, standard

RAPPORT_RE = re.compile(r"^(R)?([+-]\d{2})$")
LOCATOR_RE = re.compile(r"^[A-R]{2}\d{2}$")
#: EU-VHF-Austausch: [R] RS + laufende Nummer (4 Stellen) + Locator (6 Stellen)
EU_VHF_RE = re.compile(r"^(R )?(5[2-9])(\d{4}) ([A-R]{2}\d{2}[A-X]{2})$")


@dataclass
class QsoDaten:
    dx: str = ""
    dx_locator: str = ""
    rst_gesendet: str = ""      # mein Rapport an die Gegenstation
    rst_empfangen: str = ""     # ihr Rapport an mich
    beginn: float = 0.0
    freq_hz: float = 0.0        # Frequenz der Gegenstation (Dial + Audio)
    stx: str = ""               # eigene laufende Nummer (Contest)
    srx: str = ""               # empfangene laufende Nummer


@dataclass
class QsoAblauf:
    eigen: str
    locator: str
    auto_seq: bool = True
    watchdog_aussendungen: int = 20
    tx: int = 5                     # 0 … 5 = Tx1 … Tx6
    senden_an: bool = False         # Enable Tx
    qso: QsoDaten = field(default_factory=QsoDaten)
    ohne_fortschritt: int = 0
    fertig: bool = False            # vollständiges QSO, Logeintrag steht an
    _rr73_gesendet: bool = False
    contest: str = ""               # "", "eu_vhf", "ww_digi" (siehe nachrichten.contest)
    lq8: bool = False               # Betriebsart LQ8: anderer Ablauf
    _abgeschlossen: bool = False    # LQ8: dieses QSO wurde schon zum Loggen angeboten
    naechste_nr: int = 1            # eigene laufende Nummer für das nächste QSO

    def texte(self) -> list[str]:
        rapport = int(self.qso.rst_gesendet) if self.qso.rst_gesendet else -10
        if self.lq8:
            return lq8(self.eigen, self.locator, self.qso.dx, rapport)
        if self.contest in ("eu_vhf", "ww_digi"):
            nr = int(self.qso.stx) if self.qso.stx.isdigit() else self.naechste_nr
            return contest(self.contest, self.eigen, self.locator, self.qso.dx, rapport, nr)
        return standard(self.eigen, self.locator, self.qso.dx, rapport)

    def _nummer_vergeben(self) -> None:
        if self.contest and not self.qso.stx:
            self.qso.stx = f"{self.naechste_nr:03d}"

    @property
    def aktueller_text(self) -> str:
        return self.texte()[self.tx]

    # --- Bedienung -------------------------------------------------------------------------
    def anrufen(self, d: Dekodierung, t_slot: float, dial_hz: float) -> None:
        """Doppelklick auf eine Station: sie anrufen (Tx1), Rapport aus ihrem S/N."""
        self.qso = QsoDaten(dx=d.sender, dx_locator=d.locator, rst_gesendet=f"{d.snr_db:+03d}", beginn=t_slot,
                            freq_hz=dial_hz + d.freq_hz)
        self._nummer_vergeben()
        self.tx = 0
        self.fertig = self._abgeschlossen = False
        self._rr73_gesendet = False
        self.ohne_fortschritt = 0

    def cq(self) -> None:
        self.qso = QsoDaten()
        self.tx = 5
        self.fertig = self._abgeschlossen = False
        self._rr73_gesendet = False
        self.ohne_fortschritt = 0

    # --- Ereignisse ------------------------------------------------------------------------
    def auf_dekodierungen(self, liste: list[Dekodierung], t_slot: float, dial_hz: float) -> bool:
        """Dekodierungen eines Slots auswerten. Rückgabe: True, wenn sich Tx oder Gegenstation geändert hat."""
        if not self.auto_seq:
            return False
        if self.lq8:
            return self._lq8_dekodierungen(liste, t_slot, dial_hz)
        eigen = self.eigen.upper()
        for d in liste:
            w = [x.strip("<>") for x in d.text.upper().split()]     # EU VHF: Rufzeichen als <Hash>
            if len(w) < 2 or w[0] != eigen:
                continue
            absender = w[1]
            if self.qso.dx and absender != self.qso.dx:
                continue  # jemand anderes ruft, laufendes QSO nicht verlassen
            rest = w[2] if len(w) > 2 else ""
            vorher = (self.tx, self.qso.dx)
            if not self.qso.dx:
                self.qso = QsoDaten(dx=absender, beginn=t_slot, freq_hz=dial_hz + d.freq_hz)
                self._nummer_vergeben()
            self.qso.rst_gesendet = self.qso.rst_gesendet or f"{d.snr_db:+03d}"
            m = RAPPORT_RE.match(rest)
            ganz = " ".join(w[2:])
            eu = EU_VHF_RE.match(ganz)
            if eu:                                # EU VHF: RS, Nummer, Locator der Gegenstation
                self.qso.rst_empfangen, self.qso.srx, self.qso.dx_locator = eu.group(2), eu.group(3), eu.group(4)
                self.tx = 3 if eu.group(1) else 2
            elif self.contest == "ww_digi" and len(w) == 4 and w[2] == "R" and LOCATOR_RE.match(w[3]):
                self.qso.dx_locator = w[3]
                self.tx = 3                       # „R Locator“ → RR73
            elif rest in ("RR73", "RRR"):            # vor dem Locator prüfen: „RR73“ sieht aus wie ein Locator
                self.tx = 4                       # Tx5: 73
            elif LOCATOR_RE.match(rest):
                self.qso.dx_locator = rest
                # Antwort auf CQ bzw. Austausch (WW Digi): eigener Austausch; im WW Digi nach eigenem Tx1 mit R
                self.tx = 2 if (self.contest == "ww_digi" and self.tx == 0) else 1
            elif m and not m.group(1):
                self.qso.rst_empfangen = m.group(2)
                self.tx = 2                       # Tx3: R+Rapport
            elif m and m.group(1):
                self.qso.rst_empfangen = m.group(2)
                self.tx = 3                       # Tx4: RR73
            elif rest == "73":
                if self._rr73_gesendet or self.tx == 3:
                    self._abschliessen()
                self.tx = 4 if not self.fertig else self.tx
            if (self.tx, self.qso.dx) != vorher:
                self.ohne_fortschritt = 0
                return True
        return False

    def _lq8_dekodierungen(self, liste: list[Dekodierung], t_slot: float, dial_hz: float) -> bool:
        eigen = self.eigen.upper()
        for d in liste:
            w = [x.strip("<>") for x in d.text.upper().split()]
            if not d.sender or d.art not in ("call", "report73", "73") or eigen not in w:
                continue
            if d.art == "call" and w[0] != eigen or d.sender == eigen:
                continue
            if self.tx == 5 and self.qso.dx and d.sender != self.qso.dx and d.art == "call":
                self.cq()                         # CQ nach dem letzten QSO: neuer Anrufer
            if self.qso.dx and d.sender != self.qso.dx:
                continue                          # laufendes QSO nicht verlassen
            vorher = (self.tx, self.qso.dx, self.fertig)
            if d.art == "73":
                if self.tx != 2:
                    continue                      # ohne vorherigen Rapport von mir kein QSO
                self._abschliessen()
                self.tx, self.senden_an = 5, False
            else:
                if not self.qso.dx or self._abgeschlossen and d.art == "call":
                    self.qso = QsoDaten(dx=d.sender, beginn=t_slot, freq_hz=dial_hz + d.freq_hz)
                    self._abgeschlossen = False
                self.qso.rst_gesendet = self.qso.rst_gesendet or f"{max(-26, min(5, d.snr_db)):+03d}"
                # „EIGEN DX JO62 -12“, „EIGEN DX R-12“ oder an zwei Stationen „<EIGEN> R-12 <ANDERE> R+03 <DX>“
                rapport = next((m for x in w[w.index(eigen) + 1:] if (m := RAPPORT_RE.match(x))), None)
                if rapport:
                    self.qso.rst_empfangen = rapport.group(2)
                if d.art == "call":
                    self.qso.dx_locator = d.locator or self.qso.dx_locator
                self.tx = 2 if d.art == "call" else 4
            if (self.tx, self.qso.dx, self.fertig) != vorher:
                self.ohne_fortschritt = 0
                return True
        return False

    def nach_aussendung(self) -> None:
        """Nach jeder eigenen Aussendung: Abschluss erkennen, Watchdog führen."""
        if self.tx == 3 and not self.lq8:
            self._rr73_gesendet = True
            self._abschliessen()
        elif self.tx == 4 and self.qso.dx:
            self._abschliessen()
            self.senden_an = False
        self.ohne_fortschritt += 1
        if self.ohne_fortschritt >= self.watchdog_aussendungen:
            self.senden_an = False

    def _abschliessen(self) -> None:
        if not self.fertig and self.qso.dx and not (self.lq8 and self._abgeschlossen):
            self.fertig = self._abgeschlossen = True

    def log_erledigt(self) -> None:
        """Nach dem Logeintrag: zurück auf CQ, aber Enable Tx bleibt aus."""
        self.fertig = False
        self.senden_an = False if self.tx == 4 else self.senden_an
