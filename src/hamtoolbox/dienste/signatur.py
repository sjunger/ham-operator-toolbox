"""GPG-Unterschrift eines Release prüfen, ohne dass GPG installiert ist.

Unterschrieben wird die Datei SHA256SUMS (Prüfsummen aller Pakete) mit dem Schlüssel des Projekts
(tools/release_signieren.py). Der geheime Schlüssel liegt nur beim Herausgeber, der öffentliche in
data/release-key.asc; die Datei darf mehrere Schlüssel enthalten (Wechsel), jeder davon gilt.

Nur das Nötige aus OpenPGP (RFC 4880/9580): abgetrennte Unterschrift, Version 4, Typ „Datei“, RSA ab 3072 Bit
oder Ed25519 – so, wie GnuPG sie schreibt. Alles andere gilt als ungültig, auch Unterschriften von Unterschlüsseln.
Ablaufdaten prüft nur gpg selbst. Ed25519 nach RFC 8032, RSA nach RFC 8017 (PKCS #1 v1.5); beim Prüfen gibt es nichts Geheimes, deshalb
genügt einfaches Python.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from dataclasses import dataclass
from importlib import resources

OID_ED25519 = bytes.fromhex("2b06010401da470f01")
HASHES = {8: hashlib.sha256, 9: hashlib.sha384, 10: hashlib.sha512}
#: ASN.1-Vorspann der Prüfsumme in einer RSA-Unterschrift (RFC 8017, 9.2)
DIGESTINFO = {8: bytes.fromhex("3031300d060960864801650304020105000420"),
              9: bytes.fromhex("3041300d060960864801650304020205000430"),
              10: bytes.fromhex("3051300d060960864801650304020305000440")}
RSA, EDDSA = 1, 22
RSA_MINDESTENS_BIT = 3072


class SignaturFehler(Exception):
    pass


# --- Ed25519 (RFC 8032) --------------------------------------------------------------------------------------------
P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, P - 2, P) % P
WURZEL = pow(2, (P - 1) // 4, P)


def _plus(a, b):
    x, y = (a[1] - a[0]) * (b[1] - b[0]) % P, (a[1] + a[0]) * (b[1] + b[0]) % P
    c, d = 2 * a[3] * b[3] * D % P, 2 * a[2] * b[2] % P
    e, f, g, h = y - x, d - c, d + c, y + x
    return e * f % P, g * h % P, f * g % P, e * h % P


def _mal(s: int, p):
    q = (0, 1, 1, 0)
    while s:
        if s & 1:
            q = _plus(q, p)
        p = _plus(p, p)
        s >>= 1
    return q


def _punkt(b: bytes):
    """32 Byte → Punkt, None = keiner."""
    y = int.from_bytes(b, "little")
    vorzeichen, y = y >> 255, y & (1 << 255) - 1
    if y >= P:
        return None
    x2 = (y * y - 1) * pow(D * y * y + 1, P - 2, P) % P
    x = pow(x2, (P + 3) // 8, P)
    if (x * x - x2) % P:
        x = x * WURZEL % P
    if (x * x - x2) % P or (x == 0 and vorzeichen):
        return None
    if x & 1 != vorzeichen:
        x = P - x
    return x, y, 1, x * y % P


BASIS = _punkt((4 * pow(5, P - 2, P) % P).to_bytes(32, "little"))


def ed25519_gueltig(schluessel: bytes, nachricht: bytes, unterschrift: bytes) -> bool:
    if len(schluessel) != 32 or len(unterschrift) != 64:
        return False
    a, r = _punkt(schluessel), _punkt(unterschrift[:32])
    s = int.from_bytes(unterschrift[32:], "little")
    if a is None or r is None or s >= L:
        return False
    h = int.from_bytes(hashlib.sha512(unterschrift[:32] + schluessel + nachricht).digest(), "little") % L
    links, rechts = _mal(s, BASIS), _plus(r, _mal(h, a))
    return not ((links[0] * rechts[2] - rechts[0] * links[2]) % P or (links[1] * rechts[2] - rechts[1] * links[2]) % P)


def rsa_gueltig(n: int, e: int, hashart: int, pruefsumme: bytes, unterschrift: bytes) -> bool:
    """Der ganze erwartete Block wird verglichen, nicht nur sein Ende."""
    laenge, info = (n.bit_length() + 7) // 8, DIGESTINFO[hashart] + pruefsumme
    s = int.from_bytes(unterschrift, "big")
    if n.bit_length() < RSA_MINDESTENS_BIT or e < 3 or not 0 < s < n:
        return False
    return pow(s, e, n).to_bytes(laenge, "big") == b"\0\1" + b"\xff" * (laenge - len(info) - 3) + b"\0" + info


# --- OpenPGP -------------------------------------------------------------------------------------------------------
def _entpacken(text: str, art: str) -> bytes:
    """Textform („-----BEGIN PGP …“) → Bytes."""
    m = re.search(rf"-----BEGIN PGP {art}-----\n(.*?)\n-----END PGP {art}-----", text.replace("\r\n", "\n"), re.S)
    if not m:
        raise SignaturFehler(f"no PGP {art.lower()} found")
    inhalt = m[1].split("\n\n", 1)[-1] if "\n\n" in "\n" + m[1] else m[1]
    zeilen = [z.strip() for z in inhalt.split("\n") if z.strip() and not z.startswith("=")]
    try:
        return base64.b64decode("".join(zeilen), validate=True)
    except binascii.Error as exc:
        raise SignaturFehler("damaged PGP data") from exc


def _pakete(d: bytes):
    """(Art, Inhalt) der OpenPGP-Pakete."""
    i = 0
    while i < len(d):
        kopf = d[i]
        i += 1
        if not kopf & 0x80:
            raise SignaturFehler("damaged PGP data")
        if kopf & 0x40:                                                 # neues Format
            art, n = kopf & 0x3f, d[i]
            i += 1
            if 192 <= n < 224:
                n = (n - 192 << 8) + d[i] + 192
                i += 1
            elif n == 255:
                n = int.from_bytes(d[i:i + 4], "big")
                i += 4
            elif n >= 224:
                raise SignaturFehler("unsupported PGP data")
        else:
            art, breite = kopf >> 2 & 0x0f, kopf & 3
            if breite == 3:
                raise SignaturFehler("unsupported PGP data")
            breite = 1 << breite
            n = int.from_bytes(d[i:i + breite], "big")
            i += breite
        if i + n > len(d):
            raise SignaturFehler("damaged PGP data")
        yield art, d[i:i + n]
        i += n


def _mpi(d: bytes, i: int) -> tuple[bytes, int]:
    n = (int.from_bytes(d[i:i + 2], "big") + 7) // 8
    if i + 2 + n > len(d):
        raise SignaturFehler("damaged PGP data")
    return d[i + 2:i + 2 + n], i + 2 + n


@dataclass(frozen=True)
class Schluessel:
    fingerabdruck: str                # 40 Hexziffern wie bei gpg
    ed25519: bytes = b""              # 32 Byte, leer bei RSA
    n: int = 0                        # RSA
    e: int = 0


def schluessel_lesen(text: str) -> list[Schluessel]:
    """Hauptschlüssel (RSA oder Ed25519) aus einer oder mehreren Textformen."""
    liste = []
    for block in re.findall(r"-----BEGIN PGP PUBLIC KEY BLOCK-----.*?-----END PGP PUBLIC KEY BLOCK-----", text, re.S):
        for art, p in _pakete(_entpacken(block, "PUBLIC KEY BLOCK")):
            if art != 6 or p[0] != 4:
                continue
            finger = hashlib.sha1(b"\x99" + len(p).to_bytes(2, "big") + p, usedforsecurity=False).hexdigest().upper()
            if p[5] == RSA:
                n, i = _mpi(p, 6)
                e, _ = _mpi(p, i)
                liste.append(Schluessel(finger, n=int.from_bytes(n, "big"), e=int.from_bytes(e, "big")))
            elif p[5] == EDDSA and p[7:7 + p[6]] == OID_ED25519:
                punkt, _ = _mpi(p, 7 + p[6])
                if len(punkt) == 33 and punkt[0] == 0x40:
                    liste.append(Schluessel(finger, ed25519=punkt[1:]))
    return liste


def projektschluessel() -> list[Schluessel]:
    """Mitgelieferte Schlüssel; leer, solange es noch keinen gibt."""
    datei = resources.files("hamtoolbox") / "data" / "release-key.asc"
    return schluessel_lesen(datei.read_text(encoding="ascii")) if datei.is_file() else []


def pruefen(daten: bytes, unterschrift: str, schluessel: list[Schluessel]) -> Schluessel:
    """Schlüssel, der `daten` unterschrieben hat; SignaturFehler, wenn keiner der erlaubten es war."""
    try:
        for art, p in _pakete(_entpacken(unterschrift, "SIGNATURE")):
            if art != 2 or p[0] != 4 or p[1] != 0x00 or p[2] not in (RSA, EDDSA) or p[3] not in HASHES:
                continue
            ende = 6 + int.from_bytes(p[4:6], "big")
            i = ende + 2 + int.from_bytes(p[ende:ende + 2], "big") + 2     # unsignierte Angaben, 2 Byte Kurzprüfung
            r, i = _mpi(p, i)
            h = HASHES[p[3]](daten + p[:ende] + b"\x04\xff" + ende.to_bytes(4, "big")).digest()
            if p[2] == RSA:
                gueltig = [k for k in schluessel if k.n and rsa_gueltig(k.n, k.e, p[3], h, r)]
            else:
                s, i = _mpi(p, i)
                u = r.rjust(32, b"\0") + s.rjust(32, b"\0")
                gueltig = [k for k in schluessel if k.ed25519 and ed25519_gueltig(k.ed25519, h, u)]
            if gueltig:
                return gueltig[0]
    except IndexError as exc:
        raise SignaturFehler("damaged PGP data") from exc
    raise SignaturFehler("the signature does not match the key of the project")


def pruefsummen(daten: bytes) -> dict[str, str]:
    """SHA256SUMS → {Dateiname: Prüfsumme}."""
    try:
        zeilen = daten.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise SignaturFehler("damaged checksum file") from exc
    return {m[2]: m[1] for z in zeilen if (m := re.fullmatch(r"([0-9a-f]{64}) [ *](\S+)", z))}
