"""Standardnachrichten Tx1 … Tx6 wie bei WSJT-X (FT8/FT4)."""

from __future__ import annotations


def standard(eigen: str, locator: str, gegen: str = "", rapport: int = -10) -> list[str]:
    """Tx1–Tx6. Ohne Gegenstation steht dort „<DX>“ als Platzhalter."""
    eigen = eigen.strip().upper() or "<CALL>"
    loc4 = locator.strip()[:4].upper() if len(locator.strip()) >= 4 else ""
    dx = gegen.strip().upper() or "<DX>"
    r = f"{rapport:+03d}"
    return [
        f"{dx} {eigen} {loc4}".strip(),
        f"{dx} {eigen} {r}",
        f"{dx} {eigen} R{r}",
        f"{dx} {eigen} RR73",
        f"{dx} {eigen} 73",
        f"CQ {eigen} {loc4}".strip(),
    ]


def lq8(eigen: str, locator: str, gegen: str = "", rapport: int = -10) -> list[str]:
    """LQ8: QSO mit vier Aussendungen – CQ (Tx6), Anruf mit Locator und Rapport (Tx1), R+Rapport (Tx3), 73 (Tx5).
    Tx2 und Tx4 gibt es nicht (leer). Rapport nur −26 … +5 dB."""
    from hamtoolbox.modi.lq8 import RAPPORT
    t = standard(eigen, locator, gegen, max(RAPPORT[0], min(RAPPORT[1], rapport)))
    return [f"{t[0]} {t[1].split()[-1]}", "", t[2], "", t[4], t[5]]


def contest(art: str, eigen: str, locator: str, gegen: str = "", rapport: int = -10, nummer: int = 1,
            rs: int = 59) -> list[str]:
    """Tx1–Tx6 im Contest-Betrieb wie WSJT-X.

    * „eu_vhf“ (EU VHF Contest, 77-Bit-Typ 5): Tx2/Tx3 mit Rufzeichen-Hashes, RS + laufende Nummer (4 Stellen) und
      6-stelligem Locator: „<DX> <EIGEN> 590012 JO31JF“ / „<DX> <EIGEN> R 590012 JO31JF“; CQ TEST.
    * „ww_digi“ (WW Digi u. ä.): Austausch ist der 4-stellige Locator: „DX EIGEN JO31“ / „DX EIGEN R JO31“; CQ WW.
    Sonst die Standardnachrichten."""
    if art not in ("eu_vhf", "ww_digi"):
        return standard(eigen, locator, gegen, rapport)
    eigen_u = eigen.strip().upper() or "<CALL>"
    dx = gegen.strip().upper() or "<DX>"
    loc4 = locator.strip()[:4].upper()
    t = standard(eigen, locator, gegen, rapport)
    if art == "ww_digi":
        t[1] = f"{dx} {eigen_u} {loc4}".strip()
        t[2] = f"{dx} {eigen_u} R {loc4}".strip()
        t[5] = f"CQ WW {eigen_u} {loc4}".strip()
    else:
        loc6 = (locator.strip()[:4].upper() + locator.strip()[4:6].upper()) if len(locator.strip()) >= 6 else ""
        aus = f"{rs:02d}{nummer % 10000:04d} {loc6}".strip()
        t[1] = f"<{dx}> <{eigen_u}> {aus}"
        t[2] = f"<{dx}> <{eigen_u}> R {aus}"
        t[5] = f"CQ TEST {eigen_u} {loc4}".strip()
    return t
