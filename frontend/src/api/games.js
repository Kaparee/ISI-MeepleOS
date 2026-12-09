import {apiRequest} from "./client.js";

export async function fetchGames({ search = "", onlyAvailable = false, page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({"page": String(page), "page_size":String(pageSize), "only_available":String(onlyAvailable)});
    if (search && search.trim()) {
        params.set("search", search.trim())
    }
    return apiRequest("/games?" + params.toString())
}

export async function predictGameDuration(gameId, {playersCount, newPlayersCount}) {
    return apiRequest("/games/" + gameId + "/predict-duration", {
        method:"POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({"players_count": playersCount, "new_players_count": newPlayersCount})
    })
}