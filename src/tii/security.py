"""Simulated role-based access. Applied below the assistant, so the AI only ever receives
records the selected role may see."""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Role:
    key: str
    name: str
    markets: tuple = field(default_factory=tuple)   # empty = all markets
    case_platform: bool = True
    description: str = ""

    def market_sql(self, column: str = "country") -> str:
        if not self.markets:
            return ""
        return f"{column} IN ({', '.join(repr(m) for m in self.markets)})"


ROLES = {
    "global": Role("global", "Global analyst", (), True, "All markets; survey, enforcement and case data."),
    "market": Role("market", "Market analyst: Country_051", ("Country_051",), False,
                   "Country_051 only; no access to the case platform (restricted source)."),
}
