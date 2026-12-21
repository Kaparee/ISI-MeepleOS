# Do zrobienia - poprawki od prowadzącego, bugi i dalsza mapa (`ISI-MeepleOS`)

**Data:** `2026-12-21` | **Deadline:** **`2027-01-13`**  
**Zasada tego pliku:** zero gotowego kodu do wklejenia — dokładne kroki, nazwy plików, linie, funkcje, parametry i logika do napisania samodzielnie.

> **Wniosek z orientacyjnego testu `ANFIS/TSK` (nie zmieniamy logiki modelu na ANFIS):**
> Na `204 320` partiach offline (`210` gier, `GroupKFold(5)`) klasyczny `anfis_grid_4f_16r` osiągnął `CFG R² = 0.7180`, `RMSE = 42.51 min` (`MAE = 19.43 min`, `MAPE = 21.52%`), klastrowany `tsk_cluster_11f_32r` `R² = 0.7281`, `RMSE = 41.74 min`, a wariant `tsk_cluster_11f_16r_log` eksplodował na długich grach (`>180m`: `MAE = 26 092.5 min`). Obecny `hgb_raw` ma `CFG R² = 0.9020`, `RMSE = 25.06 min`, `MAE = 16.91 min` (`MAPE = 22.45%`), a `hgb_log` ma `CFG R² = 0.8724`, `RMSE = 28.60 min` — za to wygrywa w każdym koszyku długości na `per_play MAPE` (`<=45m`: `56.6%` vs `64.8%` w `hgb_raw`, gdzie pudełko ma `57.2%`!).

---

## CZĘŚĆ A — Bugi i porządki (Faza 1, ~15–25 min)

- [ ] **1. `backend/scripts/seed_bgg.py` (linia `138`):**
  - Popraw literówkę `"recommmendedwith"` (trzy `m`) na `"recommendedwith"` (dwa `m`).
- [ ] **2. `backend/app/core/config.py` (linie `6–12`, klasa `Settings`):**
  - Dopisz `BGG_API_KEY` jako `str` z wartością domyślną `""` (na hoście `pydantic-settings` nadpisze je prawdziwym kluczem z `backend/.env`, a `isi_api` w Dockerze oraz przyszłe testy `pytest` bez zamontowanego `.env` nie wywalą się na starcie błędem `Field required`).
  - Dopisz `SQL_ECHO` jako `bool` z wartością domyślną `False`.
- [ ] **3. `backend/app/core/database.py` (linia `7`):**
  - W `create_async_engine(...)` zamień `echo=True` na `echo=settings.SQL_ECHO` (gdy będziesz potrzebował podglądu SQL, ustawisz `SQL_ECHO=true` w `.env`).
- [ ] **4. `backend/app/api/games.py` (linie `1` i `8`):**
  - Usuń nieużywany `import math` z linii `1`.
  - Zamień `from app.schemas.game import *` z linii `8` na jawny import 4 używanych klas: `GameSearchItem`, `GameSearchResponse`, `DurationPredictionRequest`, `DurationPredictionResponse`.
- [ ] **5. `backend/app/services/duration_model_service.py` (linie `211` i `223`):**
  - Linia `211`: zmień `"Podano złą ilość graczy"` na `"Podano złą liczbę graczy"`.
  - Linia `223`: zmień `"nie nadaję się"` na `"nie nadaje się"`.
- [ ] **6. Checkpoint na `main`:**
  - Sprawdź `git status` i `git diff --stat`, zrób commit obecnych `9` zmodyfikowanych plików z `210` grami + powyższych bugfixów (żeby mieć bezpieczny punkt powrotu przed zmianami z Części B). *(Uwaga: nie dodawaj `TODO.md` ani `do_zrobienia.md` do commita).*

---

## CZĘŚĆ B — Wszystkie poprawki od prowadzącego (Faza 2, ~375 min)

### Krok 2.1 — Uzupełnienie metryk i koszyków długości (`duration_model_service.py`)
- [ ] **1. Rozszerz `compute_regression_metrics(y_true, y_pred)` (linie `69–80`):**
  - Zamień wejścia na tablice `numpy` (`float`), zabezpiecz mianownik `MAPE` przez `np.clip(yt, 1e-6, None)`.
  - Dodaj `mape` = średnia z `abs(yt - yp) / max(yt, 1e-6) * 100`, zaokrąglona do `2` miejsc po przecinku (procent).
  - Dodaj `r2_log` = `r2_score` policzone na `np.log1p(yt)` i `np.log1p(np.clip(yp, 0, None))`, zaokrąglone do `4` miejsc.
  - Zwracaj w słowniku 6 kluczy: `mae`, `rmse`, `r2`, `r2_log`, `mape`, `within_30m`.
