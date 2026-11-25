"""Halbduplex an einem Gerät: Empfang pausiert während des Sendens und läuft danach auf derselben Mitte weiter."""

from hamtoolbox.empfang import Empfang
from hamtoolbox.geraete.halbduplex import Halbduplex


class Geraet:
    def __init__(self):
        self.log = []
        self.rx = self.tx = False
        self.frequenz = None

    def starte_empfang(self, mitte, rate, rueckruf):
        assert not self.tx, "Empfang während des Sendens"
        self.rx, self.frequenz = True, mitte
        self.log.append(("rx", mitte, rate))

    def stoppe_empfang(self):
        self.rx = False
        self.log.append("rx-stopp")

    def starte_senden(self, mitte, rate, quelle, beim_ende=None, belegt_hz=None, kabeltest=False):
        assert not self.rx, "Senden während des Empfangs"
        self.tx = True
        self.log.append(("tx", mitte))

    def stoppe_senden(self):
        if self.tx:
            self.log.append("tx-stopp")
        self.tx = False

    def setze_frequenz(self, mitte):
        assert not self.tx
        self.frequenz = mitte
        self.log.append(("frequenz", mitte))

    def setze_verstaerkung(self, werte):
        self.log.append(("verstaerkung", werte))

    @property
    def sendet(self):
        return self.tx

    def schliessen(self):
        self.log.append("zu")


def _empfang():
    e = Empfang()
    g = Geraet()
    e.geraet, e.art, e.mitte_hz, e.rate = g, "hackrf", 14_000_000.0, 2_000_000.0
    g.starte_empfang(e.mitte_hz, e.rate, e._block)
    g.log.clear()
    return e, g


def test_senden_pausiert_und_setzt_fort():
    e, g = _empfang()
    h = Halbduplex(e)
    h.starte_senden(14_100_000.0, 2e6, lambda n: None)
    assert e.pausiert and g.tx and not g.rx
    e.setze_dial(14_075_000.0)                    # während des Sendens nicht umstimmen …
    assert not any(isinstance(x, tuple) and x[0] == "frequenz" for x in g.log)
    h.stoppe_senden()
    assert not e.pausiert and g.rx and not g.tx
    assert g.log[0] == "rx-stopp" and g.log[1] == ("tx", 14_100_000.0) and g.log[2] == "tx-stopp"
    assert g.log[3][0] == "rx" and g.log[3][1] == e.mitte_hz       # … fortsetzen nimmt die neue Mitte
    h.setze_verstaerkung({"txvga": 10})          # weitergereicht ans Gerät
    assert g.log[-1] == ("verstaerkung", {"txvga": 10}) and h.umschaltungen == 1
    h.stoppe_senden()                             # doppelt: nichts weiter
    assert g.rx and h.umschaltungen == 1


def test_fehler_beim_senden_setzt_empfang_fort():
    e, g = _empfang()

    def kaputt(*a, **k):
        raise RuntimeError("Sendefehler")
    g.starte_senden = kaputt
    h = Halbduplex(e)
    try:
        h.starte_senden(14_100_000.0, 2e6, lambda n: None)
    except RuntimeError:
        pass
    assert g.rx and not e.pausiert


def test_empfang_beenden_mitten_im_senden():
    e, g = _empfang()
    h = Halbduplex(e)
    h.starte_senden(14_100_000.0, 2e6, lambda n: None)
    e.stoppe()
    assert not g.tx and g.log[-1] == "zu" and not e.pausiert and e.geraet is None


def test_hauptfenster_nimmt_dasselbe_geraet_halbduplex():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.geraete.basis import TxSenke
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    TxSenke.register(Geraet)
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    emp, g = _empfang()
    f.empfang = emp
    f.kopf.sender.currentData = lambda: "hackrf:123"
    f.kopf.empfaenger.currentData = lambda: "hackrf:123"
    tx = f._sendegeraet()
    assert tx is not None and isinstance(tx[0], Halbduplex) and tx[0].geraet is g and tx[1] == "hackrf"
    assert f._sendegeraet()[0] is tx[0]                   # dieselbe Hülle beim nächsten Mal
    tx[0].starte_senden(14_100_000.0, 2e6, lambda n: None)
    tx[0].stoppe_senden()
    assert g.rx and not emp.pausiert
    f.empfang = Empfang()
    f.close()


def test_strenge_umschaltung_schliesst_das_geraet():
    e, g = _empfang()
    g.umschalten = lambda: g.log.append("umschalten")
    h = Halbduplex(e)
    h.starte_senden(14_100_000.0, 2e6, lambda n: None)
    h.stoppe_senden()
    reihenfolge = [x if isinstance(x, str) else x[0] for x in g.log]
    assert reihenfolge == ["rx-stopp", "umschalten", "tx", "tx-stopp", "umschalten", "rx"]
