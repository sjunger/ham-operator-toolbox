"""Oberfläche: ein Fenster, angelehnt an WSJT-X."""


def formulare_ausrichten(wurzel) -> None:
    """Formulare links ausrichten und Eingabefelder mitwachsen lassen. Auf macOS setzt Qt QFormLayout sonst
    zentriert und mit fester Feldbreite – die Bedienung stünde schmal in der Mitte breiter Fenster."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFormLayout
    for f in wurzel.findChildren(QFormLayout):
        f.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
