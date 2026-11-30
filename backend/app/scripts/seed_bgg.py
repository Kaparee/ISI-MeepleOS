import csv
from pathlib import Path
import html
import json
import re
import time
import xml.etree.ElementTree as ET
import os
import asyncio
from dotenv import load_dotenv
import requests

from app.core.database import AsyncSessionLocal, engine, Base
from sqlalchemy import select
from app.models.game import Game, Mechanic, Category

def get_top_bgg_ids(csv_path: Path, limit: int = 1000) -> list[int]:
    ranked_games = []
    with open (csv_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        for row in reader:
            id_tekst = row.get("id_bgg", "").strip()
            rank_tekst = row.get("rank", "").strip()
            if id_tekst and rank_tekst:
                try:
                    id_liczba = int(id_tekst)
                    rank_liczba = float(rank_tekst)
                    if rank_liczba > 0:
                        ranked_games.append((id_liczba, rank_liczba))
                except ValueError:
                    continue

    ranked_games.sort(key=lambda x: x[1])
    return [game_id for game_id, rank in ranked_games[:limit]]

def clean_text(text):
    if text:
        text = html.unescape(text)
        return re.sub(r'\s+', ' ', text).strip()
    return None

def safe_int(val, default=None):
    try:
        return int(val)
    except (ValueError, TypeError):
        return default

def safe_float(val, default=None, ndigits=2):
    try:
        res = float(val)
        return round(res, ndigits) if ndigits is not None else res
    except (ValueError, TypeError):
        return default

def parse_bgg_item(item):
    bgg_id = safe_int(item.get("id"))

    primary_name_elem = item.find("./name[@type='primary']")
    title = clean_text(primary_name_elem.get("value")) if primary_name_elem is not None else None

    polish_title = None
    versions_node = item.find("versions")
    if versions_node is not None:
        for version in versions_node.findall("item"):
            lang_link = version.find("./link[@type='language'][@value='Polish']")
            if lang_link is not None:
                canon = version.find("canonicalname")
                if canon is not None and canon.get("value"):
                    polish_title = clean_text(canon.get("value"))
                    break

    if not polish_title:
        for alt_name in item.findall("./name[@type='alternate']"):
            val = alt_name.get("value", "")
            if any(char in val for char in "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"):
                polish_title = clean_text(val)
                break

    min_player_elem = item.find("minplayers")
    min_player = safe_int(min_player_elem.get("value")) if min_player_elem is not None else None

    publisher_elem = item.find("./link[@type='boardgamepublisher']")
    publisher = clean_text(publisher_elem.get("value")) if publisher_elem is not None else None

    designer_elem = item.find("./link[@type='boardgamedesigner']")
    designer = clean_text(designer_elem.get("value")) if designer_elem is not None else None

    max_player_elem = item.find("maxplayers")
    max_player = safe_int(max_player_elem.get("value")) if max_player_elem is not None else None

    optimal_player = None
    poll_summary = item.find("./poll-summary[@name='suggested_numplayers']")
    if poll_summary is not None:
        best_with = poll_summary.find("./result[@name='bestwith']")
        if best_with is not None:
            match = re.search(r'\d+', best_with.get("value", ""))
            if match:
                optimal_player = safe_int(match.group(0))

    min_pt_elem = item.find("minplaytime")
    min_playtime = safe_int(min_pt_elem.get("value")) if min_pt_elem is not None else None

    max_pt_elem = item.find("maxplaytime")
    max_playtime = safe_int(max_pt_elem.get("value")) if max_pt_elem is not None else None

    opt_pt_elem = item.find("playingtime")
    optimal_playtime = safe_int(opt_pt_elem.get("value")) if opt_pt_elem is not None else None

    year_elem = item.find("yearpublished")
    year_published = safe_int(year_elem.get("value")) if year_elem is not None else None

    desc_elem = item.find("description")
    description = clean_text(desc_elem.text) if desc_elem is not None else None

    min_age_elem = item.find("minage")
    min_age = safe_int(min_age_elem.get("value")) if min_age_elem is not None else None

    community_min_age = None
    age_pool = item.find("./poll[@name='suggested_playerage']")
    if age_pool is not None:
        best_age = None
        max_votes = -1
        for res in age_pool.findall("./results/result"):
            votes = safe_int(res.get("numvotes"), 0)
            val_match = re.search(r'\d+', res.get("value", ""))
            age = safe_int(val_match.group(0)) if val_match else None
            if votes > max_votes and age is not None:
                max_votes = votes
                best_age = age
        if max_votes > 0:
            community_min_age  = best_age

    community_players_min = None
    community_players_max = None
    players_pool = item.find("./poll-summary[@name='suggested_numplayers']")
    if players_pool is not None:
        rec_res = players_pool.find("./result[@name='recommmendedwith']")
        if rec_res is not None:
            tekst = rec_res.get("value")
            bufor = re.findall(r'\d+', tekst)
            if len(bufor) >= 2:
                community_players_min = safe_int(bufor[0])
                community_players_max = safe_int(bufor[1])
            elif len(bufor) == 1:
                community_players_min = safe_int(bufor[0])
                community_players_max = safe_int(bufor[0])
    if community_players_min is None:
        community_players_min = min_player
        community_players_max = max_player

    img_elem = item.find("image")
    image_url = clean_text(img_elem.text) if img_elem is not None else None

    thumb_elem = item.find("thumbnail")
    thumbnail_url = clean_text(thumb_elem.text) if thumb_elem is not None else None

    text_heaviness = None
    lang_poll = item.find("./poll[@name='language_dependence']")
    if lang_poll is not None:
        best_level = None
        max_votes = -1
        for res in lang_poll.findall("./results/result"):
            votes = safe_int(res.get("numvotes"), 0)
            level = safe_int(res.get("level"))
            if votes > max_votes and level is not None:
                max_votes = votes
                best_level = level
        if max_votes > 0:
            text_heaviness = best_level

    is_expansion = (item.get("type") == "boardgameexpansion")
    parent_bgg_id = None
    if is_expansion:
        for link in item.findall("./link[@type='boardgameexpansion'][@inbound='true']"):
            parent_bgg_id = safe_int(link.get("id"))
            break

    tutorial_video_url_pl = None
    tutorial_video_url_eng = None
    videos_node = item.find("videos")
    if videos_node is not None:
        for vid in videos_node.findall("video"):
            if vid.get("category") == "instructional":
                lang = vid.get("language")
                link = vid.get("link")
                if lang == "Polish" and not tutorial_video_url_pl:
                    tutorial_video_url_pl = link
                elif lang == "English" and not tutorial_video_url_eng:
                    tutorial_video_url_eng = link

    weight = None
    bayes_avg = None
    stddev = None
    users_rated = None
    bgg_rank = None
    avg = None
    owned = None
    wishing = None
    wanting = None
    trading = None
    numcomments = None
    numweights = None
    shelf_of_shame_index = None

    ratings = item.find("./statistics/ratings")
    if ratings is not None:
        w_val = safe_float(ratings.find("averageweight").get("value")) if ratings.find("averageweight") is not None else None
        weight = w_val if (w_val is not None and w_val > 0.0) else None

        a_val = safe_float(ratings.find("average").get("value")) if ratings.find("average") is not None else None
        avg = a_val if (a_val is not None and a_val > 0.0) else None

        b_val = safe_float(ratings.find("bayesaverage").get("value")) if ratings.find("bayesaverage") is not None else None
        bayes_avg = b_val if (b_val is not None and b_val > 0.0) else None

        stddev = safe_float(ratings.find("stddev").get("value")) if ratings.find("stddev") is not None else None
        users_rated = safe_int(ratings.find("usersrated").get("value")) if ratings.find("usersrated") is not None else None

        owned = safe_int(ratings.find("owned").get("value")) if ratings.find("owned") is not None else None
        wishing = safe_int(ratings.find("wishing").get("value")) if ratings.find("wishing") is not None else None
        wanting = safe_int(ratings.find("wanting").get("value")) if ratings.find("wanting") is not None else None
        trading = safe_int(ratings.find("trading").get("value")) if ratings.find("trading") is not None else None

        numcomments = safe_int(ratings.find("numcomments").get("value")) if ratings.find("numcomments") is not None else None
        numweights = safe_int(ratings.find("numweights").get("value")) if ratings.find("numweights") is not None else None

        shelf_of_shame_index = None
        if owned and users_rated is not None and owned > 0:
            shelf_of_shame_index = round(max(0.0, 1.0 - (users_rated / owned)), 4)

        rank_elem = ratings.find("./ranks/rank[@type='subtype'][@name='boardgame']")
        if rank_elem is not None:
            bgg_rank = safe_int(rank_elem.get("value"))

    is_kickstarter = any(
        "Crowdfunding:" in (fam.get("value") or "")
        for fam in item.findall("./link[@type='boardgamefamily']")
    )


    mechanics = []
    for mech in item.findall("./link[@type='boardgamemechanic']"):
        mechanics.append({
            "bgg_id": safe_int(mech.get("id")),
            "name": clean_text(mech.get("value"))
        })

    categories = []
    for cat in item.findall("./link[@type='boardgamecategory']"):
        categories.append({
            "bgg_id": safe_int(cat.get("id")),
            "name": clean_text(cat.get("value"))
        })

    game_data = {
        "bgg_id": bgg_id,
        "title": title,
        "polish_title": polish_title,
        "parent_bgg_id": parent_bgg_id,
        "is_expansion": is_expansion,
        "text_heaviness": text_heaviness,
        "tutorial_video_url_pl": tutorial_video_url_pl,
        "tutorial_video_url_eng": tutorial_video_url_eng,
        "publisher": publisher,
        "designer": designer,
        "min_player": min_player,
        "max_player": max_player,
        "optimal_player": optimal_player,
        "community_players_min": community_players_min,
        "community_players_max": community_players_max,
        "min_age": min_age,
        "community_min_age": community_min_age,
        "min_playtime": min_playtime,
        "max_playtime": max_playtime,
        "optimal_playtime": optimal_playtime,
        "weight": weight,
        "bayes_avg": bayes_avg,
        "stddev": stddev,
        "bgg_rank": bgg_rank,
        "users_rated": users_rated,
        "year_published": year_published,
        "image_url": image_url,
        "thumbnail_url": thumbnail_url,
        "description": description,
        "owned": owned,
        "shelf_of_shame_index": shelf_of_shame_index,
        "average": avg,
        "wishing": wishing,
        "wanting": wanting,
        "trading": trading,
        "numcomments": numcomments,
        "numweights": numweights,
        "is_kickstarter": is_kickstarter,
        "mechanics": mechanics,
        "categories": categories,
    }

    return game_data

def pobierz_gry(top_ids, rozmiar_paczki):
    ilosc_gier = len(top_ids)
    sciezka_cache = Path(__file__).resolve().parents[1] / "bgg_cache" / "games" / f"top{ilosc_gier}_games.json"
    if sciezka_cache.exists():
        print(f"[CACHE] Plik {sciezka_cache} już istnieje! Pomijam pobieranie z sieci.")
        with open(sciezka_cache, "r", encoding="utf-8") as f:
            return json.load(f)

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    url = "https://boardgamegeek.com/xmlapi2/thing"
    headers = {"User-Agent": "MeepleOS/1.0"}
    api_key = os.getenv("BGG_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    start_time = time.perf_counter()

    try:
        wszystkie_gry = []
        lacznie_paczek = (len(top_ids) + rozmiar_paczki - 1) // rozmiar_paczki
        for i in range(0, len(top_ids), rozmiar_paczki):
            idx = (i // rozmiar_paczki) + 1

            paczka = top_ids[i: i + rozmiar_paczki]
            ids_param = ",".join(str(g_id) for g_id in paczka)
            params = {"id": ids_param, "stats": "1", "versions": "1", "videos": "1", "type": "boardgame"}
            print(f"[{idx}/{lacznie_paczek}] Pobieram paczkę gier: {ids_param}")

            response = None
            for attempt in range(1, 5):
                time.sleep(4)
                response = requests.get(url, headers=headers, params=params, timeout=30)
                print("Response: ", response.status_code)
                if response.status_code == 200:
                    break
                if response.status_code == 202:
                    print(f"[202] BGG przygotowuje paczkę (próba {attempt}/4), czekam 5s...")
                    time.sleep(5)
                elif response.status_code == 429:
                    print(f"[429] Rate limit BGG (próba {attempt}/4), czekam 15s...")
                    time.sleep(15)
                else:
                    response.raise_for_status()

            if response is None or response.status_code != 200:
                raise RuntimeError(f"Nie udało się pobrać paczki {idx}/{lacznie_paczek} (HTTP {getattr(response, 'status_code', 'brak')}).")

            print("--- Wczytywanie i parsowanie ---")
            root = ET.fromstring(response.text)
            for item in root.findall("item"):
                parsed_game = parse_bgg_item(item)
                wszystkie_gry.append(parsed_game)
                print(f"[PARSER] Pobrano: {parsed_game['title']} (ID: {parsed_game['bgg_id']})")

        sciezka_cache.parent.mkdir(parents=True, exist_ok=True)

        with open(sciezka_cache, "w", encoding="utf-8") as f:
            json.dump(wszystkie_gry, f, indent=2, ensure_ascii=False)

        end_time = time.perf_counter()
        total_time = end_time - start_time
        print(f"Czas wykonania: {total_time:.2f} sekund")
        print(f"[ZAPISANO] Zapisano zbiorczy plik cache: {sciezka_cache}")
        return wszystkie_gry

    except Exception as ex:
        print(f"Coś poszło nie tak: {ex}")
        raise

async def seed_database(games_data: list[dict]):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        result_m = await session.execute(select(Mechanic))
        existing_mechanics: dict[int, Mechanic] = {m.bgg_id: m for m in result_m.scalars().all()}

        result_c = await session.execute(select(Category))
        existing_categories: dict[int, Category] = {c.bgg_id: c for c in result_c.scalars().all()}

        result_g = await session.execute(select(Game.bgg_id))
        existing_game_ids: set[int] = set(result_g.scalars().all())

        print(f"[BAZA] W bazie jest już: {len(existing_game_ids)} gier, {len(existing_mechanics)} mechanik, {len(existing_categories)} kategorii.")

        sciezka_data = Path(__file__).resolve().parents[2] / "data"
        mechanics_csv = sciezka_data / "mechanic.csv"
        categories_csv = sciezka_data / "category.csv"

        if mechanics_csv.exists():
            with open(mechanics_csv, "r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    m_id = int(row["id_mechanic"])
                    name = row["mechanic"].strip()
                    if m_id not in existing_mechanics:
                        nowa_m = Mechanic(bgg_id=m_id, name=name)
                        session.add(nowa_m)
                        existing_mechanics[m_id] = nowa_m

        if categories_csv.exists():
            with open(categories_csv, "r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    c_id = int(row["id_category"])
                    name = row["category"].strip()
                    if c_id not in existing_categories:
                        nowa_c = Category(bgg_id=c_id, name=name)
                        session.add(nowa_c)
                        existing_categories[c_id] = nowa_c

        nowe_gry_count = 0

        for g in games_data:
            bgg_id = g["bgg_id"]
            if bgg_id in existing_game_ids:
                continue

            mechaniki_dla_gry = []
            seen_m = set()
            for m_data in g.get("mechanics", []):
                m_id = m_data.get("bgg_id")
                if not m_id or m_id in seen_m:
                    continue
                seen_m.add(m_id)
                if m_id not in existing_mechanics:
                    nowa_m = Mechanic(bgg_id=m_id, name=m_data["name"])
                    session.add(nowa_m)
                    existing_mechanics[m_id] = nowa_m
                mechaniki_dla_gry.append(existing_mechanics[m_id])

            kategorie_dla_gry = []
            seen_c = set()
            for c_data in g.get("categories", []):
                c_id = c_data.get("bgg_id")
                if not c_id or c_id in seen_c:
                    continue
                seen_c.add(c_id)
                if c_id not in existing_categories:
                    nowa_c = Category(bgg_id=c_id, name=c_data["name"])
                    session.add(nowa_c)
                    existing_categories[c_id] = nowa_c
                kategorie_dla_gry.append(existing_categories[c_id])

            nowa_gra = Game(
                bgg_id=bgg_id,
                title=g["title"],
                polish_title=g.get("polish_title"),
                is_expansion=g.get("is_expansion", False),
                text_heaviness=g.get("text_heaviness"),
                tutorial_video_url_pl=g.get("tutorial_video_url_pl"),
                tutorial_video_url_eng=g.get("tutorial_video_url_eng"),
                publisher=g.get("publisher"),
                designer=g.get("designer"),
                min_player=g.get("min_player"),
                max_player=g.get("max_player"),
                optimal_player=g.get("optimal_player"),
                community_players_min=g.get("community_players_min"),
                community_players_max=g.get("community_players_max"),
                min_age=g.get("min_age"),
                community_min_age=g.get("community_min_age"),
                min_playtime=g.get("min_playtime"),
                max_playtime=g.get("max_playtime"),
                optimal_playtime=g.get("optimal_playtime"),
                weight=g.get("weight"),
                bayes_avg=g.get("bayes_avg"),
                stddev=g.get("stddev"),
                bgg_rank=g.get("bgg_rank"),
                users_rated=g.get("users_rated"),
                year_published=g.get("year_published"),
                image_url=g.get("image_url"),
                thumbnail_url=g.get("thumbnail_url"),
                description=g.get("description"),
                owned=g.get("owned"),
                shelf_of_shame_index=g.get("shelf_of_shame_index"),
                average=g.get("average"),
                wishing=g.get("wishing"),
                wanting=g.get("wanting"),
                trading=g.get("trading"),
                numcomments=g.get("numcomments"),
                numweights=g.get("numweights"),
                is_kickstarter=g.get("is_kickstarter", False),
                mechanics=mechaniki_dla_gry,
                categories=kategorie_dla_gry,
            )

            session.add(nowa_gra)
            existing_game_ids.add(bgg_id)
            nowe_gry_count += 1

        await session.commit()
        print(f"[SUKCES] Zapisano do bazy {nowe_gry_count} nowych gier!")


if __name__ == "__main__":
    ile_gier = 2000
    cache_top = Path(__file__).resolve().parents[1] / "bgg_cache" / "games" / f"top{ile_gier}_games.json"
    sciezka_csv = Path(__file__).resolve().parents[3] / "dane_kaggle" / "game.csv"
    if not sciezka_csv.exists():
        sciezka_csv = Path(__file__).resolve().parents[2] / "data" / "game.csv"

    gry = None
    rozmiar_paczki = 20

    if cache_top.exists():
        print(f"[CACHE] Ładuję gry bezpośrednio z {cache_top}...")
        with open(cache_top, "r", encoding="utf-8") as f:
            gry = json.load(f)
    elif cache_top.exists():
        print(f"[REFRESH] Odświeżam dane z BGG API dla ID zapisanych w {cache_top}...")
        with open(cache_top, "r", encoding="utf-8") as f:
            stare_gry = json.load(f)
        top_ids = [g["bgg_id"] for g in stare_gry if g.get("bgg_id")]
        gry = pobierz_gry(top_ids, rozmiar_paczki)
    elif sciezka_csv.exists():
        top_ids = get_top_bgg_ids(sciezka_csv, limit=ile_gier)
        gry = pobierz_gry(top_ids, rozmiar_paczki)
    else:
        print(f"[BŁĄD] Brak pliku cache ({cache_top}) oraz brak pliku {sciezka_csv}.")

    if gry:
        asyncio.run(seed_database(gry))
    else:
        print("[BŁĄD] Nie pobrano gier – przerywam seedowanie.")