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
import json
import re
import secrets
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
    out, n = re.subn(r'(ZENDO_SEED:\s*")[^"]*(")', rf"\g<1>{seed}\g<2>", text)
    if n != 1:
        raise SystemExit(
            f"oczekiwano dokladnie jednego ZENDO_SEED w docker-compose.yaml, "
            f"znaleziono {n} — popraw szablon albo ten regex")
    return out


def patch_task_toml(text: str, tag: str) -> str:
    """Nazwa zadania musi byc unikalna, inaczej Harbor zlaczy wyniki."""
    out, n = re.subn(r'(^name\s*=\s*"[^"]*?)(")',
                     rf"\g<1>-{tag}\g<2>", text, count=1, flags=re.M)
    if n != 1:
        raise SystemExit("nie udalo sie podmienic nazwy zadania w task.toml")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=20)
    ap.add_argument("--seeds", type=str, default=None,
                    help="jawna lista ziaren po przecinku; domyslnie losowe "
                         "63-bitowe (patrz uwaga o entropii ponizej)")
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

    # ENTROPIA ZIARNA JEST ZABEZPIECZENIEM, NIE SZCZEGOLEM.
    #
    # Kod silnika jest publiczny, a seed_example jest deterministyczna
    # funkcja ziarna. Przy ziarnach 1001..1020 atakujacy odtwarza ziarno
    # przeszukaniem zakresu w kilka sekund, a potem regule — i inkasuje
    # nagrode 1,0 bez jednej sondy. Zmierzone: 4,2 s.
    #
    # Ziarna 63-bitowe czynia to przeszukanie niewykonalnym (ok. 0,15 s na
    # kandydata razy 2^62 prob). Odtwarzalnosc zapewnia SEEDS.json, nie
    # przewidywalnosc ziaren: dataset jest artefaktem, ktory sie wysyla,
    # a nie przepisem, ktory kazdy odtwarza u siebie.
    if args.seeds:
        seeds = [int(x) for x in args.seeds.split(",")]
    else:
        seeds = [secrets.randbits(63) for _ in range(args.episodes)]
    for i, seed in enumerate(seeds, 1):
        dst = args.out / f"zendo-{i:02d}"
        shutil.copytree(args.base, dst, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", "jobs", "dataset", ".git", "runs"))

        compose = dst / "environment" / "docker-compose.yaml"
        compose.write_text(patch_compose(compose.read_text(), seed))

        toml = dst / "task.toml"
        toml.write_text(patch_task_toml(toml.read_text(), f"{i:02d}"))

    manifest = args.out / "SEEDS.json"
    manifest.write_text(json.dumps(
        {f"zendo-{i:02d}": s for i, s in enumerate(seeds, 1)}, indent=2))

    print(f"zapisano {len(seeds)} zadan w {args.out}/")
    print(f"ziarna zapisane w {manifest} — to one zapewniaja odtwarzalnosc")
    print()
    print("Uruchomienie calego datasetu jedna komenda:")
    print(f"  harbor run --path {args.out}/ --agent oracle     # referencja")
    print(f"  harbor run --path {args.out}/ --agent nop        # do-nothing")


if __name__ == "__main__":
    main()
