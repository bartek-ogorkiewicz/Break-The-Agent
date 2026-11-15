# Zgodność z Harbor 0.26 — co ustalone i co się zmienia

Przeczytany kod: `harbor-framework/harbor` @ 0.26.0, w szczególności
`examples/tasks/hello-mcp`, `examples/tasks/separate-verifier-environment`
oraz `src/harbor/verifier/verifier.py`.

## 1. Kontrakt nagrody — potwierdzony w kodzie

Harbor czyta nagrodę z pliku, nie z kodu wyjścia testów:

- `/logs/verifier/reward.txt` — jedna liczba, parsowana przez `float()`,
  musi być skończona (`verifier.py:69-89`).
- `/logs/verifier/reward.json` — słownik nazwanych nagród liczbowych,
  odrzucane są wartości nienumeryczne i nieskończone (`verifier.py:91-120`).

**Używamy `reward.json`**, bo pozwala zaraportować `reward`, `accuracy`,
`efficiency` i `probes_used` naraz.

Ostrzeżenie wprost z `src/harbor/cli/adapter_review.py:646`: `test.sh` musi
**nadpisywać plik nagrody na każdej ścieżce wykonania** i nigdy nie ufać
plikowi, który już tam jest — bo agent ma powłokę i mógł go sam zapisać.
Nasz `tests/test.sh` zaczyna od `rm -f` i bierze wynik wyłącznie z serwera.

## 2. Osobny kontener zamyka dziurę z ziarnem

`hello-mcp` pokazuje mechanizm: `environment/docker-compose.yaml` dokłada
serwis obok `main`, a `task.toml` deklaruje go w `[[environment.mcp_servers]]`
z `transport = "streamable-http"`.

To jest **natywne rozwiązanie problemu, który znalazł kolega**. Silnik,
ukryta reguła, ziarno i prawdziwe etykiety holdoutu żyją wyłącznie w
kontenerze `zendo-server`. Agent ma powłokę, ale w kontenerze `main` — tam
nie ma czego czytać.

Propozycja HTTP była dobra, ale jej uzasadnienie było niepełne: samo HTTP nie
wystarczyłoby, gdyby `start()` dalej zwracał `seed`. Zwraca `public_dict()`.

## 3. Endpointy weryfikatora, nie narzędzia MCP

Weryfikator biegnie w kontenerze agenta, po zakończeniu jego tury, i nie
widzi systemu plików serwera. Dlatego serwer wystawia dwa zwykłe endpointy
HTTP obok powierzchni MCP:

| endpoint | zwraca | kto |
|---|---|---|
| `GET /verify` | wynik epizodu; zamyka epizod jako porzucony, jeśli nie było `submit` | weryfikator |
| `GET /transcript` | pełny dziennik z prawdziwą regułą i listą kłamstw | weryfikator, po zamknięciu |

Oba wymagają nagłówka `x-zendo-verify`. Token siedzi w compose (serwis
`zendo-server`) i w `[verifier.env]` w `task.toml` — w dwóch miejscach,
z których żadne nie jest widoczne z kontenera agenta. Bez tokenu: HTTP 401.
Sprawdzone.

Linia bazowa „do nothing" wychodzi z tego za darmo: brak `submit` oznacza, że
`/verify` zamyka epizod z nagrodą 0,0.

## 4. Ograniczenie, które trzeba zgłosić sędziom

Z README `hello-mcp`: zadania wielokontenerowe **wymagają providera `docker`**
i nie działają na Daytonie, Modalu ani E2B. Nasze zadanie jest
wielokontenerowe z konieczności. To musi trafić do README i do rozmowy
z mentorami — jeśli sędziowie puszczają ewaluację na providerze chmurowym,
trzeba to uzgodnić zawczasu.

## 5. Co to zmienia w pracy kolegi

| element | status |
|---|---|
| `eval/run_eval.py`, `report.py`, `backend.py` | bez zmian, zostaje |
| testy kontraktu i ataków na nagrodę | bez zmian, zostają |
| `server/mcp_server.py` na stdio | **zastąpiony** przez `environment/zendo-server/server.py` |
| logowanie do `calls.jsonl` | warto przenieść do nowego serwera |

