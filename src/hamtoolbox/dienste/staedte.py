"""Eingebettete Offline-Städteliste für die Standortwahl (kein Online-Geocoding)."""

from __future__ import annotations

import csv
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources


@dataclass(frozen=True)
class City:
    name: str
    country: str
    latitude: float
    longitude: float

    @property
    def display_name(self) -> str:
        return f"{self.name} ({self.country})"


def _normalize(text: str) -> str:
    """Kleinschreibung ohne Akzente, ß → ss; für tolerante Suche."""
    text = text.strip().casefold().replace("ß", "ss")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


@lru_cache(maxsize=1)
def load_cities() -> tuple[City, ...]:
    path = resources.files("hamtoolbox.data").joinpath("cities.csv")
    with path.open(encoding="utf-8", newline="") as fh:
        return tuple(
            City(row["name"], row["country"], float(row["latitude"]), float(row["longitude"]))
            for row in csv.DictReader(fh)
        )


def search_cities(query: str, limit: int = 20) -> list[City]:
    """Treffer mit Präfix zuerst, danach Teilstring-Treffer."""
    q = _normalize(query)
    if not q:
        return []
    prefix, contains = [], []
    for city in load_cities():
        n = _normalize(city.name)
        if n.startswith(q):
            prefix.append(city)
        elif q in n:
            contains.append(city)
    return (prefix + contains)[:limit]


def find_city(query: str) -> City | None:
    """Exakter Treffer, sonst eindeutiger Präfix-Treffer. Optional ``Name (CC)``."""
    q = query.strip()
    country = None
    if q.endswith(")") and "(" in q:
        q, country = q[:-1].rsplit("(", 1)
        q, country = q.strip(), country.strip().upper()
    nq = _normalize(q)
    candidates = [c for c in load_cities() if country is None or c.country == country]
    exact = [c for c in candidates if _normalize(c.name) == nq]
    if exact:
        return exact[0]
    prefix = [c for c in candidates if _normalize(c.name).startswith(nq)]
    return prefix[0] if len(prefix) == 1 else None
