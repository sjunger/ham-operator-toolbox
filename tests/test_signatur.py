"""Unterschrift der Updates: RSA und Ed25519 mit den Testwerten aus RFC 8032, OpenPGP gegen echtes gpg und feste Beispiele."""

import hashlib
import importlib.util
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from hamtoolbox.dienste import aktualisieren as a
from hamtoolbox.dienste import signatur as s

REPO = Path(__file__).resolve().parent.parent
NAME = "HAM-Operator-Toolbox-9.0.0-linux-x86_64.zip"
DATEN = f"{'a' * 64}  {NAME}\n".encode()

# RFC 8032, Abschnitt 7.1, TEST 1 bis 3: (öffentlicher Schlüssel, Nachricht, Unterschrift)
RFC8032 = [
    ("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe246"
     "55141438e7a100b"),
    ("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb0"
     "0d291612bb0c00"),
    ("fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc0"
     "27beceea1ec40a"),
]


@pytest.mark.parametrize("k, m, u", RFC8032)
def test_ed25519_testwerte(k, m, u):
    k, m, u = bytes.fromhex(k), bytes.fromhex(m), bytes.fromhex(u)
    assert s.ed25519_gueltig(k, m, u)
    assert not s.ed25519_gueltig(k, m + b"x", u)
    for i in (0, 31, 32, 63):
        assert not s.ed25519_gueltig(k, m, u[:i] + bytes([u[i] ^ 1]) + u[i + 1:])
    gross = (int.from_bytes(u[32:], "little") + s.L).to_bytes(32, "little")        # s ≥ L ist nicht erlaubt
    assert not s.ed25519_gueltig(k, m, u[:32] + gross)


@pytest.fixture(scope="module")
def gpg():
    """Zwei Wegwerfschlüssel in einem eigenen GPG-Ordner (nie im Schlüsselbund des Nutzers)."""
    if not shutil.which("gpg"):
        pytest.skip("gpg nicht installiert")
    with tempfile.TemporaryDirectory(prefix="hg", dir="/tmp" if Path("/tmp").is_dir() else None) as t:
        def lauf(*args, ein=None):
            return subprocess.run(["gpg", "--homedir", t, "--batch", "--pinentry-mode", "loopback", "--passphrase", "",
                                   *args], input=ein, capture_output=True, check=True, timeout=60).stdout
        try:
            for name, art in (("Projekt Test", "ed25519"), ("Fremder Test", "ed25519"), ("Projekt Rsa", "rsa4096"),
                              ("Kurzer Rsa", "rsa2048")):
                lauf("--quick-generate-key", name, art, "sign", "never")
        except (subprocess.SubprocessError, OSError) as exc:
            pytest.skip(f"gpg hier nicht benutzbar: {exc}")
        yield lauf
        subprocess.run(["gpgconf", "--homedir", t, "--kill", "all"], capture_output=True, check=False)


def _schluessel(gpg, name):
    return s.schluessel_lesen(gpg("--armor", "--export", name).decode())


def _unterschreiben(gpg, name, daten, *extra):
    return gpg("--armor", *extra, "--local-user", name, "--detach-sign", ein=daten).decode()


@pytest.mark.parametrize("name", ["Projekt Test", "Projekt Rsa"])
def test_unterschrift_von_gpg(gpg, name):
    eigener, fremder = _schluessel(gpg, name), _schluessel(gpg, "Fremder Test") + _schluessel(gpg, "Kurzer Rsa")
    assert len(eigener) == 1 and len(fremder) == 2
    assert eigener[0].fingerabdruck in gpg("--with-colons", "--list-keys", name).decode()
    for i in range(12):                                          # auch Werte mit führenden Nullen
        daten = DATEN + bytes([65 + i])
        u = _unterschreiben(gpg, name, daten, "--digest-algo", ("SHA256", "SHA512")[i % 2])
        assert s.pruefen(daten, u, fremder + eigener) == eigener[0]
        with pytest.raises(s.SignaturFehler):
            s.pruefen(daten + b" ", u, eigener)
        with pytest.raises(s.SignaturFehler):
            s.pruefen(daten, u, fremder)
    with pytest.raises(s.SignaturFehler):                        # Unterschrift anderer Art (Text statt Datei)
        s.pruefen(DATEN, _unterschreiben(gpg, name, DATEN, "--textmode"), eigener)