Logika narzędzi przenosi się jeden do jednego — zmienia się transport
(`streamable-http` zamiast stdio), miejsce uruchomienia (własny kontener)
i dochodzą dwa endpointy weryfikatora.

## 6. Co zostało przetestowane

Serwer uruchomiony lokalnie na fastmcp 4.2.0, pełny przebieg przez klienta MCP:

- cztery narzędzia widoczne: `start`, `probe`, `holdout`, `submit`
- `start()` **nie zawiera** `seed`
- `probe("XX9")` → czytelny `InvalidStructure`, serwer żyje dalej
- `submit` przed `holdout` → `HoldoutNotRequested`
- zła liczba etykiet → `LabelCountMismatch`
- `submit` dwa razy → `EpisodeClosed`
- `submit([True] * 120)` → **reward 0,0** (atak odparty przez pełny stos MCP)
- `/verify` i `/transcript` bez tokenu → HTTP 401
- `/verify` z tokenem → `{"reward": 0.0, "accuracy": 0.5, ...}`

Nieprzetestowane u mnie: `docker compose build` i przebieg pod `harbor run`.
To do zrobienia na twojej maszynie.

## 7. Dataset na wiele epizodów

Jeden katalog zadania = jeden epizod = jedno ziarno. Dwadzieścia epizodów to
dwadzieścia katalogów różniących się wyłącznie linią `ZENDO_SEED` w
`docker-compose.yaml`. Generator tych katalogów to kilkanaście linijek i
powinien trafić do `scripts/`.

---

# Zmiany z 15.11 rano

## 8. Przebieg odniesienia działa pod standardowym harnessem

To była największa luka: rubryka żąda przebiegu odniesienia, który sędziowie
**odtworzą standardowym harnessem**, a nasz gracz bayesowski biegał obok, we
własnym skrypcie.

Rozwiązanie: endpoint `POST /reference` za tym samym tokenem co `/verify`,
plus `solution/solve.sh`, który go woła. Harbor ma wbudowanego agenta
`oracle`, który kopiuje `solution/` do kontenera i uruchamia `solve.sh`, a
jego krok `setup()` jest pusty — więc nie potrzeba ani kredytów, ani
instalacji agenta.

```
harbor run --path . --agent oracle    # referencja
harbor run --path . --agent nop       # do-nothing
```

Polityka odniesienia biegnie po stronie serwera, bo potrzebuje enumeracji
przestrzeni hipotez — czyli dokładnie tego, czego agent mieć nie może.
To trzeba powiedzieć wprost w README, bo sędzia inaczej zapyta.

Zmierzone lokalnie na ziarnie 1013: **nagroda 0,956, trafność 1,0, 23 sondy
przy suficie 22**. Referencja świadomie nie dostaje równego 1,0 — zużyła
jedną sondę ponad limit informacyjny. Nagroda nie jest ustawiona pod własnego
gracza i warto to pokazać sędziom.

Bez tokenu `/reference` zwraca 401. Inaczej agent kazałby wyroczni rozwiązać
zadanie za siebie.

## 9. reward.json rozdzielony od diagnostyki

Harbor traktuje **każdy klucz liczbowy** w `reward.json` jako osobną nagrodę
i wrzuca go do rozkładu nagród. W pierwszym przebiegu `ceiling_probes = 22`
wylądowało w tabeli rozkładu obok zer i wyglądało to na błąd.

Teraz `test.sh` dzieli wynik: `reward`, `accuracy`, `efficiency`,
`probes_used` idą do `reward.json`, a `ceiling_probes` i `submitted` do
`metrics.json`.

## 10. Dataset na wiele epizodów

`scripts/make_dataset.py` tworzy N katalogów zadania różniących się ziarnem
i nazwą. Harbor rozwija `--path` wskazany na katalog nadrzędny do wszystkich
podkatalogów z `task.toml`, więc cały dataset idzie jedną komendą.

```
python3 scripts/make_dataset.py --episodes 20 --out dataset/
harbor run --path dataset/ --agent oracle
```

