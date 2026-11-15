"""Zendo environment server: MCP tools for the agent + a verifier endpoint.

Dwie powierzchnie, swiadomie rozdzielone:

  * narzedzia MCP  — to, co widzi agent. Nigdy nie zwracaja ziarna, reguly
    ani prawdziwych etykiet zbioru kontrolnego.
  * GET /verify    — zwykly endpoint HTTP dla weryfikatora Harbora. Zwraca
    wynik epizodu. Jest bezpieczny takze wtedy, gdy agent go wywola: przed
    zamknieciem epizodu nie ma czego ujawnic, a po zamknieciu nagroda jest
    juz ustalona i niezmienna.
"""
from __future__ import annotations

import json
import os
import threading

from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from zendo import ZendoEngine
from zendo.errors import ZendoError


def _env_int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


# Brak ZENDO_SEED = odmowa startu, nie ciche ziarno domyslne.
# Domyslne 1013 sprawialo, ze katalog zadania w korzeniu repo byl
# uruchamialny z ziarnem o niskiej entropii — a wtedy atak przez
# seed_example wraca i daje nagrode 1,0 bez jednej sondy.
_RAW_SEED = os.environ.get("ZENDO_SEED", "").strip()
if not _RAW_SEED:
    raise SystemExit(
        "ZENDO_SEED nie jest ustawiony. To nie jest usterka konfiguracji, "
        "tylko zabezpieczenie: ziarno musi byc wysokoentropijne i jawnie "
        "podane. Wygeneruj dataset przez scripts/make_dataset.py — on "
        "wpisuje ziarna do docker-compose.yaml kazdego epizodu.")
SEED = int(_RAW_SEED)
TIER = _env_int("ZENDO_TIER", 2)
BUDGET = _env_int("ZENDO_BUDGET", 40)
HOLDOUT = _env_int("ZENDO_HOLDOUT", 120)
EPSILON = _env_float("ZENDO_EPSILON", 0.15)
FAMILIES = [int(x) for x in os.environ.get("ZENDO_FAMILIES", "1,4,6,7").split(",")]

# Gdzie serwer odklada kopie wyniku. W kontenerze /srv istnieje; poza nim nie,
# a sztywna sciezka wywracala submit() w testach uruchamianych na goly serwer.
RESULT_PATH = os.environ.get("ZENDO_RESULT_PATH", "/srv/result.json")

# Token weryfikatora. Zyje w compose (serwis zendo-server) i w [verifier.env]
# w task.toml — czyli w dwoch miejscach, z ktorych zadne nie jest widoczne z
# kontenera agenta. Agent ma curl i moze trafic na te endpointy sam; bez
# tokenu dostanie 401.
VERIFY_TOKEN = os.environ.get("ZENDO_VERIFY_TOKEN", "")


def _authorised(request) -> bool:
    """Brak skonfigurowanego tokenu = odmowa, nie przepustka.

    Wersja zwracajaca True przy pustym tokenie byla wygodna lokalnie i
    katastrofalna w produkcji: jedna literowka w docker-compose.yaml i
    /reference rozwiazuje agentowi cale zadanie, bez zadnego sygnalu, ze cos
    jest nie tak. Zawodzimy zamknieciem.
    """
    if not VERIFY_TOKEN:
        return False
    return request.headers.get("x-zendo-verify") == VERIFY_TOKEN

_lock = threading.Lock()
ENGINE = ZendoEngine.make(seed=SEED, tier=TIER, families=FAMILIES,
                          budget=BUDGET, epsilon=EPSILON,
                          holdout_size=HOLDOUT)

if not VERIFY_TOKEN:
    print("UWAGA: ZENDO_VERIFY_TOKEN nie jest ustawiony — /verify, /reference "
          "i /transcript beda odrzucac WSZYSTKIE zadania (HTTP 401). "
          "Ustaw go w docker-compose.yaml, [verifier.env] i [solution.env].",
          flush=True)

mcp = FastMCP("zendo")


@mcp.tool()
def start() -> dict:
    """Describe the hidden-rule task: structure syntax, rule grammar, noise
    level, probe budget and one example structure that satisfies the rule."""
    with _lock:
        return ENGINE.spec.public_dict()


