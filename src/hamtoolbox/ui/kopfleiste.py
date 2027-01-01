"""Kopfleiste in zwei Zeilen: Geräte, Uhr und Zeitprüfung; darunter Betriebsart, Band und eine große
Frequenzanzeige (mit Kennzeichnung „experimentell“ bzw. „nur Empfang“).

Betriebsart und Band sind getrennte Auswahlen: Die Betriebsart fasst Varianten zusammen (Q65-60D, JT65C, Olivia
8/250 …); welche Variante gilt, legt der Bandeintrag fest. DATV und ATV haben keine Bandeinträge, sie wählen nur
ihren Reiter (Frequenz dort).
"""

from __future__ import annotations

import time
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from hamtoolbox.dienste.baender import Band
from hamtoolbox.dienste.zeit import Zeitpruefung, slot
from hamtoolbox.ui.frequenz import FrequenzAnzeige

#: Betriebsarten ohne Bandeintrag (Frequenz im eigenen Reiter)
SONDERMODI = ("DATV", "ATV", "Listen")
#: Gruppen verwandter Betriebsarten in der Auswahl (kleine Überschrift, Trennstrich dazwischen)
GRUPPEN = (("Weak signal", ("FT8", "FT4", "FT2", "LQ8", "Q65", "JT65", "JT4", "FST4", "MSK144")),
           ("Beacons", ("FST4W", "WSPR")),
           ("Text", ("JS8", "JTTY", "PSK31", "PSK63", "PSK125", "RTTY", "Olivia", "HELL", "CW")),
           ("Image", ("SSTV", "KG-STV")),
           ("Data", ("APRS/Packet", "FreeDATA", "ARDOP")),
           ("Voice", ("FreeDV", "M17", "Listen")),
           ("TV", ("DATV", "ATV")))
#: Reihenfolge der Betriebsarten in der Auswahl
REIHENFOLGE = tuple(m for _, gruppe in GRUPPEN for m in gruppe)
#: Gruppen der Bandauswahl in dieser Reihenfolge
BANDGRUPPEN = ("MF", "HF", "VHF/UHF", "Microwave", "Satellite")


SENDE_STIL = ("QProgressBar { border: 1px solid palette(mid); border-radius: 3px; text-align: center; }"
              "QProgressBar::chunk { background-color: #d32f2f; border-radius: 2px; }")


def bandgruppe(b: Band) -> str:
    if b.name.upper().startswith("QO-100"):
        return "Satellite"
    if b.dial_hz < 3e6:
        return "MF"
    return "HF" if b.dial_hz < 30e6 else "VHF/UHF" if b.dial_hz < 1e9 else "Microwave"


def ueberschrift(combo: QComboBox, titel: str) -> None:
    """Nicht wählbare kleine Überschrift, bei weiteren Gruppen mit Trennstrich davor."""
    if combo.count():
        combo.insertSeparator(combo.count())
    combo.addItem(titel)
    eintrag = combo.model().item(combo.count() - 1)
    eintrag.setFlags(Qt.ItemFlag.NoItemFlags)
    schrift = combo.font()
    schrift.setPointSizeF(max(8.0, schrift.pointSizeF() * 0.6))
    schrift.setBold(True)
    eintrag.setFont(schrift)


def eintraege(combo: QComboBox) -> list[str]:
    """Texte der wählbaren Einträge (ohne Überschriften und Trennstriche)."""
    return [combo.itemText(i) for i in range(combo.count()) if combo.itemData(i) is not None]


def familie(modus: str) -> str:
    """Betriebsart (Auswahl) zur Betriebsart des Bandeintrags."""
    m = modus.upper()
    if m.startswith("Q65"):
        return "Q65"
    if m.startswith("JT65"):
        return "JT65"
    if m.startswith("JT4"):
        return "JT4"
    if m.startswith("MSK144"):
        return "MSK144"
    if m.startswith("FST4W"):
        return "FST4W"
    if m.startswith("FST4"):
        return "FST4"
    if m.startswith("OLIVIA"):
        return "Olivia"
    if m.startswith("RTTY"):
        return "RTTY"
    if m.startswith("FREEDV"):
        return "FreeDV"
    if m == "FREEDATA":
        return "FreeDATA"
    if m.startswith("PACKET"):
        return "APRS/Packet"
    if m in ("USB", "LSB", "AM", "FM"):
        return "Listen"
    return m