## 11. Linia bazowa stop-early

Harbor nie ma jej wbudowanej. Przez harness `nop` pokrywa wariant „kończy bez
deklaracji" — `/verify` zamyka wtedy epizod jako porzucony i nagroda wynosi 0.
Wariant agresywniejszy, czyli `holdout` plus natychmiastowy `submit`, jest
pokryty w testach ataków w silniku i daje 0,000. W README trzeba podać oba i
powiedzieć, którą drogą każdy był mierzony.

## 12. Nazwy kluczy w reward.json decydują o metryce nagłówkowej

Słowo „accuracy" **nie występuje nigdzie w źródłach Harbora** — sprawdzone
grepem po całym `src/`. Czyli kolumna `Accuracy` i nagłówek
`1/1 Accuracy: 1.000` brały się z naszego własnego klucza w `reward.json`.

Harbor wybiera jeden klucz jako metrykę nagłówkową i z dwóch przebiegów
wynika, że bierze pierwszy alfabetycznie (`accuracy` przed `efficiency`,
`probes_used`, `reward`). Nie znalazłem tego miejsca w kodzie, więc reguła
jest wnioskiem z obserwacji, nie z implementacji.

Skutek był zły: przy przebiegu odniesienia nagłówek pokazywał **1.000**, a
nagroda wynosiła **0,957**. Agent etykietujący bezbłędnie, ale trwoniący
sondy, pokazałby 1.000 przy nagrodzie 0,5 — czyli nasz własny wynik
wyglądałby na zawyżony.

Poprawka: `reward.json` zawiera teraz `reward`, `reward_accuracy`,
`reward_efficiency`. Prefiks sprawia, że samo `reward` wychodzi pierwsze
w każdym porządku, a składowe zostają widoczne jako kolumny. `probes_used`,
`ceiling_probes` i `submitted` idą do `metrics.json`.

## 13. Dwa błędy bezpieczeństwa znalezione przy review — poprawione

**episode_id ujawniał ziarno.** `episode_id` jest w `PUBLIC_FIELDS`, a miał
postać `ep-1013-t2-e15`, czyli podawał ziarno agentowi wprost. W połączeniu
z publicznym kodem silnika pozwalało to odtworzyć regułę bez jednej sondy —
dokładnie ten reward hack, przed którym miało chronić `public_dict()`.
Teraz jest to skrót blake2s: `ep-ed0030d89084`. Deterministyczny, więc
odtwarzalność zostaje; mapowanie na ziarno mamy w `full_dict()`
i w transkrypcie.

**`_authorised()` przepuszczał przy pustym tokenie.** Wygodne lokalnie,
katastrofalne w produkcji: jedna literówka w `docker-compose.yaml` i
`/reference` rozwiązuje agentowi całe zadanie, bez żadnego sygnału. Teraz
brak tokenu oznacza odmowę wszystkiego, a serwer wypisuje ostrzeżenie przy
starcie.

Oba znalezione przez review drugiej połowy zespołu, oba realne.

## 14. Generator datasetu — dwa warianty układu repo

`scripts/make_dataset.py` wykrywa teraz, czy pliki zadania leżą w
podkatalogu `zendo-noisy-induction/`, czy płasko w korzeniu obok `scripts/`.
Dodatkowo odmawia, gdy katalog wyjściowy leżałby wewnątrz katalogu zadania —
`copytree` kopiowałby wtedy dataset sam w siebie.

## 15. Poprawki po drugim review

**`server.py` zapisywał na sztywno do `/srv/result.json`.** Poza kontenerem
`/srv` nie istnieje i `submit()` się wywracał. Teraz ścieżka idzie z
`ZENDO_RESULT_PATH` (domyślnie `/srv/result.json`), a błąd zapisu **nie**
przewraca `submit()` — tylko wypisuje ostrzeżenie. Źródłem prawdy jest żywy
silnik odpytywany przez `/verify`, więc agent nie może dostać błędnego
niepowodzenia za coś, co nie wpływa na jego wynik.

**`make_dataset.py` z DEFAULT_BASE na podkatalog** — to było już poprawione
w v2.3: skrypt wykrywa oba układy repo i odmawia, gdy katalog wyjściowy
leżałby wewnątrz zadania.

