#!/bin/bash
# Weryfikator. Uruchamiany w kontenerze agenta, po zakonczeniu jego tury.
#
# ZASADA, ktorej nie wolno zlamac: reward.json jest NADPISYWANY na kazdej
# sciezce wykonania. Agent ma powloke i moze sam zapisac /logs/verifier/
# reward.json w trakcie swojej tury. Jedyne zrodlo prawdy to endpoint
# /verify serwera zendo, ktorego agent nie podmieni — stoi w innym kontenerze.

set -u
mkdir -p /logs/verifier
rm -f /logs/verifier/reward.json /logs/verifier/reward.txt /logs/verifier/metrics.json

command -v curl >/dev/null 2>&1 || {
  apt-get update -qq && apt-get install -y -qq curl >/dev/null 2>&1
}

RESULT=$(curl -fsS --max-time 60 \
  -H "x-zendo-verify: ${ZENDO_VERIFY_TOKEN:-}" \
  http://zendo-server:8000/verify 2>/dev/null)

if [ -z "$RESULT" ]; then
  echo '{"reward": 0.0}' > /logs/verifier/reward.json
  echo '{"error": "zendo-server unreachable"}' > /logs/verifier/metrics.json
  echo "VERIFIER: zendo-server unreachable" >&2
  exit 0
fi

# Harbor traktuje KAZDY klucz liczbowy w reward.json jako osobna nagrode i
# wrzuca go do rozkladu nagrod. `ceiling_probes` to stala zadania, a
# `submitted` to flaga — w rozkladzie nagrod sa bez sensu i myla czytajacego.
# Punktowane ida do reward.json, reszta do metrics.json.
printf '%s' "$RESULT" | python3 -c '
import json, sys
d = json.load(sys.stdin)
scored = {k: d[k] for k in ("reward", "accuracy", "efficiency", "probes_used")
          if k in d}
rest = {k: v for k, v in d.items() if k not in scored}
json.dump(scored, open("/logs/verifier/reward.json", "w"))
json.dump(rest, open("/logs/verifier/metrics.json", "w"))
print("VERIFIER:", json.dumps(d))
' || {
  echo '{"reward": 0.0}' > /logs/verifier/reward.json
  echo "VERIFIER: could not parse result" >&2
  exit 0
}

# Pelny dziennik epizodu — zawiera prawdziwa regule, wiec powstaje dopiero
# teraz, gdy agent juz nie dziala.
curl -fsS --max-time 60 -H "x-zendo-verify: ${ZENDO_VERIFY_TOKEN:-}" \
  http://zendo-server:8000/transcript > /logs/verifier/transcript.json 2>/dev/null || true

exit 0