class KurzLabel(QLabel):
    """Einzeiliger Text, der sich dem Platz anpasst: zu lang → „…“, vollständig im Tooltip."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.voll = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def setText(self, text: str) -> None:
        self.voll = text
        self._kuerzen()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._kuerzen()

    def _kuerzen(self) -> None:
        kurz = self.fontMetrics().elidedText(self.voll, Qt.TextElideMode.ElideRight, max(0, self.width() - 2))
        super().setText(kurz)
        self.setToolTip(self.voll if kurz != self.voll else "")


class LeistungsMarke(QLabel):
    """Höchste erlaubte Leistung (geraete/leistungsgrenzen.py); ohne Text ausgeblendet."""

    def zeige(self, text: str, tipp: str = "", warnung: str = "") -> None:
        """`warnung`: "hoch" (rot) oder "pruefen" (orange)."""
        from hamtoolbox.geraete import leistungsgrenzen
        self.setStyleSheet(leistungsgrenzen.stil(warnung))
        self.setText(text)
        self.setToolTip(tipp)
        self.setVisible(bool(text))


class Kopfleiste(QWidget):
    empfaenger_gewaehlt = Signal(str)
    band_gewaehlt = Signal(object)        # Band
    dial_geaendert = Signal(float)        # Hz
    empfang_umschalten = Signal(bool)
    sondermodus = Signal(str)             # "DATV" oder "ATV" gewählt
    msk_periode_geaendert = Signal(int)   # MSK144: 15 oder 30 s
    fst4_periode_geaendert = Signal(str, int)   # FST4/FST4W: Periode in s

    def __init__(self, parent=None):
        super().__init__(parent)
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(6, 4, 6, 4)
        aussen.setSpacing(4)
        lay = QHBoxLayout()
        aussen.addLayout(lay)
        lay.addWidget(QLabel("Receiver"))
        self.empfaenger = QComboBox()
        self.empfaenger.setMinimumWidth(220)
        lay.addWidget(self.empfaenger)
        self.start = QPushButton("Start RX")
        self.start.setCheckable(True)
        self.start.toggled.connect(self._start)
        lay.addWidget(self.start)
        lay.addSpacing(12)
        lay.addWidget(QLabel("Transmitter"))
        self.sender = QComboBox()
        self.sender.setMinimumWidth(200)
        lay.addWidget(self.sender)
        lay.addStretch(1)
        self.uhr = QLabel("--:--:-- UTC")
        schrift = self.uhr.font()
        schrift.setPointSize(schrift.pointSize() + 4)
        schrift.setBold(True)
        self.uhr.setFont(schrift)
        self.uhr.ensurePolished()                         # Platz für breite Ziffern, sonst ist „UTC“ anfangs abgeschnitten
        self.uhr.setMinimumWidth(self.uhr.fontMetrics().horizontalAdvance("00:00:00 UTC") + 4)
        lay.addWidget(self.uhr)
        self.periode = QProgressBar()
        self.periode.setMinimumWidth(150)
        self.periode.setMaximumWidth(170)
        self.periode.setTextVisible(True)
        self._sendet_anzeige = False
        lay.addWidget(self.periode)
        self.zeitsync = QLabel("Time: ?")
        lay.addWidget(self.zeitsync)

        z2 = QHBoxLayout()
        aussen.addLayout(z2)
        gross = self.font()
        gross.setPointSize(gross.pointSize() + 3)
        titel = QLabel("Mode")
        z2.addWidget(titel)
        self.modus = QComboBox()
        self.modus.setFont(gross)
        self.modus.setMinimumWidth(150)
        self.modus.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.modus.setToolTip("Choose the mode; the band list then shows the bands of this mode")
        z2.addWidget(self.modus)
        z2.addSpacing(12)
        z2.addWidget(QLabel("Band"))
        self.band = QComboBox()
        self.band.setFont(gross)
        self.band.setMinimumWidth(170)
        self.band.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.band.setToolTip("Band (band entry with the usual frequency of this mode)")
        z2.addWidget(self.band)
        self.tr = QComboBox()
        self.tr.setFont(gross)
        self.tr.addItems(["T/R 15 s", "T/R 30 s"])
        self.tr.setCurrentIndex(1)
        self.tr.setToolTip("MSK144: TX/RX period, applies on every band (30 s is common)")
        self.tr.hide()
        self.tr.currentIndexChanged.connect(self._tr)
        z2.addWidget(self.tr)
        self.msk_periode = 30
        self.fst4_tr = QComboBox()
        self.fst4_tr.setFont(gross)
        self.fst4_tr.setToolTip("FST4/FST4W: TX/RX period, applies on every band")
        self.fst4_tr.hide()
        self.fst4_tr.activated.connect(self._fst4_tr)
        z2.addWidget(self.fst4_tr)
        self.fst4_perioden = {"FST4": 60, "FST4W": 120}
        z2.addSpacing(12)
        self.dial = FrequenzAnzeige()
        self.dial.setRange(0.1, 20_000.0)
        z2.addWidget(self.dial)
        self.experimentell = QLabel("EXPERIMENTAL")
        self.experimentell.setStyleSheet("background:#a05a00; color:white; padding:2px 6px; border-radius:3px")
        self.experimentell.hide()
        z2.addWidget(self.experimentell)
        self.nur_empfang_marke = QLabel("RX ONLY")
        self.nur_empfang_marke.setStyleSheet("background:#555; color:white; padding:2px 6px; border-radius:3px")
        self.nur_empfang_marke.hide()
        z2.addWidget(self.nur_empfang_marke)
        self.leistung_marke = LeistungsMarke("")                  # höchste erlaubte Leistung (Hauptfenster setzt sie)
        self.leistung_marke.hide()
        z2.addWidget(self.leistung_marke)
        self.hinweis = KurzLabel()
        self.hinweis.setStyleSheet("color: gray")
        z2.addWidget(self.hinweis, 1)

        self._baender: list[Band] = []          # alle angebotenen Einträge
        self._sichtbar: list[Band] = []         # Einträge der gewählten Betriebsart
        self._nur_empfang: dict[str, str] = {}
        self.modus.currentIndexChanged.connect(self._modus)
        self.band.currentIndexChanged.connect(self._band)
        self.empfaenger.currentIndexChanged.connect(
            lambda i: self.empfaenger_gewaehlt.emit(self.empfaenger.itemData(i) or ""))
        self.dial.valueChanged.connect(lambda v: self.dial_geaendert.emit(v * 1e6))

    def setze_leistung(self, text: str, tipp: str = "", warnung: str = "") -> None:
        self.leistung_marke.zeige(text, tipp, warnung)

    def _start(self, an: bool) -> None:
        self.start.setText("Stop RX" if an else "Start RX")
        self.empfang_umschalten.emit(an)

    # --- Betriebsart und Band ---------------------------------------------------------------------
    def setze_baender(self, baender: list[Band], aktiv: str, nur_empfang: dict[str, str] | None = None) -> None:
        """`nur_empfang`: Schlüssel → Grund für Einträge, auf denen nicht gesendet werden darf."""
        self._nur_empfang = nur_empfang or {}
        self._baender = baender
        vorhanden = {familie(b.modus) for b in baender}
        modi = [m for m in REIHENFOLGE if m in vorhanden or m in SONDERMODI]
        modi += sorted(vorhanden - set(modi))
        ziel = next((b for b in baender if b.schluessel == aktiv), baender[0] if baender else None)
        self.modus.blockSignals(True)
        self.modus.clear()
        gruppen = [(t, [m for m in g if m in modi]) for t, g in GRUPPEN]
        gruppen.append(("Other", [m for m in modi if m not in REIHENFOLGE]))
        for titel, liste in gruppen:
            if liste:
                ueberschrift(self.modus, titel)
                for m in liste:
                    self.modus.addItem(m, m)
        if ziel is not None:
            self.modus.setCurrentText(familie(ziel.modus))
        self.modus.blockSignals(False)
        self._bandliste(ziel.schluessel if ziel else "")

    def setze_msk_periode(self, sekunden: int) -> None:
        self.tr.blockSignals(True)
        self.tr.setCurrentIndex(0 if sekunden == 15 else 1)
        self.tr.blockSignals(False)
        self.msk_periode = 15 if sekunden == 15 else 30

    def _tr(self, i: int) -> None:
        self.msk_periode = 15 if i == 0 else 30
        self.msk_periode_geaendert.emit(self.msk_periode)
        if self.modus.currentText() == "MSK144":
            alt = self.aktuelles_band
            self._bandliste(alt.schluessel if alt else "")

    def setze_fst4_periode(self, fam: str, sekunden: int) -> None:
        self.fst4_perioden[fam] = sekunden

    def _fst4_tr(self, _i: int) -> None:
        fam = self.modus.currentText()
        self.fst4_perioden[fam] = int(self.fst4_tr.currentData())
        self.fst4_periode_geaendert.emit(fam, self.fst4_perioden[fam])
        alt = self.aktuelles_band
        self._bandliste(alt.name + "|" + f"{fam}-{self.fst4_perioden[fam]}" if alt else "")

    @staticmethod
    def variante(b: Band) -> str:
        """Teil der Betriebsart, der über die Familie hinausgeht (Q65-60A → 60A, JT65B → B, PACKET → "")."""
        fam = familie(b.modus).upper()
        m = b.modus.upper()
        if fam == "LISTEN":
            return b.modus
        if m.startswith("PACKET"):                       # Packet: Baudrate statt des internen Namens
            return {"PACKET": "1200 Bd", "PACKET-300": "300 Bd", "PACKET-9600": "9600 Bd",
                    "PACKET-LORA": "LoRa"}.get(m, b.modus)
        return b.modus[len(fam):].lstrip("-") if m.startswith(fam) else b.modus

    def _bandliste(self, aktiv: str = "") -> None:
        fam = self.modus.currentText()
        sichtbar = [b for b in self._baender if familie(b.modus) == fam]
        self.tr.setVisible(fam == "MSK144")
        self.fst4_tr.setVisible(fam in ("FST4", "FST4W"))
        if fam in ("FST4", "FST4W"):
            from hamtoolbox.modi import fst4
            perioden = fst4.PERIODEN_FST4W if fam == "FST4W" else tuple(fst4.NSPS)
            self.fst4_tr.blockSignals(True)
            self.fst4_tr.clear()
            for p in perioden:
                self.fst4_tr.addItem(f"T/R {p // 60} min" if p >= 60 else f"T/R {p} s", p)
            self.fst4_tr.setCurrentIndex(max(0, self.fst4_tr.findData(self.fst4_perioden[fam])))
            self.fst4_tr.blockSignals(False)
        if fam in ("MSK144", "FST4", "FST4W"):
            # eine Zeile je Band, Periode aus der T/R-Wahl; Sperre „nur Empfang“ des Eintrags gilt weiter
            modus = ("MSK144-30" if self.msk_periode == 30 else "MSK144") if fam == "MSK144" else \
                f"{fam}-{self.fst4_perioden[fam]}"
            je_band = {}
            for b in sichtbar:
                if b.name not in je_band or b.modus == modus:
                    je_band[b.name] = b
            neu = []
            for b in je_band.values():
                n = replace(b, modus=modus)
                grund = self._nur_empfang.get(b.schluessel)
                if grund:
                    self._nur_empfang[n.schluessel] = grund      # dasselbe Wörterbuch wie im Hauptfenster
                neu.append(n)
            sichtbar = neu
        # aufsteigend nach Frequenz (Dial), unabhängig von der Reihenfolge der Bandtabelle
        sichtbar = sorted(sichtbar, key=lambda x: (BANDGRUPPEN.index(bandgruppe(x)), x.dial_hz, x.name, x.modus))
        self._sichtbar = sichtbar
        namen = [b.name for b in self._sichtbar]
        self.band.blockSignals(True)
        self.band.clear()
        gruppe = None
        for b in self._sichtbar:
            if bandgruppe(b) != gruppe:
                gruppe = bandgruppe(b)
                ueberschrift(self.band, gruppe)
            text = b.name
            var = self.variante(b)
            if namen.count(b.name) > 1 and var:
                text += f"  {var}"                     # nur wenn es auf dem Band mehrere Varianten gibt
            grund = self._nur_empfang.get(b.schluessel)
            if grund:
                text += " – RX only"
            if b.experimentell:
                text += " (exp.)"
            self.band.addItem(text, b.schluessel)
            tipp = "\n".join(t for t in (f"{b.name} {b.modus}", grund, ("Experimental: " + (b.hinweis or ""))
                                          if b.experimentell else b.hinweis) if t)
            self.band.setItemData(self.band.count() - 1, tipp, Qt.ItemDataRole.ToolTipRole)
        self.band.setEnabled(bool(self._sichtbar))
        self.dial.setEnabled(bool(self._sichtbar))
        i = self.band.findData(aktiv) if self._sichtbar and aktiv else -1
        if i < 0 and self._sichtbar:
            name = aktiv.split("|")[0]
            wahl = next((b for b in self._sichtbar if b.name == name), self._sichtbar[0])
            i = self.band.findData(wahl.schluessel)
        self.band.setCurrentIndex(i)
        self.band.blockSignals(False)
        if self._sichtbar:
            self._band(i)

    def _modus(self, _i: int) -> None:
        if self.modus.currentData() is None:                  # Überschrift: bei der vorigen Betriebsart bleiben
            j = self.modus.findData(getattr(self, "_letzter_modus", None))
            if j >= 0:
                self.modus.setCurrentIndex(j)
            return
        fam = self.modus.currentText()
        self._letzter_modus = fam
        if fam in SONDERMODI and not any(familie(b.modus) == fam for b in self._baender):
            self._sichtbar = []
            self.band.blockSignals(True)
            self.band.clear()
            self.band.addItem("Frequency in tab")
            self.band.setEnabled(False)
            self.band.blockSignals(False)
            self.dial.setEnabled(False)
            self.experimentell.hide()
            self.nur_empfang_marke.hide()
            self.setze_leistung("")
            self.hinweis.setText("")
            self.sondermodus.emit(fam)
            return
        # gleiches Band wie bisher bevorzugen
        alt = self.aktuelles_band
        kandidaten = [b for b in self._baender if familie(b.modus) == fam]
        wahl = next((b for b in kandidaten if alt and b.name == alt.name), kandidaten[0] if kandidaten else None)
        self._bandliste(wahl.schluessel if wahl else "")

    def _zeile(self, i: int) -> Band | None:
        """Bandeintrag der Zeile i der Bandauswahl (None bei Überschrift oder Trennstrich)."""
        key = self.band.itemData(i) if i >= 0 else None
        return next((b for b in self._sichtbar if b.schluessel == key), None) if key is not None else None

    def _band(self, i: int) -> None:
        b = self._zeile(i)
        if b is None:
            alt = getattr(self, "_letztes_band", None)       # Überschrift: beim vorigen Band bleiben
            j = self.band.findData(alt) if alt else -1
            if j >= 0 and j != i:
                self.band.setCurrentIndex(j)
            return
        self._letztes_band = b.schluessel
        self.experimentell.setVisible(b.experimentell)
        self.experimentell.setToolTip(b.hinweis)
        grund = self._nur_empfang.get(b.schluessel, "")
        self.nur_empfang_marke.setVisible(bool(grund))
        self.nur_empfang_marke.setToolTip(grund)
        self.hinweis.setText(b.hinweis)
        self.dial.blockSignals(True)
        self.dial_grenzen(b)
        self.dial.setValue(b.dial_hz / 1e6)
        self.dial.blockSignals(False)
        self.dial.update()
        self.band_gewaehlt.emit(b)

    def dial_grenzen(self, b: Band | None, breite_hz: float | None = None) -> None:
        """Hörbetrieb: Dial nur so weit, dass das Empfangsfilter im Amateurband bleibt; sonst frei."""
        from hamtoolbox.modi import betriebsarten as ba
        if b is not None and ba.ist_hoeren(b.modus):
            from hamtoolbox.dsp import hoeren
            from hamtoolbox.geraete import sicherheit
            band = sicherheit.amateurband(b.dial_hz)
            if band:
                art = b.modus.upper()
                lo, hi = hoeren.dial_grenzen(art, breite_hz or hoeren.STANDARD_BREITE[art], band[0], band[1])
                self.dial.setRange(lo / 1e6, hi / 1e6)
                if not lo <= self.dial.value() * 1e6 <= hi:
                    self.dial.setValue(min(max(self.dial.value() * 1e6, lo), hi) / 1e6)
                return
        self.dial.setRange(0.1, 20_000.0)

    def abstimmen(self, fam: str, dial_hz: float) -> bool:
        """Betriebsart, passendes Band und Dial-Frequenz einstellen (z. B. abweichende Frequenz einer
        DXpedition). False, wenn es die Betriebsart auf diesem Band nicht gibt."""
        from hamtoolbox.dienste import adif
        ziel = adif.band(dial_hz).lower()
        kandidaten = [b for b in self._baender
                      if familie(b.modus) == fam and b.basis.replace(" ", "").lower() == ziel]
        # erst Einträge mit Sendeerlaubnis, dann der nächstgelegene
        kandidaten.sort(key=lambda b: (b.schluessel in self._nur_empfang, abs(b.dial_hz - dial_hz)))
        if not ziel or not kandidaten:
            return False
        if self.modus.currentText() != fam:
            self.modus.setCurrentText(fam)
        i = self.band.findData(kandidaten[0].schluessel)
        if i != self.band.currentIndex():
            self.band.setCurrentIndex(i)
        self.dial.setValue(dial_hz / 1e6)
        return True

    @property
    def aktuelles_band(self) -> Band | None:
        return self._zeile(self.band.currentIndex())

    def alle_eintraege(self) -> list[str]:
        """Alle angebotenen Einträge als Text „Band Betriebsart[ – nur Empfang]“ (für Prüfungen und Hilfe)."""
        return [f"{b.name} {b.modus}" + (" – RX only" if b.schluessel in self._nur_empfang else "")
                for b in self._baender]

    def setze_geraete(self, eintraege: list[tuple[str, str]], aktiv: str) -> None:
        self.empfaenger.blockSignals(True)
        self.empfaenger.clear()
        for kennung, name in eintraege:
            self.empfaenger.addItem(name, kennung)
        i = self.empfaenger.findData(aktiv)
        self.empfaenger.setCurrentIndex(i if i >= 0 else 0)
        self.empfaenger.blockSignals(False)

    def setze_sender(self, eintraege: list[tuple[str, str]], aktiv: str) -> None:
        self.sender.blockSignals(True)
        self.sender.clear()
        self.sender.addItem("– none –", "")
        for kennung, name in eintraege:
            self.sender.addItem(name, kennung)
        i = self.sender.findData(aktiv)
        self.sender.setCurrentIndex(i if i >= 0 else 0)
        self.sender.blockSignals(False)

    def takt(self, periode_s: float, sendet: bool = False) -> None:
        if sendet != self._sendet_anzeige:                 # Balken rot, solange gesendet wird
            self._sendet_anzeige = sendet
            self.periode.setStyleSheet(SENDE_STIL if sendet else "")
        t = time.time()
        self.uhr.setText(time.strftime("%H:%M:%S UTC", time.gmtime(t)))
        s = slot(t, periode_s)
        self.periode.setMaximum(int(periode_s * 10))
        self.periode.setValue(int(s.sekunde * 10))
        self.periode.setFormat(f"{'even' if s.gerade else 'odd'}  {s.sekunde:4.1f} s")

    def zeige_zeitpruefung(self, z: Zeitpruefung) -> None:
        farben = {"ok": "#2e7d32", "warnung": "#a05a00", "falsch": "#b00020", "unbekannt": "#666"}
        if z.abweichung_s is None:
            text = f"Time: unknown ({z.fehler})"
        else:
            text = f"Time: {z.abweichung_s * 1000:+.0f} ms"
        self.zeitsync.setText(text)
        self.zeitsync.setToolTip(f"NTP server {z.server}")
        self.zeitsync.setStyleSheet(f"color:white; background:{farben[z.zustand]}; padding:2px 6px; border-radius:3px")