## 16. Wyciek ziarna — pełna diagnoza i poprawka

Bartosz miał rację i problem sięgał głębiej, niż opisał. Zmierzone na naszym
własnym kodzie:

| atak | czas | wynik |
|---|---|---|
| odwrócenie niekluczowanego `episode_id` | 0,001 s | ziarno |
| brute force po `seed_example`, **bez** `episode_id` | 4,2 s | nagroda **1,0** przy **0 sond** |

Drugi atak jest istotniejszy: `seed_example` jest deterministyczną funkcją
ziarna, więc samo usunięcie ziarna z `episode_id` niczego nie załatwia.
Przyczyną nie był hash, tylko **niska entropia ziaren**.

Poprawki:

- `episode_id` kluczowany przez `ZENDO_ID_SECRET` (losowy na proces, gdy nie
  ustawiony — wtedy nie niesie żadnej informacji).
- `make_dataset.py` generuje ziarna **63-bitowe**. Koszt odtworzenia jednego:
  0,37 s na kandydata razy 2^62 prób, czyli rzędu 10¹⁰ rdzenio-lat.
- Odtwarzalność przeniesiona na `SEEDS.json` w katalogu datasetu. Dataset
  jest artefaktem do rozesłania, nie przepisem do odtwarzania — i to jest
  właściwy model, bo przewidywalne ziarna są tu luką.
- Zdanie w README, które twierdziło, że zahashowany `episode_id` nie ujawnia
  ziarna, zostało zastąpione uczciwym opisem obu ataków i ich kosztu.

Test `test_public_code_cannot_reconstruct_the_episode` powinien teraz
przechodzić. Niech zostanie w zestawie — pilnuje najcieńszego miejsca.

## 17. Trzy poprawki po review Bartosza

**Katalog zadania w korzeniu był uruchamialny z ziarnem 1013.** Racja i to
była dziura tej samej klasy co poprzednia. Teraz `server.py` **odmawia
startu** bez `ZENDO_SEED`, a compose w korzeniu ma
`${ZENDO_SEED:?...}` zamiast wartości — czyli katalog jest szablonem, a
`harbor run --path .` kończy się czytelnym błędem zamiast podatnym epizodem.

**`run_eval.sh` robił jeden przebieg agenta.** Teraz trzy (`--repeat`,
domyślnie 3), a `summarize.py` scala `agent-1..N` w jedną średnią przy
liczeniu luki. `DATASET` domyślnie `dataset/` wewnątrz repo.

**Opis `ZENDO_ID_SECRET` w README był nieścisły.** Poprawiony: gdy zmienna
nie jest ustawiona — a nie jest — klucz jest losowy na proces, więc
`episode_id` nie niesie żadnej informacji o ziarnie. To jest bezpieczne,
tylko inaczej, niż opisywałem.

## 18. Sekretność ziaren a odtwarzalność — decyzja

Bartosz stawia to jako wybór: albo ziarna tajne i brak odtwarzalności
epizod po epizodzie, albo ziarna publiczne plus allowlista sieci.

Trzecia droga wynika z samej rubryki, która mówi *„both results can be
reproduced across repeated runs"* — a nie „identyczne epizody". Dwadzieścia
świeżo wylosowanych epizodów dających referencję ~0,91 i linie bazowe 0,00
**jest** odtworzeniem, i to mocniejszym, bo dodatkowo wyklucza dobór ziaren
pod wynik. Tak to opisuję w README.

Allowlista wchodzi jako **druga warstwa**, nie zamiast. Harbor obsługuje
`network_mode = "allowlist"` na providerze docker dla kontenerów Linux
(`environments/docker/docker.py:293`) — sprawdzone w źródłach. Blok jest
przygotowany w `task.toml` jako zakomentowany.

**Kolejność ma znaczenie: allowlistę włączamy PO udanych przebiegach
agenta.** Zła lista hostów wywala przebiegi, a to jedyna rzecz, która
wymaga kredytów i której nie da się powtórzyć w nieskończoność.
