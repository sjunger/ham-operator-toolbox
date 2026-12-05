"""HTTPS im Anwenderpaket: fehlen die Zertifikate am Bauort von OpenSSL, nimmt das Programm die des Systems."""

import ssl
from types import SimpleNamespace

from hamtoolbox import app


def _pfade(cafile, capath):
    return lambda: SimpleNamespace(cafile=cafile, capath=capath)


def test_systemzertifikate_wenn_bauort_fehlt(monkeypatch, tmp_path):
    buendel = tmp_path / "cert.pem"
    buendel.write_text("x")
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    monkeypatch.setattr(ssl, "get_default_verify_paths", _pfade("/gibt/es/nicht/cert.pem", "/gibt/es/nicht/certs"))
    monkeypatch.setattr(app, "SYSTEM_ZERTIFIKATE", ("/gibt/es/auch/nicht.pem", str(buendel)))
    app.zertifikate()
    import os
    assert os.environ["SSL_CERT_FILE"] == str(buendel)


def test_vorhandene_zertifikate_bleiben(monkeypatch, tmp_path):
    buendel = tmp_path / "cert.pem"
    buendel.write_text("x")
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    monkeypatch.setattr(ssl, "get_default_verify_paths", _pfade(str(buendel), None))
    app.zertifikate()
    import os
    assert "SSL_CERT_FILE" not in os.environ
