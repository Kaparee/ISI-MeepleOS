import os
import time
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import pandas as pd
import requests
from dotenv import load_dotenv

CACHE_DIR = Path(__file__).resolve().parents[1] / "bgg_cache"
RAW_PLAYS_DIR = CACHE_DIR / "plays"
RAW_JSON_PLAYS_DIR = RAW_PLAYS_DIR / "json"
CLEAN_PLAYS_DIR = CACHE_DIR / "bgg_plays"


def safe_int(val, default=None):
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def parse_play_element(play_node, default_bgg_id: int | None = None) -> dict | None:
    item_node = play_node.find("item")
    bgg_id = safe_int(item_node.get("objectid")) if item_node is not None else default_bgg_id

    player_nodes = play_node.findall("./players/player")
    players_count = len(player_nodes)
    new_count = sum(1 for p in player_nodes if p.get("new") == "1")
    new_ratio = round(new_count / players_count, 2) if players_count > 0 else 0.0

    return {
        "play_id": safe_int(play_node.get("id")),
        "date": play_node.get("date"),
        "bgg_id": bgg_id,
        "length": safe_int(play_node.get("length"), 0),
        "incomplete": safe_int(play_node.get("incomplete"), 0),
        "players_count": players_count,
        "new_players_count": new_count,
        "new_players_ratio": new_ratio,
    }


def konwertuj_stare_xml_na_json():
    xml_files = list(RAW_PLAYS_DIR.glob("*_rozgrywki.xml"))
    if not xml_files:
        return

    skonwertowano = 0
    for xml_path in xml_files:
        bgg_id_str = xml_path.name.split("_")[0]
        bgg_id = safe_int(bgg_id_str)
        json_path = RAW_JSON_PLAYS_DIR / f"{bgg_id}_rozgrywki.json"

        if json_path.exists():
            continue

        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            partie = []
            for play in root.findall("play"):
                parsed = parse_play_element(play, default_bgg_id=bgg_id)
                if parsed:
                    partie.append(parsed)

            with open(json_path, mode="w", encoding="utf-8") as f:
                json.dump(partie, f, indent=2, ensure_ascii=False)

            print(f"Skonwertowano XML -> JSON: {xml_path.name} -> {json_path.name} ({len(partie)} partii)")
            skonwertowano += 1
        except Exception as e:
            print(f"Błąd konwersji {xml_path.name}: {e}")

    if skonwertowano > 0:
        print(f"Łącznie skonwertowano {skonwertowano} plików XML na JSON.\n")


