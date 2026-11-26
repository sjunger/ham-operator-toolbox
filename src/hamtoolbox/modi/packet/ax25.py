"""AX.25-UI-Rahmen und HDLC-Bitstrom (Flags 0x7E, Bitstopfen, NRZI, FCS CRC-16/X.25).

Adressfeld: Ziel, Quelle, bis zu 8 Digipeater; je 6 Zeichen (ASCII << 1, mit Leerzeichen aufgefüllt) und ein
SSID-Byte 0b CRR SSSS E (C: Kommando-/H-Bit, RR = 11, E: letzte Adresse). UI-Rahmen: Steuerbyte 0x03, PID 0xF0.
Bytes gehen mit dem niederwertigsten Bit zuerst auf die Leitung, die FCS ebenso (niederwertiges Byte zuerst).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

FLAG = 0x7E
UI, PID_KEIN_L3 = 0x03, 0xF0


def fcs(daten: bytes) -> int:
    """CRC-16/X.25 (Polynom 0x1021 gespiegelt 0x8408, Start 0xFFFF, Ende invertiert)."""
    crc = 0xFFFF
    for b in daten:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


@dataclass(frozen=True)
class Adresse:
    ruf: str
    ssid: int = 0
    h: bool = False                # Digipeater: schon wiederholt („*“)

    @staticmethod
    def aus_text(text: str) -> "Adresse":
        t = text.strip().upper()
        h = t.endswith("*")
        t = t.rstrip("*")
        ruf, _, ssid = t.partition("-")
        if not ruf or len(ruf) > 6 or not ruf.isalnum():
            raise ValueError(f"Ungültiges Rufzeichen „{text}“")
        n = int(ssid) if ssid else 0
        if not 0 <= n <= 15:
            raise ValueError(f"SSID außerhalb 0–15: „{text}“")
        return Adresse(ruf, n, h)

    def __str__(self) -> str:
        return self.ruf + (f"-{self.ssid}" if self.ssid else "") + ("*" if self.h else "")

    def kodieren(self, letzte: bool, c_bit: bool) -> bytes:
        zeichen = bytes((ord(c) << 1) for c in self.ruf.ljust(6))
        s = 0x60 | (self.ssid << 1) | (0x80 if c_bit else 0) | (1 if letzte else 0)
        return zeichen + bytes([s])


@dataclass
class Rahmen:
    ziel: Adresse
    quelle: Adresse
    pfad: list[Adresse] = field(default_factory=list)
    info: bytes = b""
    steuer: int = UI
    pid: int | None = PID_KEIN_L3
    befehl: bool = True            # AX.25 2.0: Kommando (C-Bit im Ziel) oder Antwort (C-Bit in der Quelle)

    def bytes_ohne_fcs(self) -> bytes:
        adr = [self.ziel, self.quelle, *self.pfad]
        teile = []
        for i, a in enumerate(adr):
            # Kommando: C-Bit im Ziel; Antwort: C-Bit in der Quelle; Digipeater: H-Bit
            c = ((i == 0) == self.befehl) if i < 2 else a.h
            teile.append(a.kodieren(i == len(adr) - 1, c))
        kopf = b"".join(teile) + bytes([self.steuer]) + (bytes([self.pid]) if self.pid is not None else b"")
        return kopf + self.info

    def kodieren(self) -> bytes:
        d = self.bytes_ohne_fcs()
        c = fcs(d)
        return d + bytes([c & 0xFF, c >> 8])

    def text(self) -> str:
        """Monitor-Darstellung wie TNC2: QUELLE>ZIEL,PFAD:INFO."""
        pfad = "".join("," + str(a) for a in self.pfad)
        info = self.info.decode("latin-1").replace("\r", "⏎").replace("\n", "⏎")
        return f"{self.quelle}>{self.ziel}{pfad}:{info}"


def rahmen_lesen(d: bytes) -> Rahmen | None:
    """Bytes eines Rahmens samt FCS → Rahmen (None bei falscher FCS oder Form)."""
    if len(d) < 17 or fcs(d[:-2]) != (d[-2] | (d[-1] << 8)):
        return None
    adr, i, c_bits = [], 0, []
    while True:
        if i + 7 > len(d) - 2:
            return None
        roh = d[i:i + 7]
        ruf = "".join(chr(b >> 1) for b in roh[:6]).strip()
        s = roh[6]
        c_bits.append(bool(s & 0x80))
        adr.append(Adresse(ruf, (s >> 1) & 0x0F, bool(s & 0x80) if len(adr) >= 2 else False))
        i += 7
        if s & 1:
            break
        if len(adr) > 10:
            return None
    if len(adr) < 2 or i >= len(d) - 2:
        return None
    steuer = d[i]
    i += 1
    pid = None
    if steuer & 0x01 == 0 or steuer & 0xEF == 0x03:      # I- oder UI-Rahmen tragen eine PID
        if i >= len(d) - 2:
            return None
        pid = d[i]
        i += 1
    befehl = c_bits[0] or not c_bits[1]                   # 1.x-Stationen setzen beide gleich: als Kommando
    return Rahmen(adr[0], adr[1], adr[2:], bytes(d[i:-2]), steuer, pid, befehl)


def ui_rahmen(quelle: str, ziel: str, pfad: str, info: str | bytes) -> Rahmen:
    """UI-Rahmen aus Texten, z. B. ui_rahmen("DO6SJR-7", "APZHOT", "WIDE1-1,WIDE2-1", "!5113.00N/00648.00E-")."""
    p = [Adresse.aus_text(t) for t in pfad.split(",") if t.strip()]
    if len(p) > 8:
        raise ValueError("Höchstens 8 Digipeater")
    daten = info.encode("latin-1", errors="replace") if isinstance(info, str) else info
    if len(daten) > 256:
        raise ValueError("Info höchstens 256 Bytes")
    return Rahmen(Adresse.aus_text(ziel), Adresse.aus_text(quelle), p, daten)


# --- HDLC-Bitstrom -------------------------------------------------------------------------------
def _bits_lsb(daten: bytes) -> list[int]:
    return [(b >> k) & 1 for b in daten for k in range(8)]


def hdlc_bits(rahmen: list[bytes], vorlauf_flags: int = 45, nachlauf_flags: int = 3) -> np.ndarray:
    """Rahmen (je mit FCS) → Bits vor NRZI: Flags, gestopfte Rahmen (Flag zwischen den Rahmen), Flags."""
    flag = _bits_lsb(bytes([FLAG]))
    bits: list[int] = flag * vorlauf_flags
    for i, r in enumerate(rahmen):
        einsen = 0
        for b in _bits_lsb(r):
            bits.append(b)
            if b:
                einsen += 1
                if einsen == 5:
                    bits.append(0)
                    einsen = 0
            else:
                einsen = 0
        bits += flag * (1 if i < len(rahmen) - 1 else nachlauf_flags)
    return np.array(bits, np.uint8)


def nrzi(bits: np.ndarray, zustand: int = 1) -> np.ndarray:
    """NRZI: 0 = Wechsel, 1 = bleibt. Liefert die Pegel (1 = Mark, 0 = Space)."""
    wechsel = (bits == 0).astype(np.int64)
    return ((zustand + np.cumsum(wechsel)) % 2 == 1).astype(np.uint8) if zustand == 1 else \
        ((np.cumsum(wechsel)) % 2 == 1).astype(np.uint8)


class Deframer:
    """Empfang: entschiedene Pegel (Mark/Space je Bit) → NRZI-Dekodierung → Rahmen mit gültiger FCS."""

    def __init__(self, melden):
        self.melden = melden
        self._vorher = 1
        self._schieber = 0
        self._einsen = 0
        self._bits: list[int] = []
        self._im_rahmen = False

    def pegel(self, p: int) -> None:
        b = 1 if p == self._vorher else 0
        self._vorher = p
        self._schieber = ((self._schieber << 1) | b) & 0xFF
        # Flag 01111110 (zeitlich: 0, sechs Einsen, 0); im Schieber neuestes Bit rechts
        if self._schieber == 0b01111110:
            if self._im_rahmen and len(self._bits) >= 8 * 17 + 7:
                n = (len(self._bits) - 7) // 8 * 8                # die ersten 7 Flagbits gehören nicht dazu
                daten = bytes(int("".join(map(str, self._bits[i:i + 8][::-1])), 2) for i in range(0, n, 8))
                r = rahmen_lesen(daten)
                if r is not None:
                    self.melden(r)
            self._bits = []
            self._einsen = 0
            self._im_rahmen = True
            return
        if not self._im_rahmen:
            return
        if b:
            self._einsen += 1
            if self._einsen > 6:                     # Abbruch (sieben Einsen)
                self._im_rahmen = False
                self._bits = []
                return
            self._bits.append(1)
        else:
            if self._einsen == 5:                    # gestopfte 0 verwerfen
                self._einsen = 0
                return
            self._einsen = 0
            self._bits.append(0)
        if len(self._bits) > 8 * 400:
            self._im_rahmen = False
            self._bits = []
