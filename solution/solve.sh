#!/bin/bash
# Przebieg odniesienia. Uruchamiany przez agenta `oracle` Harbora:
#   harbor run --path . --agent oracle
#
# Polityka odniesienia to gracz bayesowski: prowadzi rozklad prawdopodobienstwa
# nad przestrzenia hipotez i aktualizuje go po kazdej odpowiedzi, zamiast
# traktowac odpowiedzi jako pewne. Biegnie po stronie serwera, bo potrzebuje
# enumeracji tej przestrzeni — czyli dokladnie tego, czego agent miec nie moze.
set -u

RESULT=$(curl -fsS --max-time 600 -X POST \
  -H "x-zendo-verify: ${ZENDO_VERIFY_TOKEN:-}" \
  http://zendo-server:8000/reference 2>/dev/null)

if [ -z "$RESULT" ]; then
  echo "ORACLE: reference run failed (serwer nieosiagalny albo zly token)" >&2
  exit 1
fi

echo "ORACLE: $RESULT"
exit 0