- [ ] **2. Dodaj funkcję `compute_bucket_metrics(df_eval, y_pred)`:**
  - Podziel zbiór wg `base_time` na `4` koszyki: `<=45m`, `46-120m`, `121-180m`, `>180m`.
  - Dla każdego niepustego koszyka wywołaj `compute_regression_metrics` na odpowiednim podzbiorze `TARGET_COLUMN` i `y_pred`, dopisz też `count` (liczba partii w koszyku).
  - Zwróć słownik `{nazwa_koszyka: metryki}`.

### Krok 2.2 — `mean ± SD` po foldach `GroupKFold(5)` (`duration_model_service.py`)
- [ ] **1. Popraw pętlę `GroupKFold(5)` w `evaluate_duration_models` (linie `134–153`):**
  - Zamiast tworzyć `build_candidate_models()` wewnątrz każdego folda dla jednego modelu (linia `145`), wyciągnij nazwę modeli wcześniej i twórz świeży egzemplarz modelu per fold (albo pomocnicza funkcja `build_model(name)`).
  - Dla każdego z `5` foldów zapisuj do listy osobne metryki `per_play` i `per_game_config` dla danego folda (również dla `box_time_baseline` na tych samych indeksach `test_idx`!).
  - Napisz małą funkcję `summarize_fold_metrics(fold_results)` liczącą dla każdej metryki (`mae`, `rmse`, `r2`, `r2_log`, `mape`, `within_30m`) średnią (`mean`) i odchylenie standardowe (`std`, np. `ddof=1` dla próby `5` foldów), zaokrąglone do `2–4` miejsc.
  - Zachowaj też zagregowane metryki `oof` (żeby nie psuć porównania wstecz) i dołóż `by_box_time_bucket` z `compute_bucket_metrics` oraz `folds_summary` (`mean` i `std`).

### Krok 2.3 — Porównanie `t` vs `log1p(t)` (`duration_model_service.py`)
- [ ] **1. Dodaj wariant `hist_gradient_boosting_log` do `build_candidate_models()` (linie `96–101`):**
  - Użyj `TransformedTargetRegressor` z `sklearn.compose` (opakowuje ten sam `HistGradientBoostingRegressor` z `func=np.log1p` i `inverse_func=np.expm1`, `check_inverse=False`).
  - Plus: dzięki `TransformedTargetRegressor` reszta kodu (`fit` / `predict` / `joblib.dump`) działa dokładnie tak samo dla modelu surowego i logarytmicznego bez rozgałęzień `if use_log`.
- [ ] **2. Wybór zwycięzcy w `train_and_save_duration_model` (linia `167`):**
  - Porównuj kandydatów `("random_forest", "hist_gradient_boosting", "hist_gradient_boosting_log")` — świadomie zdecyduj, czy kryterium wyboru zwycięzcy to `per_game_config["mae"]`, czy np. kompromis między `MAE/RMSE` a `MAPE` na krótkich grach (opisz decyzję jasno w `docs/RAPORT_TRENOWANIA_MODELU.md`). `ridge` zostaje wyłącznie jako benchmark!
  - **Uwaga do TreeSHAP:** jeśli zwycięży `hist_gradient_boosting_log` (`TransformedTargetRegressor`), to `shap.TreeExplainer` trzeba nakarmić **wewnętrznym** estymatorem `model.regressor_` (i wtedy wkłady SHAP są w skali `log1p`, więc w opisie dla użytkownika przeliczasz albo `hgb_raw` dla surowych minut — zanotuj ten fakt przed Krokiem 2.7!).

### Krok 2.4 — Walidacja temporalna (holdout na grach `year_published >= 2021`)
- [ ] **1. Dołącz `year_published` w `load_offline_plays_dataset` (linia `31`):**
  - Do listy kolumn pobieranych z `games_data` (`top5000_games.json`) dopisz `"year_published"`.
  - Nie dodawaj `year_published` do `FEATURE_COLUMNS` — ma służyć **wyłącznie** do podziału czasowego, nie jako cecha predykcyjna.
