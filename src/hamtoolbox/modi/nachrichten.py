"""Standardnachrichten Tx1 … Tx6 wie bei WSJT-X (FT8/FT4)."""

from __future__ import annotations


def standard(eigen: str, locator: str, gegen: str = "", rapport: int = -10) -> list[str]:
    """Tx1–Tx6. Ohne Gegenstation steht dort „<DX>“ als Platzhalter."""
    eigen = eigen.strip().upper() or "<RUF>"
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
