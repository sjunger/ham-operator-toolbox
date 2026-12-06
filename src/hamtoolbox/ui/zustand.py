"""Bedienelemente über einen Neustart retten: Wert lesen und wieder setzen (Schalter, Listen, Zahlen, Regler).

Gemerkt werden nur Vorlieben. Was von selbst senden würde (Enable TX, Baken, automatische Antworten) oder
den Rotor bewegt, bleibt beim Start bewusst aus und gehört nicht in die Liste des Hauptfensters.
"""
from __future__ import annotations

import logging

from PySide6.QtWidgets import QAbstractButton, QAbstractSlider, QAbstractSpinBox, QComboBox, QRadioButton

log = logging.getLogger(__name__)


def wert(w) -> object:
    if isinstance(w, QComboBox):
        return w.currentText()
    if isinstance(w, QAbstractButton):
        return w.isChecked()
    if isinstance(w, (QAbstractSlider, QAbstractSpinBox)):
        return w.value()
    raise TypeError(type(w).__name__)


def setze(w, v) -> None:
    if isinstance(w, QComboBox):
        i = w.findText(str(v))
        if i >= 0:
            w.setCurrentIndex(i)
    elif isinstance(w, QRadioButton):
        if v:                         # die Gruppe schaltet die anderen selbst ab
            w.setChecked(True)
    elif isinstance(w, QAbstractButton):
        w.setChecked(bool(v))
    elif isinstance(w, (QAbstractSlider, QAbstractSpinBox)):
        w.setValue(type(w.value())(v))


def merken(elemente: dict, ziel: dict) -> None:
    for name, w in elemente.items():
        try:
            ziel[name] = wert(w)
        except (TypeError, RuntimeError):
            log.exception("Control %s could not be stored", name)


def herstellen(elemente: dict, quelle: dict) -> None:
    for name, w in elemente.items():
        if name in quelle:
            try:
                setze(w, quelle[name])
            except (TypeError, ValueError, RuntimeError):
                log.exception("Control %s could not be restored", name)