- [ ] **2. Dodaj funkcję `evaluate_temporal_holdout(df, cutoff_year=2021)`:**
  - Podziel wiersze maską: trening = `year_published < cutoff_year`, test = `year_published >= cutoff_year` (powinno być `20` gier w zbiorze testowym na `210` gier!).
  - Wypisz / zwróć liczbę gier i partii w train oraz test (`train_games`, `test_games`, `train_plays`, `test_plays`).
  - Wywołaj istniejącą `evaluate_on_split(X, y, train_idx, test_idx)` i podepnij wynik jako `"temporal_holdout_2021"` w słowniku zwracanym przez `evaluate_duration_models(df)`.

### Krok 2.5 — Krzywa wrażliwości LOOO (`5%`, `10%`, `15%`) i audyt `real/box`
- [ ] **1. Dodaj funkcję `audit_box_time_outliers(df, low_ratio=0.6, high_ratio=1.4)`:**
  - Dla każdej gry (`bgg_id`, `game_title`, `base_time`, `weight`, `year_published`) policz liczbę partii offline, medianę `real_length`, medianę `paralysis_ratio = real_length / base_time` oraz odchylenie względne `abs(median_ratio - 1.0)`.
  - Zwróć posortowaną listę gier spoza widełek `[low_ratio, high_ratio]` (np. `War of the Ring 1.83x`, `TI3 1.75x`, `Catan 0.52x`, `Go 0.33x`...) — **nie poprawiaj ręcznie pudełek w danych**, tylko wypisz je do raportu jako audyt.
- [ ] **2. Dodaj funkcję `evaluate_outlier_trim_curve(df, winner_name, trim_fractions=(0.0, 0.05, 0.10, 0.15))`:**
  - Posortuj gry malejąco po `abs(median_ratio - 1.0)`.
  - Dla każdego progu `frac` odrzuć `round(len(games) * frac)` najbardziej odstających gier, uruchom `GroupKFold(5)` dla `winner_name` i zapisz `games_remaining`, `plays_remaining`, `per_play` (`mae`, `rmse`, `r2`, `mape`) oraz `per_game_config` (`mae`, `rmse`, `r2`, `mape`).
  - Podepnij do raportu zwracanego przez `train_and_save_duration_model`.

### Krok 2.6 — Conformal Prediction (przedziały min–max) i miękki clamp (`duration_model_service.py`)
- [ ] **1. Zapisz kalibrację Conformal podczas treningu (`train_and_save_duration_model`):**
  - Wykorzystaj predykcje `oof_preds` zwycięzcy z `GroupKFold(5)` (najuczciwsze, bo dotyczą nieznanych gier — zero data leakage!).
  - Dla wariantu **multiplikatywnego** (naturalnie wąski przedział dla `20`-minutowego fillera i szeroki dla `4`-godzinnej strategii!): policz logarytmiczne reszty bezwzględne `scores = abs(log1p(y_true) - log1p(clip(oof_preds, 5, None)))`.
  - Policz kwantyl skończonej próby dla pokrycia np. `coverage = 0.90` (albo `0.95` — sprawdź oba i pokaż w raporcie realne pokrycie oraz średnią szerokość przedziału w minutach!): `level = ceil((n_calib + 1) * coverage) / n_calib` (przycięty do `1.0`), `conformal_q = quantile(scores, level)`. *(Jeśli wolisz liczyć na poziomie konfiguracji gry zamiast pojedynczych logów, użyj reszt z `grouped` `per_game_config` — wtedy widełki są znacznie sensowniejsze użytkowo niż dla rozstrzelonych pojedynczych partii; najlepiej policzyć i opisać oba: `conformal_q_config` do UI pubu i `conformal_q_play` diagnostycznie!).*
  - Zapisz w `artifact_bundle`: `"conformal_q"`, `"conformal_coverage"` (np. `0.90`).