def pobierz_rozgrywki_bgg(bgg_id: int, ilosc_stron: int = 10, force_refresh: bool = False) -> Path:
    load_dotenv()
    RAW_JSON_PLAYS_DIR.mkdir(parents=True, exist_ok=True)
    plik_json = RAW_JSON_PLAYS_DIR / f"{bgg_id}_rozgrywki.json"

    istniejace_partie = []
    if plik_json.exists() and not force_refresh:
        try:
            with open(plik_json, mode="r", encoding="utf-8") as f:
                istniejace_partie = json.load(f)
        except Exception:
            istniejace_partie = []

    juz_pobrane_strony = len(istniejace_partie) // 100

    if juz_pobrane_strony >= ilosc_stron and not force_refresh:
        print(f"Pominięto (komplet {len(istniejace_partie)} partii w JSON): {plik_json.name}")
        return plik_json

    start_strona = 1 if force_refresh else (juz_pobrane_strony + 1)
    if start_strona > 1:
        print(f"\nDociąganie partii dla gry ID: {bgg_id} (strony {start_strona}-{ilosc_stron}, w cache jest {len(istniejace_partie)})...")
    else:
        print(f"\nPobieranie {ilosc_stron} stron dla gry ID: {bgg_id}...")
        istniejace_partie = []

    url = "https://boardgamegeek.com/xmlapi2/plays"
    headers = {"User-Agent": "MeepleOS/1.0"}
    api_key = os.getenv("BGG_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    znane_play_ids = {p["play_id"] for p in istniejace_partie if "play_id" in p}
    nowe_pobrane = 0

    for strona in range(start_strona, ilosc_stron + 1):
        print(f"  Pobieranie: ID {bgg_id} (strona {strona}/{ilosc_stron})...")
        params = {"id": bgg_id, "subtype": "boardgame", "page": strona}
        time.sleep(2)

        while True:
            response = requests.get(url, headers=headers, params=params)
            if response.status_code == 200:
                break
            elif response.status_code == 202:
                print(f"  Kolejkowanie BGG dla strony {strona}, czekam 4s...")
                time.sleep(4)
            else:
                response.raise_for_status()

        strona_root = ET.fromstring(response.content)
        play_nodes = strona_root.findall("play")

        if not play_nodes:
            print(f"  Brak kolejnych partii na stronie {strona}. Gra nie ma więcej wpisów na BGG.")
            break

        for play in play_nodes:
            parsed = parse_play_element(play, default_bgg_id=bgg_id)
            if parsed and parsed["play_id"] not in znane_play_ids:
                istniejace_partie.append(parsed)
                znane_play_ids.add(parsed["play_id"])
                nowe_pobrane += 1

    with open(plik_json, mode="w", encoding="utf-8") as f:
        json.dump(istniejace_partie, f, indent=2, ensure_ascii=False)

    if nowe_pobrane > 0:
        print(f"Zaktualizowano: {plik_json.name} (+{nowe_pobrane} nowych, łącznie {len(istniejace_partie)} partii)\n")
    else:
        print(f"Zapisano {len(istniejace_partie)} partii: {plik_json.name}\n")

    return plik_json


def load_games_metadata() -> dict[int, dict]:
    games_json = CACHE_DIR / "games" / "top1000_games.json"
    if not games_json.exists():
        raise FileNotFoundError(f"Nie znaleziono pliku cache: {games_json}")

    with open(games_json, mode="r", encoding="utf-8") as f:
        games_list = json.load(f)

    games_dict = {}
    for g in games_list:
        bgg_id = g.get("bgg_id")
        base_time = g.get("optimal_playtime")
        if not base_time or base_time <= 0:
            min_p = g.get("min_playtime") or 0
            max_p = g.get("max_playtime") or 0
            base_time = (min_p + max_p) // 2 if (min_p + max_p) > 0 else 60

        games_dict[bgg_id] = {
            "title": g.get("title"),
            "weight": float(g["weight"]) if g.get("weight") is not None else None,
            "text_heaviness": g.get("text_heaviness"),
            "base_time": base_time,
            "min_player": g.get("min_player") or 1,
            "max_player": g.get("max_player") or 99,
        }

    return games_dict


def parsuj_i_oczysc_rozgrywki(json_files: list[Path], games_meta: dict[int, dict]) -> pd.DataFrame:
    stats = {
        "total_parsed": 0,
        "rejected_incomplete": 0,
        "rejected_zero_length": 0,
        "rejected_outliers": 0,
        "rejected_players_count": 0,
        "rejected_unknown_game": 0,
        "accepted": 0,
    }

    cleaned_rows = []

    for file_path in json_files:
        try:
            with open(file_path, mode="r", encoding="utf-8") as f:
                plays_list = json.load(f)
        except Exception as e:
            print(f"Błąd czytania {file_path.name}: {e}")
            continue

        for play in plays_list:
            stats["total_parsed"] += 1

            if play.get("incomplete") != 0:
                stats["rejected_incomplete"] += 1
                continue

            real_length = play.get("length", 0)
            if real_length == 0:
                stats["rejected_zero_length"] += 1
                continue

            if real_length < 15 or real_length > 360:
                stats["rejected_outliers"] += 1
                continue

            bgg_id = play.get("bgg_id")
            game = games_meta.get(bgg_id)
            if not game:
                stats["rejected_unknown_game"] += 1
                continue

            players_count = play.get("players_count", 0)
            min_pl = game["min_player"]
            max_pl = game["max_player"]

            if not (min_pl <= players_count <= max_pl):
                stats["rejected_players_count"] += 1
                continue

            weight = game["weight"]
            text_heaviness = game["text_heaviness"]
            base_time = game["base_time"]
            paralysis_ratio = round(real_length / base_time, 4) if base_time else 1.0

            cleaned_rows.append({
                "play_id": play.get("play_id"),
                "date": play.get("date"),
                "bgg_id": bgg_id,
                "game_title": game["title"],
                "weight": weight,
                "players_count": players_count,
                "new_players_count": play.get("new_players_count", 0),
                "new_players_ratio": play.get("new_players_ratio", 0.0),
                "text_heaviness": text_heaviness,
                "base_time": base_time,
                "real_length": real_length,
                "paralysis_ratio": paralysis_ratio,
            })
            stats["accepted"] += 1

    print("\n" + "=" * 55)
    print("              RAPORT CZYSZCZENIA DANYCH            ")
    print("=" * 55)
    print(f"Łącznie sparsowanych partii:          {stats['total_parsed']}")
    print(f"- Odrzucono (nieukończone):           {stats['rejected_incomplete']}")
    print(f"- Odrzucono (czas = 0):               {stats['rejected_zero_length']}")
    print(f"- Odrzucono (outliery <15/>360 min):  {stats['rejected_outliers']}")
    print(f"- Odrzucono (błędna liczba graczy):   {stats['rejected_players_count']}")
    print("-" * 55)
    print(f"Zaakceptowane rekordy treningowe:     {stats['accepted']}")
    print("=" * 55 + "\n")

    return pd.DataFrame(cleaned_rows)


def przetworz_rozgrywki(bgg_ids: list[int] = [13], ilosc_stron: int = 10, force_refresh: bool = False) -> pd.DataFrame:
    CLEAN_PLAYS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Konwertujemy stare pliki XML jeśli istnieją
    konwertuj_stare_xml_na_json()

    # 2. Pobieramy brakujące gry do formatu JSON
    wszystkie_pliki_json = []
    for g_id in bgg_ids:
        plik_json = pobierz_rozgrywki_bgg(bgg_id=g_id, ilosc_stron=ilosc_stron, force_refresh=force_refresh)
        wszystkie_pliki_json.append(plik_json)

    # 3. Czyścimy i transformujemy JSON-y do training_plays.csv
    games_meta = load_games_metadata()
    df = parsuj_i_oczysc_rozgrywki(wszystkie_pliki_json, games_meta)

    if not df.empty:
        output_csv = CLEAN_PLAYS_DIR / "training_plays.csv"
        df.to_csv(output_csv, index=False, encoding="utf-8")
        print(f"Zapisano wyczyszczony dataset CSV do: {output_csv}")
    else:
        print("Brak rekordów spełniających kryteria filtrów.")

    return df


def pobierz_reprezentatywne_gry(n_na_trudnosc: int = 4) -> list[int]:
    games_json = CACHE_DIR / "games" / "top1000_games.json"
    with open(games_json, mode="r", encoding="utf-8") as f:
        games = json.load(f)

    koszyki = [
        (1.0, 1.5, "Bardzo lekkie (1.0 - 1.5)"),
        (1.5, 2.2, "Lekkie / Rodzinne (1.5 - 2.2)"),
        (2.2, 3.0, "Średnie (2.2 - 3.0)"),
        (3.0, 3.8, "Średnio-ciężkie (3.0 - 3.8)"),
        (3.8, 5.0, "Ciężkie (3.8 - 5.0)")
    ]

    wybrane_id = []
    print("\n" + "=" * 60)
    print("      DOBÓR GIER DO PRÓBKOWANIA WARSTWOWEGO     ")
    print("=" * 60)

    for min_w, max_w, nazwa in koszyki:
        kandydaci = [
            g for g in games
            if g.get("weight") is not None
            and min_w <= g["weight"] < max_w
            and not g.get("is_expansion", False)
        ]

        kandydaci.sort(key=lambda x: x.get("users_rated") or 0, reverse=True)
        top_gry = kandydaci[:n_na_trudnosc]

        print(f"\n{nazwa}")
        for g in top_gry:
            print(f"  ID: {g['bgg_id']:<6} | {g['title']:<25} (Waga: {g['weight']}, Ocen: {g.get('users_rated', 0)})")
            wybrane_id.append(g["bgg_id"])

    print("=" * 60 + "\n")
    return wybrane_id


if __name__ == "__main__":
    start_time = time.perf_counter()
    wybrane_gry = pobierz_reprezentatywne_gry(n_na_trudnosc=5)
    df = przetworz_rozgrywki(bgg_ids=wybrane_gry, ilosc_stron=20, force_refresh=False)
    end_time = time.perf_counter()
    total_time = end_time - start_time
    print(f"Czas wykonania: {total_time:.2f} sekund")
