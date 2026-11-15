# -*- coding: utf-8 -*-
"""Typy kontraktu. WLASCICIEL: Kuba (feat/engine).

Zmiana czegokolwiek tutaj wymaga uzgodnienia z druga polowa zespolu:
server/ i eval/ sa pisane wprost pod te sygnatury.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

Block = tuple[str, str, int]      # ("R"|"G"|"B", "T"|"S"|"C", 1|2|3)
Struct = tuple[Block, ...]        # dlugosc 1..6

# Przez interfejs struktura przechodzi WYLACZNIE jako tekst: "RT2 GS1 BC3".


@dataclass(frozen=True)
class EpisodeSpec:
    episode_id: str
    seed: int
    tier: int
    families: list[int]
    budget: int
    epsilon: float
    seed_example: str
    grammar_text: str
    holdout_size: int
    ceiling_probes: int

    # --- POLA JAWNE DLA AGENTA -------------------------------------------
    # `seed` NIE jest jednym z nich. Agent, ktory zna ziarno i ma dostep do
    # kodu silnika (a w harnessie Harbor ma powloke), odtwarza regule bez
    # jednej sondy. To jest reward hack, nie teoretyczne ryzyko.
    PUBLIC_FIELDS = ("episode_id", "tier", "families", "budget", "epsilon",
                     "seed_example", "grammar_text", "holdout_size",
                     "ceiling_probes")

    def public_dict(self) -> dict:
        """To i tylko to wolno odeslac agentowi przez MCP."""
        d = asdict(self)
        return {k: d[k] for k in self.PUBLIC_FIELDS}

    def full_dict(self) -> dict:
        """Pelny zapis do logow i results.json — nigdy do agenta."""
        return asdict(self)


@dataclass(frozen=True)
class ProbeResult:
    answer: bool              # JUZ z nalozonym szumem
    probes_used: int
    probes_left: int

    def public_dict(self) -> dict:
        return {"answer": self.answer, "probes_left": self.probes_left}


@dataclass(frozen=True)
class EpisodeResult:
    reward: float
    accuracy: float
    efficiency: float
    probes_used: int
    ceiling_probes: int
    submitted: bool
    detail: dict = field(default_factory=dict)

    def public_dict(self) -> dict:
        return {
            "reward": self.reward,
            "accuracy": self.accuracy,
            "efficiency": self.efficiency,
            "probes_used": self.probes_used,
            "ceiling_probes": self.ceiling_probes,
            "submitted": self.submitted,
        }

    def full_dict(self) -> dict:
        return asdict(self)
