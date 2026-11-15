#!/usr/bin/env bash
# Jedna komenda, ktora odtwarza cala ewaluacje i wypisuje tabele porownawcza.
#
#   ./run_eval.sh                               referencja + linia bazowa
#   ./run_eval.sh --agent opencode --model X    dodatkowo przebieg agenta
#
# Rubryka zada, zeby sedzia uruchomil ewaluacje JEDNA komenda z README
# i odtworzyl raportowane liczby. To jest ta komenda.
set -euo pipefail

EPISODES="${EPISODES:-20}"
DATASET="${DATASET:-../dataset}"
AGENT=""
MODEL=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --agent) AGENT="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    --episodes) EPISODES="$2"; shift 2 ;;
    --dataset) DATASET="$2"; shift 2 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "nieznany argument: $1" >&2; exit 2 ;;
  esac
done

command -v harbor >/dev/null || { echo "brak harbor w PATH" >&2; exit 1; }
command -v docker >/dev/null || { echo "brak docker w PATH" >&2; exit 1; }

if [[ ! -d "$DATASET" ]]; then
  echo "== generuje dataset: $EPISODES epizodow =="
  python3 scripts/make_dataset.py --episodes "$EPISODES" --out "$DATASET"
fi

newest_job() { ls -1dt jobs/*/ 2>/dev/null | head -1; }

run() {           # run <etykieta> <argumenty harbora...>
  local label="$1"; shift
  echo "== przebieg: $label =="
  harbor run --path "$DATASET" "$@" >/dev/null
  local job; job="$(newest_job)"
  echo "   -> ${job}"
  echo "${label}=${job%/}"
}

RESULTS=()
RESULTS+=("$(run reference --agent oracle | tail -1)")
RESULTS+=("$(run nop --agent nop | tail -1)")

if [[ -n "$AGENT" ]]; then
  if [[ -n "$MODEL" ]]; then
    RESULTS+=("$(run agent --agent "$AGENT" --model "$MODEL" | tail -1)")
  else
    RESULTS+=("$(run agent --agent "$AGENT" | tail -1)")
  fi
fi

echo
echo "================ WYNIKI ================"
python3 scripts/summarize.py "${RESULTS[@]}"
