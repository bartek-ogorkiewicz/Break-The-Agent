# -*- coding: utf-8 -*-
"""Wyjatki kontraktu. WLASCICIEL: Kuba (feat/engine).

server/mcp_server.py MUSI zamieniac kazdy z nich na czytelny blad narzedzia
i nigdy nie przewracac procesu — inaczej tracimy punkty za "broken tools".
"""
from __future__ import annotations


class ZendoError(Exception):
    """Baza dla wszystkich bledow srodowiska."""


class InvalidStructure(ZendoError):
    """Zly zapis struktury albo dlugosc poza 1..6."""


class BudgetExhausted(ZendoError):
    """probe() po wyczerpaniu budzetu."""


class EpisodeClosed(ZendoError):
    """probe() albo submit() po zamknieciu epizodu."""


class HoldoutNotRequested(ZendoError):
    """submit() przed pobraniem holdout()."""


class LabelCountMismatch(ZendoError):
    """len(labels) != holdout_size."""