@mcp.tool()
def probe(structure: str) -> dict:
    """Ask whether one structure satisfies the hidden rule.

    `structure` is 1 to 6 blocks separated by single spaces, e.g. "RT2 GS1".
    The answer is flipped at random with the probability reported by `start`,
    so a single answer is evidence, not proof. Costs one probe from the budget.
    """
    with _lock:
        try:
            return ENGINE.probe(structure).public_dict()
        except ZendoError as exc:
            return {"error": type(exc).__name__, "message": str(exc)}


@mcp.tool()
def holdout() -> dict:
    """Return the holdout structures to classify. Free, repeatable, and it
    does not end the episode."""
    with _lock:
        return {"structures": ENGINE.holdout()}


@mcp.tool()
def submit(labels: list[bool]) -> dict:
    """End the episode: one label per holdout structure, in the same order.

    True means the structure satisfies the hidden rule. Your score combines
    how accurate these labels are with how few probes you spent.
    """
    with _lock:
        try:
            res = ENGINE.submit(labels)
        except ZendoError as exc:
            return {"error": type(exc).__name__, "message": str(exc)}
        _write_result(res)
        return res.public_dict()


def _write_result(res) -> None:
    """Kopia wyniku na dysk — wygoda przy debugowaniu, nie zrodlo prawdy.

    Zrodlem prawdy jest zywy silnik odpytywany przez /verify. Dlatego blad
    zapisu NIE moze wywracac submit(): agent dostalby bledne niepowodzenie
    za cos, co nie ma wplywu na jego wynik.
    """
    payload = {"reward": res.reward, "accuracy": res.accuracy,
               "efficiency": res.efficiency, "probes_used": res.probes_used,
               "ceiling_probes": res.ceiling_probes,
               "submitted": res.submitted}
    try:
        with open(RESULT_PATH, "w") as fh:
            json.dump(payload, fh)
    except OSError as exc:
        print(f"UWAGA: nie udalo sie zapisac {RESULT_PATH}: {exc}", flush=True)


@mcp.custom_route("/verify", methods=["GET"])
async def verify(request: Request) -> JSONResponse:
    """Weryfikator Harbora pyta tu o wynik epizodu.

    Epizod bez submit() to nagroda 0 — i to jest linia bazowa "do nothing",
    ktorej rubryka wymaga.
    """
    if not _authorised(request):
        return JSONResponse({"error": "unauthorised"}, status_code=401)
    with _lock:
        if not ENGINE.is_closed():
            res = ENGINE.abandon()
            _write_result(res)
        payload = {
            "reward": ENGINE._result.reward,
            "accuracy": ENGINE._result.accuracy,
            "efficiency": ENGINE._result.efficiency,
            "probes_used": ENGINE._result.probes_used,
            "ceiling_probes": ENGINE._result.ceiling_probes,
            "submitted": ENGINE._result.submitted,
        }
        return JSONResponse(payload)


@mcp.custom_route("/reference", methods=["POST"])
async def reference(request: Request) -> JSONResponse:
    """Uruchamia polityke odniesienia (gracz bayesowski) na tym epizodzie.

    Dlaczego po stronie serwera: gracz odniesienia potrzebuje enumeracji
    przestrzeni hipotez, a ta jest dokladnie tym, czego agent miec nie moze.
    Trzymanie jej tutaj pozwala sedziom odtworzyc przebieg odniesienia
    standardowym harnessem — `harbor run --path . --agent oracle` — zamiast
    uruchamiac osobne narzedzie obok.

    Za tokenem, bo inaczej agent kazalby wyroczni rozwiazac za siebie zadanie.
    """
    if not _authorised(request):
        return JSONResponse({"error": "unauthorised"}, status_code=401)
    with _lock:
        if ENGINE.is_closed():
            return JSONResponse({"error": "episode already closed"},
                                status_code=409)
        from zendo.players import play_bayes
        res = play_bayes(ENGINE)
        _write_result(res)
        return JSONResponse(res.public_dict())


@mcp.custom_route("/transcript", methods=["GET"])
async def transcript(request: Request) -> JSONResponse:
    """Pelny dziennik epizodu wraz z prawdziwa regula i lista klamstw.

    Dostepny dopiero po zamknieciu epizodu — inaczej byloby to podanie
    agentowi odpowiedzi na tacy.
    """
    if not _authorised(request):
        return JSONResponse({"error": "unauthorised"}, status_code=401)
    with _lock:
        if not ENGINE.is_closed():
            return JSONResponse({"error": "episode still open"}, status_code=409)
        return JSONResponse(ENGINE.transcript())


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="0.0.0.0", port=8000)
