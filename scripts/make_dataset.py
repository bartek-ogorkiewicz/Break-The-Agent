#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generuje dataset Harbora: N katalogow zadania rozniaących sie ziarnem.

Rubryka wymaga, zeby agent wypadal ponizej referencji KONSEKWENTNIE i zeby
oba wyniki dalo sie odtworzyc w powtorzonych przebiegach. Pojedynczy epizod
tego nie pokaze — potrzebny jest zbior epizodow o roznych ukrytych regulach.

Jeden katalog zadania = jeden epizod = jedno ziarno. Harbor rozwija `--path`
wskazany na katalog nadrzedny do wszystkich podkatalogow zawierajacych
task.toml, wiec caly dataset uruchamia sie jedna komenda.

Uzycie:
    python3 scripts/make_dataset.py --episodes 20 --out dataset/
    harbor run --path dataset/ --agent oracle
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _default_base() -> Path:
    """Dziala przy obu ukladach repo.

    Pliki zadania moga lezec w podkatalogu zendo-noisy-induction/ albo
    plasko w korzeniu obok scripts/ — oba warianty sa w uzyciu.
    """
    root = HERE.parent
    if (root / "task.toml").exists():
        return root
    return root / "zendo-noisy-induction"


DEFAULT_BASE = _default_base()


def patch_compose(text: str, seed: int) -> str:
    out, n = re.subn(r'(ZENDO_SEED:\s*")\d+(")', rf"\g<1>{seed}\g<2>", text)
    if n != 1:
        raise SystemExit(
            f"oczekiwano dokladnie jednego ZENDO_SEED w docker-compose.yaml, "
            f"znaleziono {n} — popraw szablon albo ten regex")
    return out


def patch_task_toml(text: str, seed: int) -> str:
    """Nazwa zadania musi byc unikalna, inaczej Harbor zlaczy wyniki."""
    out, n = re.subn(r'(^name\s*=\s*"[^"]*?)(")',
                     rf"\g<1>-s{seed}\g<2>", text, count=1, flags=re.M)
    if n != 1:
        raise SystemExit("nie udalo sie podmienic nazwy zadania w task.toml")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=20)
    ap.add_argument("--first-seed", type=int, default=1001)
    ap.add_argument("--base", type=Path, default=DEFAULT_BASE,
                    help="katalog zadania uzywany jako szablon")
    ap.add_argument("--out", type=Path, default=Path("dataset"))
    ap.add_argument("--force", action="store_true",
                    help="nadpisz istniejacy katalog wyjsciowy")
    args = ap.parse_args()

    args.base = args.base.resolve()
    args.out = args.out.resolve()

    if not (args.base / "task.toml").exists():
        raise SystemExit(
            f"{args.base} nie jest katalogiem zadania (brak task.toml).\n"
            f"Wskaz go jawnie: --base <sciezka>")

    # Katalog wyjsciowy w srodku zrodlowego oznacza, ze copytree kopiuje
    # dataset sam w siebie przy kazdym kolejnym zadaniu.
    if args.out == args.base or args.base in args.out.parents:
        raise SystemExit(
            f"katalog wyjsciowy nie moze lezec wewnatrz katalogu zadania\n"
            f"  zadanie: {args.base}\n"
            f"  wyjscie: {args.out}\n"
            f"Uzyj czegos obok, np.:  --out {args.base.parent / 'dataset'}")

    if args.out.exists():
        if not args.force:
            raise SystemExit(f"{args.out} juz istnieje — uzyj --force")
        shutil.rmtree(args.out)
    args.out.mkdir(parents=True)

    seeds = [args.first_seed + i for i in range(args.episodes)]
    for seed in seeds:
        dst = args.out / f"zendo-s{seed}"
        shutil.copytree(args.base, dst, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", "jobs", "dataset", ".git", "runs"))

        compose = dst / "environment" / "docker-compose.yaml"
        compose.write_text(patch_compose(compose.read_text(), seed))

        toml = dst / "task.toml"
        toml.write_text(patch_task_toml(toml.read_text(), seed))

    print(f"zapisano {len(seeds)} zadan w {args.out}/")
    print(f"ziarna: {seeds[0]}..{seeds[-1]}")
    print()
    print("Uruchomienie calego datasetu jedna komenda:")
    print(f"  harbor run --path {args.out}/ --agent oracle     # referencja")
    print(f"  harbor run --path {args.out}/ --agent nop        # do-nothing")


if __name__ == "__main__":
    main()