- [ ] **2. Dodaj miękki clamp i przedział w `predict_duration(...)` (linie `195–208`):**
  - Wylicz surową predykcję `raw_pred`.
  - Wyznacz miękkie widełki względem pudełka: `lower_bound = max(5.0, 0.5 * base_time)` oraz `upper_bound = max(lower_bound, 2.5 * base_time)` (albo `[0.6x, 2.2x]` — spójnie z opisem dla prowadzącego).
  - Sprawdź, czy `raw_pred` wyszedł poza widełki (`was_clamped = bool(...)`), a następnie przytnij `clamped_pred = clip(raw_pred, lower_bound, upper_bound)`.
  - Wylicz przedział Conformal z `clamped_pred` i `conformal_q`: `interval_low = max(5, floor(expm1(log1p(clamped_pred) - conformal_q)))`, `interval_high = ceil(expm1(log1p(clamped_pred) + conformal_q))` (sprawdź fallback gdy stary `.joblib` nie ma `conformal_q`).
  - Zwróć w słowniku dodatkowe pola: `interval_low_minutes`, `interval_high_minutes`, `conformal_coverage`, `was_clamped`.

### Krok 2.7 — Prawdziwy `TreeSHAP` („Skąd się biorą minuty”) (`duration_model_service.py`)
- [ ] **1. Importy:** dodaj `import shap` na górze pliku.
- [ ] **2. Stała `SHAP_FEATURE_GROUPS`:** zaraz pod `FEATURE_COLUMNS` (linia `18`) zgrupuj wszystkie `11` cech (każda musi wystąpić dokładnie raz!) w `4` czytelne polskie grupy:
  - **Czas pudełkowy i widełki:** `base_time`, `min_playtime`, `playtime_span`
  - **Złożoność gry i tekst:** `weight`, `text_heaviness`
  - **Liczba graczy przy stole:** `players_count`, `optimal_player`, `players_vs_opt`, `base_x_players`
  - **Nowi gracze przy stole:** `new_players_ratio`, `base_x_new`
- [ ] **3. Cache'owany explainer:** pod `load_duration_artifact` dodaj `load_duration_explainer(artifact_path)` z `@lru_cache(maxsize=2)`. W środku wyciągnij model (jeśli jest to `TransformedTargetRegressor`, użyj `.regressor_`, w przeciwnym razie bezpośrednio `bundle["model"]`) i zwróć `shap.TreeExplainer(...)`.
- [ ] **4. Funkcja `explain_duration_prediction(features_df, artifact_path)`:**
  - Wylicz `shap_values(features_df)[0]` oraz punkt bazowy `float(np.ravel(explainer.expected_value)[0])`.
  - Zsumuj wartości SHAP per grupa z `SHAP_FEATURE_GROUPS` i posortuj malejąco po `abs(impact_minutes)`.
  - Jeśli model był trenowany na `log1p(t)`, nie mieszaj jednostek `log` z minutami — dodaj pole `shap_scale` (`"minutes"` albo `"log_minutes"`), albo wyraźnie przelicz wkłady proporcjonalnie, żeby użytkownik widział rzetelne minuty (`baseline_minutes + sum(factors) ≈ predicted_duration_minutes`).
  - Zwróć w `predict_duration` pola: `baseline_minutes` i `factors` (lista słowników `{"label": ..., "impact_minutes": ...}`).

### Krok 2.8 — Aktualizacja API, skryptu treningowego i raportów
- [ ] **1. `backend/app/schemas/game.py` (linie `23–34`):**
  - Dodaj mały schemat `DurationFactor(BaseModel)` z polami `label: str` i `impact_minutes: float`.
  - W `DurationPredictionResponse` dopisz pola: `interval_low_minutes: int | None = None`, `interval_high_minutes: int | None = None`, `conformal_coverage: float | None = None`, `was_clamped: bool = False`, `baseline_minutes: float | None = None`, `factors: list[DurationFactor] = []`.
- [ ] **2. `backend/scripts/train_duration_model.py`:**
  - Rozszerz wydruki konsolowe o `RMSE`, `MAPE`, `r2_log`, rozrzut `mean ± SD` z `GroupKFold(5)`, wyniki koszyków długości (`<=45m`, `46-120m`, `121-180m`, `>180m`), `temporal_holdout_2021`, krzywą LOOO (`0/5/10/15%`), top outlierów `real/box` oraz wynik `conformal_q` i przykładowy rozkład `factors` dla *Gwinta* i ciężkiego euro.
- [ ] **3. Uruchomienie i test na żywo:**
  - Odpal `train_duration_model.py` z `backend/.venv`.
  - Zrób `docker restart isi_api`.
  - Przetestuj `POST /api/games/{game_id}/predict-duration` (np. przez Swagger `http://localhost:8000/docs`) dla: *Catana*, *TI3*, krótkiego fillera (*Just One*) oraz gry z `2021+` (*Ark Nova* lub *Heat*) — sprawdź, czy suma `baseline_minutes` + `factors` zgadza się z predykcją i czy przedział Conformal ma sens.
