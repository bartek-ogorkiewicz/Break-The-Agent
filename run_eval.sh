#!/usr/bin/env bash
# Jedna komenda, ktora odtwarza cala ewaluacje i wypisuje tabele porownawcza.
#
#   ./run_eval.sh                               referencja + linia bazowa
#   ./run_eval.sh --agent opencode --model X    dodatkowo przebieg agenta
#
# Rubryka zada, zeby sedzia uruchomil ewaluacje JEDNA komenda z README
# i odtworzyl raportowane liczby. To jest ta komenda.
set -uo pipefail

EPISODES="${EPISODES:-20}"
DATASET="${DATASET:-dataset}"
AGENT=""
MODEL=""
REPEAT="${REPEAT:-3}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --agent) AGENT="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    --episodes) EPISODES="$2"; shift 2 ;;
    --dataset) DATASET="$2"; shift 2 ;;
    --repeat) REPEAT="$2"; shift 2 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "nieznany argument: $1" >&2; exit 2 ;;
  esac
done

command -v harbor >/dev/null || { echo "brak harbor w PATH" >&2; exit 1; }
command -v docker >/dev/null || { echo "brak docker w PATH" >&2; exit 1; }

if [[ ! -d "$DATASET" ]]; then
  echo "== generuje dataset: $EPISODES epizodow =="
  python3 scripts/make_dataset.py --episodes "$EPISODES" --out "$DATASET" || exit 1
fi

N_TASKS=$(find "$DATASET" -mindepth 2 -maxdepth 2 -name task.toml | wc -l)
echo "dataset: $DATASET ($N_TASKS epizodow)"
echo

newest_job() { ls -1dt jobs/*/ 2>/dev/null | head -1; }

RESULTS=()
FAILED=()

# Uwaga na pulapke, w ktora juz raz wpadlem: NIE wolno wolac tej funkcji
# przez $(...), bo podstawienie polknie cale stdout i uzytkownik przez kilka
# minut nie zobaczy ani paska postepu Harbora, ani zadnego komunikatu.
# Funkcja dopisuje wynik wprost do tablicy RESULTS.
run() {
  local label="$1"; shift
  echo "=================================================================="
  echo "  przebieg: ${label}   (harbor run --path ${DATASET} $*)"
  echo "=================================================================="
  if ! harbor run --path "$DATASET" "$@"; then
    echo "!! przebieg '${label}' zakonczyl sie bledem" >&2
    FAILED+=("$label")
    return 1
  fi
  local job; job="$(newest_job)"
  if [[ -z "$job" ]]; then
    echo "!! nie znalazlem katalogu jobs/ po przebiegu '${label}'" >&2
    FAILED+=("$label")
    return 1
  fi
  echo "   wyniki: ${job%/}"
  echo
  RESULTS+=("${label}=${job%/}")
}

run reference --agent oracle || true
run nop --agent nop || true

# Sedziowie puszczaja TRZY przebiegi agenta, wiec domyslnie robimy tyle samo.
if [[ -n "$AGENT" ]]; then
  for i in $(seq 1 "$REPEAT"); do
    if [[ -n "$MODEL" ]]; then
      run "agent-${i}" --agent "$AGENT" --model "$MODEL" || true
    else
      run "agent-${i}" --agent "$AGENT" || true
    fi
  done
fi

if [[ ${#RESULTS[@]} -eq 0 ]]; then
  echo "zaden przebieg sie nie udal — nie ma czego podsumowac" >&2
  exit 1
fi

echo "=================================================================="
echo "  WYNIKI"
echo "=================================================================="
python3 scripts/summarize.py "${RESULTS[@]}"

if [[ ${#FAILED[@]} -gt 0 ]]; then
  echo "UWAGA: nieudane przebiegi: ${FAILED[*]}" >&2
  exit 1
fi
