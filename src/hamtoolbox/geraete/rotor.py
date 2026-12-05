"""Rotorsteuerung über Hamlib `rotctld` (TCP, Standard-Port 4533): Richtung setzen („P az el“), lesen („p“),
anhalten („S“) und parken („K“).

Start z. B.: rotctld -m 202 -r /dev/cu.usbserial-… (macOS), -r /dev/ttyUSB0 (Linux), -r COM3 (Windows);
Modellnummer laut `rotctl -l`.
"""

from __future__ import annotations

import socket
import sys

#: Beispiel für den seriellen Port des Rotors je Betriebssystem (Hinweis in den Einstellungen)
BEISPIELPORT = {"darwin": "/dev/cu.usbserial-…", "win32": "COM3"}


def beispielport(plattform: str = sys.platform) -> str:
    return BEISPIELPORT.get(plattform, "/dev/ttyUSB0")


class RotorFehler(OSError):
    pass


class Rotor:
    def __init__(self, host: str = "127.0.0.1", port: int = 4533, zeitlimit_s: float = 3.0):
        self.host, self.port, self.zeitlimit_s = host, port, zeitlimit_s

    def _befehl(self, text: str) -> str:
        try:
            with socket.create_connection((self.host, self.port), timeout=self.zeitlimit_s) as s:
                s.sendall((text + "\n").encode("ascii"))
                antwort = b""
                while not antwort.endswith(b"\n") or (text.startswith("p") and antwort.count(b"\n") < 2):
                    teil = s.recv(256)
                    if not teil:
                        break
                    antwort += teil
        except OSError as exc:
            raise RotorFehler(f"rotctld {self.host}:{self.port} not reachable ({exc})") from exc
        return antwort.decode("ascii", "replace")

    def setze(self, az: float, el: float = 0.0) -> None:
        a = self._befehl(f"P {az % 360:.1f} {el:.1f}")
        if "RPRT" in a and "RPRT 0" not in a:
            raise RotorFehler(f"rotctld reports an error: {a.strip()}")

    def _pruefen(self, a: str) -> None:
        if "RPRT" in a and "RPRT 0" not in a:
            raise RotorFehler(f"rotctld reports an error: {a.strip()}")

    def stopp(self) -> None:
        self._pruefen(self._befehl("S"))

    def parken(self) -> None:
        self._pruefen(self._befehl("K"))

    def lese(self) -> tuple[float, float]:
        zeilen = [z for z in self._befehl("p").splitlines() if z.strip()]
        try:
            return float(zeilen[0]), float(zeilen[1])
        except (IndexError, ValueError) as exc:
            raise RotorFehler(f"unerwartete Antwort: {zeilen}") from exc