- [ ] **4. Aktualizacja raportów:**
  - `docs/RAPORT_CZYSZCZENIA_DANYCH.md` -> zaktualizuj z `70` na `210` gier (`833 634 -> 213 292 / 204 320 offline`).
  - `docs/RAPORT_TRENOWANIA_MODELU.md` -> wpisz komplet tabel z Etapu 2, wynik porównania `ANFIS/TSK` vs `HGB`, `t` vs `log1p(t)`, holdout `2021+`, krzywą LOOO, audyt `real/box` oraz decyzję o Conformal i TreeSHAP.
  - Zacommituj gotową Fazę 2 na `main`.

---

## CZĘŚĆ C — Kolejne fazy do deadline'u `2027-01-13` (skrót operacyjny; szczegóły i czasy w `TODO.md`)

- [ ] **Faza 3 — Szlif Filaru I (EDA) i `/api/eda`:**
  - Popraw etykiety w `backend/app/services/eda_service.py` (linie `104`, `138`, `362`) i przycinanie wąsów w `plays_text_and_new_players_box` (linia `501`, `range=[0, 4.2]` lub wąsy `1.5 * IQR`).
  - Odśwież wykresy przez `run_eda.py` i dodaj endpointy `backend/app/api/eda.py`.
- [ ] **Faza 4 — Filar III (Rekomendator, konta widma, feedback czasu/EWMA):**
  - `backend/scripts/seed_test_users.py` (`15–20` użytkowników, `user_ratings` obecnie `0`).
  - `backend/app/services/recommender_service.py` -> `recommender_pipeline.joblib` (wektoryzacja `5 000` gier, fallbacki na `NULL`).
  - Rekomendator solo + `backend/scripts/eval_recommender.py` (maskowanie `20%` ocen -> `docs/RAPORT_REKOMENDATORA.md`).
  - Rekomendator grupowy (półka `game_copies`, *Novice Guard*, czarna lista mechanik, dyspersja kosinusowa, *Borda Count* vs *Least Misery*, konta widma, integracja czasu z Filaru II).
  - Cold Start onboarding, `backend/app/api/recommendations.py`, feedback `1–5` gwiazdek, feedback realnego czasu sesji i `EWMA-RMSE`.
- [ ] **Faza 5 — XAI dla rekomendacji:**
  - `backend/app/services/xai_service.py`: lokalny SHAP Waterfall + Global Feature Importance (zapis do `recommendations` / `recommendation_shap_values`).
  - Endpoint Koła Mechanik BGG (`10` grup z `mechanics.group_name`).
- [ ] **Faza 6 — Panel Admina / Pubu i `Wytyczne.pdf`:**
  - Import gry przez BGG ID/URL (`httpx` + `BGG_API_KEY`, nowa mechanika -> `"Other"`, przeliczenie wektora bez ponownego treningu).
  - Eksport/import JSON ze znacznikiem czasu.
  - Predykcja czasu gry wsadowo przez upload CSV + eksport wyników CSV (`Wytyczne.pdf` sekcja 3).
  - `backend/app/api/admin.py`.
- [ ] **Faza 7 — Docelowy Frontend (React 19 + Plotly, dark mode wg Figmy):**
  - Paleta `#141210` / `#1E1B18` / `#E0723A` / `#2FB67C`, lewy sidebar (`5` zakładek).
  - `GamesCatalog.jsx` (prawdziwe okładki `image_url`/`thumbnail_url`), `DurationModal.jsx` (Conformal + TreeSHAP + ukryty tryb ręczny), `TableLobby.jsx` (stolik + widma), SHAP Waterfall, `PlayerCard.jsx` (Koło Mechanik + Cold Start), `LabEDA.jsx`, `AdminPanel.jsx`.
- [ ] **Faza 8 — Testy `pytest`, weryfikacja E2E i dokumentacja końcowa:**
  - Testy Auth, Games, Predict-Duration (Conformal + TreeSHAP + CSV), Filaru III, JSON.
  - Pełny test E2E (Docker + `npm run lint` + `npm run build` + przeklik `5` zakładek).
  - Aktualizacja `README.md`, `Folder informacyjny/notatki.md` i końcowy commit na `main`.
