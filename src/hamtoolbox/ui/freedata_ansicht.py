"""Arbeitsplatz „FreeDATA“: Stationsliste (CQ, QRV, Bake, Ping), Chat je Gegenstation mit Zustellstatus (⏳ läuft,
✓✓ zugestellt, blau ✓✓ gelesen, ✗ fehlgeschlagen), Anhänge (Bilder verkleinert und als Vorschau), ARQ-Fortschritt.
Die Station (`hamtoolbox.modi.freedata.station`) meldet aus ihren Fäden; die Ansicht holt die Meldungen per Signal
in den GUI-Faden."""

from __future__ import annotations

import base64
import html
import io
import json
import time
from pathlib import Path

from PySide6.QtCore import QByteArray, QTimer, QUrl, Signal
from PySide6.QtGui import QImage, QTextDocument
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QProgressBar, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QTextBrowser,
                               QVBoxLayout, QWidget)

from hamtoolbox.dienste import pfade

MAX_KANTE = 640
BANDBREITEN = [("2438 Hz (all levels)", 2438), ("1700 Hz", 1700), ("500 Hz", 500), ("250 Hz (DATAC4 only)", 250)]
DATEI = "freedata_nachrichten.json"


def bild_verkleinern(daten: bytes, kante: int = MAX_KANTE, qualitaet: int = 60) -> tuple[bytes, str]:
    """Bild auf höchstens `kante` Pixel (lange Seite) als WebP verkleinern; Nicht-Bilder unverändert."""
    try:
        from PIL import Image
        b = Image.open(io.BytesIO(daten))
        b.thumbnail((kante, kante))
        aus = io.BytesIO()
        b.convert("RGB").save(aus, "WEBP", quality=qualitaet, method=6)
        return aus.getvalue(), "image/webp"
    except Exception:
        return daten, ""


