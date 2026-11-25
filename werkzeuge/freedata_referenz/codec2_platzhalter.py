# Platzhalter: Modusliste wie FreeDATA, Rahmenlängen aus HAM Operator Toolbox (libcodec2 aus vendor/)
from hamtoolbox.modi.freedata.c2modi import FREEDV_MODE
from hamtoolbox.modi.freedata import modem
def get_bytes_per_frame(mode): return modem.bytes_je_rahmen(FREEDV_MODE(mode))
def freedv_get_mode_value_by_name(m): return FREEDV_MODE[m.lower()].value
def open_instance(v): return v
class _Api:
    def freedv_get_bits_per_modem_frame(self, v): return modem.bytes_je_rahmen(FREEDV_MODE(v)) * 8
api = _Api()