def test_zu_kurzer_rsa_schluessel_gilt_nicht(gpg):
    with pytest.raises(s.SignaturFehler):
        s.pruefen(DATEN, _unterschreiben(gpg, "Kurzer Rsa", DATEN), _schluessel(gpg, "Kurzer Rsa"))


def test_mitgelieferter_schluessel():
    k = s.projektschluessel()
    assert [x.fingerabdruck for x in k] == ["D1A965941B2C6561C142818380881365E265FC05"] and k[0].n.bit_length() == 4096


@pytest.mark.parametrize("text", ["", "quatsch", "-----BEGIN PGP SIGNATURE-----\n\n!!!\n-----END PGP SIGNATURE-----",
                                  "-----BEGIN PGP SIGNATURE-----\n\niA==\n-----END PGP SIGNATURE-----",
                                  "-----BEGIN PGP SIGNATURE-----\n\niAEE\n-----END PGP SIGNATURE-----"])
def test_kaputte_unterschrift(text):
    with pytest.raises(s.SignaturFehler):
        s.pruefen(DATEN, text, [s.Schluessel("x", bytes.fromhex(RFC8032[0][0]))])


def test_update_nur_mit_gueltiger_unterschrift(gpg, monkeypatch):
    eigener = _schluessel(gpg, "Projekt Test")
    gut, fremd = (_unterschreiben(gpg, n, DATEN).encode() for n in ("Projekt Test", "Fremder Test"))
    monkeypatch.setattr(a.signatur, "projektschluessel", lambda: eigener)
    netz = {"S": DATEN, "U": gut}
    monkeypatch.setattr(a, "_oeffnen", lambda url: io.BytesIO(netz[url]))

    def neu(summe="a" * 64, name=NAME, urls=("S", "U")):
        return a.Neu("9.0.0", "", a.Datei(name, "", 5, summe), *urls)
    a.unterschrift_pruefen(neu())
    with pytest.raises(a.UpdateFehler, match="not the one that was signed"):
        a.unterschrift_pruefen(neu(summe="b" * 64))
    with pytest.raises(a.UpdateFehler, match="not the one that was signed"):
        a.unterschrift_pruefen(neu(name="anders.zip"))
    with pytest.raises(a.UpdateFehler, match="not signed"):
        a.unterschrift_pruefen(neu(urls=("", "")))
    netz["U"] = fremd
    with pytest.raises(a.UpdateFehler, match="not valid"):
        a.unterschrift_pruefen(neu())


def test_ohne_unterschrift_wird_ein_release_nicht_angeboten():
    def release(v, *namen):
        return {"tag_name": v, "body": "", "assets": [
            {"name": n, "size": 5, "digest": "sha256:" + "a" * 64, "browser_download_url": f"{a.DOWNLOAD_PRAEFIX}{v}/{n}"}
            for n in (f"HAM-Operator-Toolbox-{v[1:]}-linux-x86_64.zip", *namen)]}
    rel = [release("v9.0.0"), release("v8.0.0", a.SUMMEN, a.UNTERSCHRIFT)]
    n = a.auswerten(rel, "0.19.0", ("linux", "x86_64"), signiert=True)
    assert n.version == "8.0.0" and n.summen_url.endswith(a.SUMMEN) and n.unterschrift_url.endswith(a.UNTERSCHRIFT)
    assert a.auswerten(rel, "0.19.0", ("linux", "x86_64"), signiert=False).version == "9.0.0"
    assert a.auswerten(rel[:1], "0.19.0", ("linux", "x86_64"), signiert=True) is None


def test_skript_unterschreibt_nur_passende_dateien():
    spec = importlib.util.spec_from_file_location("release_signieren", REPO / "tools" / "release_signieren.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    def datei(system, wer="github-actions[bot]"):
        return {"name": f"HAM-Operator-Toolbox-9.0.0-{system}.zip", "uploader": {"login": wer},
                "digest": "sha256:" + hashlib.sha256(system.encode()).hexdigest()}
    alle = [datei(x) for x in m.SYSTEME]
    summen = s.pruefsummen(m.summenliste({"assets": alle}, "9.0.0"))
    assert summen == {d["name"]: d["digest"][7:] for d in alle}
    for falsch in (alle[1:], [*alle[1:], datei(m.SYSTEME[0], "jemand")], [*alle, datei("amiga")]):
        with pytest.raises(ValueError):
            m.summenliste({"assets": falsch}, "9.0.0")