class FreedataAnsicht(QWidget):
    ereignis_sig = Signal(str, object)          # aus den Fäden der Station
    freigabe_geaendert = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.station = None
        self._gespraech = ""
        self._bilder = 0
        lay = QVBoxLayout(self)
        self.kopf = QLabel("Choose a band with mode FREEDATA")
        lay.addWidget(self.kopf)
        oben = QHBoxLayout()
        self.freigabe = QCheckBox("Enable TX")
        self.freigabe.setToolTip("Only then the station transmits – including automatic replies (ping, QRV, ARQ)")
        self.freigabe.toggled.connect(self.freigabe_geaendert)
        oben.addWidget(self.freigabe)
        self.cq = QPushButton("CQ")
        self.cq.clicked.connect(lambda: self.station and self.station.cq())
        oben.addWidget(self.cq)
        self.bake = QCheckBox("Beacon every")
        self.bake_min = QSpinBox()
        self.bake_min.setRange(5, 120)
        self.bake_min.setValue(10)
        self.bake_min.setSuffix(" min")
        self.bake.toggled.connect(self._bake_umschalten)
        oben.addWidget(self.bake)
        oben.addWidget(self.bake_min)
        self.antworten = QCheckBox("answer CQ")
        self.antworten.setChecked(True)
        self.antworten.toggled.connect(lambda an: self.station and setattr(self.station, "auf_cq_antworten", an))
        oben.addWidget(self.antworten)
        oben.addWidget(QLabel("Bandwidth"))
        self.bandbreite = QComboBox()
        for t, w in BANDBREITEN:
            self.bandbreite.addItem(t, w)
        self.bandbreite.currentIndexChanged.connect(
            lambda: self.station and setattr(self.station, "max_bw", self.bandbreite.currentData()))
        oben.addWidget(self.bandbreite)
        oben.addStretch(1)
        self.fortschritt = QProgressBar()
        self.fortschritt.setMaximumWidth(260)
        self.fortschritt.setFormat("ARQ %p %")
        self.fortschritt.hide()
        oben.addWidget(self.fortschritt)
        self.zustand = QLabel("")
        oben.addWidget(self.zustand)
        lay.addLayout(oben)

        mitte = QHBoxLayout()
        lay.addLayout(mitte, 1)
        links = QGroupBox("Heard stations")
        lv = QVBoxLayout(links)
        self.stationen = QTableWidget(0, 5)
        self.stationen.setHorizontalHeaderLabels(["Callsign", "Locator", "Type", "S/N", "UTC"])
        self.stationen.verticalHeader().hide()
        self.stationen.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.stationen.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.stationen.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.stationen.cellDoubleClicked.connect(lambda r, _c: self._gespraech_waehlen(
            self.stationen.item(r, 0).text()))
        lv.addWidget(self.stationen, 1)
        zeile = QHBoxLayout()
        self.ping_ziel = QLineEdit()
        self.ping_ziel.setPlaceholderText("Callsign")
        ping = QPushButton("Ping")
        ping.clicked.connect(self._ping)
        zeile.addWidget(self.ping_ziel, 1)
        zeile.addWidget(ping)
        lv.addLayout(zeile)
        mitte.addWidget(links, 2)

        rechts = QGroupBox("Messages")
        rv = QHBoxLayout(rechts)
        self.gespraeche = QListWidget()
        self.gespraeche.setMaximumWidth(170)
        self.gespraeche.currentTextChanged.connect(lambda t: self._gespraech_waehlen(t.split("  ")[0]) if t else None)
        rv.addWidget(self.gespraeche)
        chat = QVBoxLayout()
        self.verlauf = QTextBrowser()
        self.verlauf.setOpenLinks(False)
        chat.addWidget(self.verlauf, 1)
        f = QFormLayout()
        self.ziel = QLineEdit()
        self.ziel.setPlaceholderText("Callsign of the DX station")
        f.addRow("To", self.ziel)
        ez = QHBoxLayout()
        self.text = QLineEdit()
        self.text.setPlaceholderText("Message, Enter sends")
        self.text.returnPressed.connect(self._senden)
        self.anhang_knopf = QPushButton("Attachment …")
        self.anhang_knopf.clicked.connect(self._anhang_waehlen)
        self.senden_knopf = QPushButton("Send")
        self.senden_knopf.clicked.connect(self._senden)
        ez.addWidget(self.text, 1)
        ez.addWidget(self.anhang_knopf)
        ez.addWidget(self.senden_knopf)
        f.addRow("Text", ez)
        self.anhang_info = QLabel("")
        self.anhang_info.setStyleSheet("color: gray")
        f.addRow("", self.anhang_info)
        chat.addLayout(f)
        rv.addLayout(chat, 1)
        mitte.addWidget(rechts, 3)
        hinweis = QLabel("Compatible with FreeDATA 0.18 (signalling DATAC13/14, data DATAC4 … OFDM-2438). ✓✓ = confirmed by "
                         "the DX station; blue ✓✓ = read (only between HAM Operator Toolbox stations). Images "
                         f"are reduced to {MAX_KANTE} pixels (WebP).")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        self._anhaenge: list[dict] = []
        self._bake_takt = QTimer(self)
        self._bake_takt.timeout.connect(lambda: self.station and self.station.bake())
        self.ereignis_sig.connect(self._ereignis)

    # --- Station -------------------------------------------------------------------------------
    def setze_station(self, st) -> None:
        self.station = st
        if st is not None:
            st.auf_cq_antworten = self.antworten.isChecked()
            st.max_bw = self.bandbreite.currentData()
            self._laden()
        self._gespraeche_fuellen()
        self._verlauf_zeigen()

    def melden(self, art: str, daten: dict) -> None:
        """Rückruf für die Station (beliebiger Faden)."""
        self.ereignis_sig.emit(art, daten)

    def _ereignis(self, art: str, d: dict) -> None:
        if art == "gehoert":
            self._station_eintragen(d)
        elif art == "ping_ack":
            self.zustand.setText(f"Ping reply from {d['ruf'] or '?'}: there {d['snr_dort']:+.1f} dB, "
                                 f"here {d['snr_hier']:+.0f} dB, {d['locator']}")
        elif art == "arq":
            g = max(1, d.get("gesamt", 0))
            self.fortschritt.setVisible(d["zustand"] not in ("ENDED", "FAILED", "ABORTED"))
            self.fortschritt.setValue(int(100 * d.get("stand", 0) / g))
            pfeil = "→" if d["richtung"] == "aus" else "←"
            rate = f", {d['bit_s']} bit/s" if "bit_s" in d else ""
            self.zustand.setText(f"ARQ {pfeil} {d['dx']}: {d['zustand']} {d.get('stand', 0)}/{d.get('gesamt', 0)} B"
                                 + (f", level {d['stufe']}" if "stufe" in d else "") + rate)
        elif art == "nachricht":
            self._speichern()
            self._gespraeche_fuellen()
            n = d["nachricht"]
            gegen = n.origin if n.eingehend else n.destination
            if gegen == self._gespraech:
                self._verlauf_zeigen()
                if n.eingehend and self.isVisible():
                    self.station.gelesen(n)
        elif art == "fehler":
            self.zustand.setText(d.get("text", ""))

    def _station_eintragen(self, d: dict) -> None:
        for r in range(self.stationen.rowCount()):
            if self.stationen.item(r, 0).text() == d["ruf"]:
                break
        else:
            r = self.stationen.rowCount()
            self.stationen.insertRow(r)
        werte = (d["ruf"], d.get("locator", ""), d["art"] + (" (away)" if d.get("away") else ""),
                 f"{d['snr']:+.0f}", time.strftime("%H:%M:%S", time.gmtime()))
        for c, w in enumerate(werte):
            self.stationen.setItem(r, c, QTableWidgetItem(w))

    # --- Bedienung -------------------------------------------------------------------------------
    def _ping(self) -> None:
        z = self.ping_ziel.text().strip().upper()
        if self.station and z:
            self.station.ping(z)
            self.zustand.setText(f"Ping to {z} …")

    def _bake_umschalten(self, an: bool) -> None:
        if an and self.station:
            self.station.bake()
            self._bake_takt.start(self.bake_min.value() * 60_000)
        else:
            self._bake_takt.stop()

    def _anhang_waehlen(self) -> None:
        pfade_, _ = QFileDialog.getOpenFileNames(self, "Choose attachment", str(Path.home()))
        for p in pfade_:
            daten = Path(p).read_bytes()
            name, typ = Path(p).name, ""
            if Path(p).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic"):
                daten, typ = bild_verkleinern(daten)
                if typ:
                    name = Path(p).stem + ".webp"
            self._anhaenge.append({"name": name, "type": typ or "application/octet-stream", "data": daten})
        self.anhang_info.setText(", ".join(f"{a['name']} ({len(a['data']) / 1024:.1f} kB)" for a in self._anhaenge))

    def _senden(self) -> None:
        if not self.station:
            return
        ziel = (self.ziel.text().strip() or self._gespraech).upper()
        text = self.text.text().strip()
        if not ziel or not (text or self._anhaenge):
            return
        if not self.freigabe.isChecked():
            self.zustand.setText("“Enable TX” first")
            return
        self.station.nachricht_senden(ziel, text, self._anhaenge)
        self._anhaenge = []
        self.anhang_info.setText("")
        self.text.clear()
        self._gespraech = ziel if "-" in ziel else f"{ziel}-0"
        self._speichern()
        self._gespraeche_fuellen()
        self._verlauf_zeigen()

    # --- Gespräche -------------------------------------------------------------------------------
    def _gespraeche_fuellen(self) -> None:
        if not self.station:
            self.gespraeche.clear()
            return
        partner: dict[str, int] = {}
        for n in self.station.nachrichten:
            g = n.origin if n.eingehend else n.destination
            partner[g] = partner.get(g, 0) + (1 if n.eingehend and not n.gelesen else 0)
        self.gespraeche.blockSignals(True)
        self.gespraeche.clear()
        for g, neu in partner.items():
            QListWidgetItem(g + (f"  ({neu})" if neu else ""), self.gespraeche)
        self.gespraeche.blockSignals(False)

    def _gespraech_waehlen(self, ruf: str) -> None:
        self._gespraech = ruf if "-" in ruf else f"{ruf}-0"
        self.ziel.setText(self._gespraech)
        self.ping_ziel.setText(self._gespraech)
        self._verlauf_zeigen()
        if self.station:
            for n in self.station.nachrichten:
                if n.eingehend and n.origin == self._gespraech and not n.gelesen:
                    self.station.gelesen(n)
            self._gespraeche_fuellen()

    def _verlauf_zeigen(self) -> None:
        doc = self.verlauf.document()
        teile = []
        if self.station and self._gespraech:
            for n in self.station.nachrichten:
                if self._gespraech not in (n.origin, n.destination):
                    continue
                zeit = n.zeit[11:16] if len(n.zeit) > 16 else ""
                if n.eingehend:
                    kopf = f"<b>{html.escape(n.origin)}</b> {zeit}"
                    stil = "background:#1e2a36; margin-right:60px"
                    haken = ""
                else:
                    kopf = f"<b>me</b> {zeit}"
                    stil = "background:#1f3a24; margin-left:60px"
                    haken = {"queued": "⏳", "transmitting": "⏳", "failed": "✗ (again at the next CQ)",
                             "transmitted": "<span style='color:#4fc3f7'>✓✓</span>" if n.gelesen else
                             "<span style='color:#9a9a9a'>✓✓</span>"}.get(n.status, "")
                anh = ""
                for a in n.attachments:
                    if a.get("type", "").startswith("image/"):
                        self._bilder += 1
                        name = f"bild{self._bilder}"
                        doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name),
                                        QImage.fromData(QByteArray(a["data"])))
                        anh += f"<br><img src='{name}' width='240'>"
                    else:
                        anh += f"<br>📎 {html.escape(a['name'])} ({len(a['data']) / 1024:.1f} kB)"
                teile.append(f"<div style='{stil}; padding:4px'>{kopf}<br>{html.escape(n.body)}{anh} "
                             f"<span style='float:right'>{haken}</span></div>")
        self.verlauf.setHtml("".join(teile) or "<i style='color:gray'>Choose a conversation or enter a callsign</i>")
        self.verlauf.verticalScrollBar().setValue(self.verlauf.verticalScrollBar().maximum())

    # --- Ablage ----------------------------------------------------------------------------------
    def _speichern(self) -> None:
        if not self.station:
            return
        liste = []
        for n in self.station.nachrichten:
            d = dict(n.__dict__)
            d["attachments"] = [{**a, "data": base64.b64encode(a["data"]).decode()} for a in n.attachments]
            liste.append(d)
        try:
            (pfade.config_dir() / DATEI).write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def _laden(self) -> None:
        from hamtoolbox.modi.freedata.station import Nachricht
        datei = pfade.config_dir() / DATEI
        if not datei.exists() or self.station.nachrichten:
            return
        try:
            for d in json.loads(datei.read_text(encoding="utf-8")):
                d["attachments"] = [{**a, "data": base64.b64decode(a["data"])} for a in d.get("attachments", [])]
                if "hamtoolbox" in d:                     # gespeichert vor der Umbenennung (bis 0.18)
                    d["hamtoolbox"] = d.pop("hamtoolbox")
                n = Nachricht(**d)
                if n.status == "transmitting":
                    n.status = "failed"
                self.station.nachrichten.append(n)
        except (ValueError, TypeError, KeyError):
            pass
