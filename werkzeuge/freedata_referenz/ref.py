import json, random, sys
sys.path[:0] = ["stubs", "."]
from freedata_server import helpers, data_frame_factory
from freedata_server.codec2 import FREEDV_MODE
class Ctx:
    class config_manager:
        config = {"STATION": {"mycall": "DO6SJR", "myssid": 7, "mygrid": "JO31JF"}}
f = data_frame_factory.DataFrameFactory(Ctx)
out = {}
out["ping"] = f.build_ping("DL1ABC-0").hex()
out["ping_ack"] = f.build_ping_ack("DL1ABC-0", 5.3).hex()
out["cq"] = f.build_cq().hex()
out["qrv"] = f.build_qrv(-7.2).hex()
out["beacon"] = f.build_beacon(True).hex()
out["arq_open"] = f.build_arq_session_open("DL1ABC-0", 42, 2438, 1).hex()
out["arq_open_ack"] = f.build_arq_session_open_ack(42, "DL1ABC-0", 1, 3.0, flag_abort=False).hex()
out["arq_info"] = f.build_arq_session_info(42, 12345, helpers.get_crc_32(b"Hallo Welt"), 1.0, 20).hex()
out["arq_info_ack"] = f.build_arq_session_info_ack(42, 512, 2.0, 2, 1, flag_final=False, flag_abort=False).hex()
out["arq_burst"] = f.build_arq_burst_frame(FREEDV_MODE.datac4, 42, 100, b"Testdaten fuer FreeDATA", 0).hex()
out["arq_burst_ack"] = f.build_arq_burst_ack(42, 1, flag_final=True, flag_checksum=True).hex()
out["arq_stop"] = f.build_arq_stop(42).hex()
out["crc24"] = helpers.get_crc_24("DL1ABC-0").hex()
out["crc32"] = helpers.get_crc_32(b"Hallo Welt").hex()
out["call"] = helpers.callsign_to_bytes("DO6SJR-7").hex()
out["call_rueck"] = helpers.bytes_to_callsign(bytes.fromhex(out["call"])).decode()
out["grid"] = helpers.encode_grid("JO31JF").hex()
out["grid_rueck"] = helpers.decode_grid(bytes.fromhex(out["grid"]))
out["myfullcall"] = f.myfullcall
out["mygrid"] = f.mygrid
for k in ("arq_open", "arq_info_ack", "beacon", "ping_ack"):
    out["zerlegt_" + k] = {a: (b if not isinstance(b, (bytes, bytearray)) else b.hex())
                           for a, b in f.deconstruct(bytes.fromhex(out[k]) + b"\x00\x00").items()}
out["zerlegt_burst_ack"] = f.deconstruct(bytes.fromhex(out["arq_burst_ack"]) + b"\x00\x00", mode_name="SIGNALLING_ACK")
print(json.dumps(out, indent=1))
