"""Gemeinsame Gerätewahl der Messskripte: HackRF, ESP32 oder CAT-Transceiver (cat:NAME mit --cat „schlüssel=wert,…“).

    ap = argparse.ArgumentParser(); geraetewahl.optionen(ap)
    rx, art_rx = geraetewahl.empfaenger(a)          # mit --lna/--vga bzw. den CAT-Einstellungen
    tx, art_tx = geraetewahl.sender(a, txvga)
    rate, abstand = geraetewahl.abstimmung(art_rx)
    rate_tx, ablage, durchlass = geraetewahl.sendeparameter(art_tx)
"""

from __future__ import annotations

from hamtoolbox import geraete
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.modi import sender as sendemodul


def optionen(ap) -> None:
    ap.add_argument("--cat", default="", help="Einstellungen des CAT-Transceivers (cat:NAME): schluessel=wert,…")


def cat_einstellungen(a) -> dict:
    from hamtoolbox.ui.einstellungen_dialog import verstaerkung_aus
    return verstaerkung_aus(getattr(a, "cat", "") or "")


def art(kennung: str) -> str:
    return kennung.split(":", 1)[0]


def empfaenger(a, kennung: str | None = None):
    k = kennung or a.rx
    v = cat_einstellungen(a) if art(k) == "cat" else {"lna": a.lna, "vga": a.vga}
    return geraete.erzeuge(k, getattr(a, "rx_ppm", 0.0), v), art(k)


def sender(a, txvga: int | None = None, kennung: str | None = None):
    k = kennung or a.tx
    v = cat_einstellungen(a) if art(k) == "cat" else {"txvga": a.txvga if txvga is None else txvga}
    return geraete.erzeuge(k, getattr(a, "tx_ppm", 0.0), v), art(k)


def abstimmung(art_rx: str) -> tuple[float, float]:
    return ABSTIMMUNG[art_rx]


def sendeparameter(art_tx: str) -> tuple[float, float, float]:
    """(Abtastrate, Ablage Signal → Mitte, Durchlass) des Sendegeräts."""
    return (sendemodul.RATE_SENDEN.get(art_tx, 2_000_000.0), sendemodul.ABLAGE_HZ.get(art_tx, -100_000.0),
            sendemodul.DURCHLASS_HZ.get(art_tx, 1_750_000.0))


def verzug_s(a, art_tx: str) -> float:
    """Sendeverzug für Aussendungen mit Zeitraster (CAT: tx_verzug_ms aus --cat, sonst 0)."""
    if art_tx != "cat":
        return 0.0
    from hamtoolbox.geraete.cat import VORGABE
    return float(cat_einstellungen(a).get("tx_verzug_ms", VORGABE["tx_verzug_ms"])) / 1000.0
