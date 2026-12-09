import {useEffect, useState} from "react"
import {fetchGames, predictGameDuration} from "../api/games"

export default function GamesCatalog(){
    const [search, setSearch] = useState("")
    const [onlyAvailable, setOnlyAvailable] = useState(false)
    const [page, setPage] = useState(1)
    const [pageInput, setPageInput] = useState("1")
    const [gamesData, setGamesData] = useState({items: [], total: 0, total_pages: 0})
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState("")

    const [selectedGame, setSelectedGame] = useState(null)
    const [playersCount, setPlayersCount] = useState(4)
    const [newPlayersCount, setNewPlayersCount] = useState(0)
    const [prediction, setPrediction] = useState(null)
    const [predictLoading, setPredictLoading] = useState(false)
    const [predictError, setPredictError] = useState("")

    function goToPage(nextPage) {
        setPage(nextPage)
        setPageInput(String(nextPage))
    }

    useEffect(() => {
        let cancelled = false;
        setLoading(true)
        setError("")

        const timerId = setTimeout(() => {
            fetchGames({ search, onlyAvailable, page, pageSize: 12 })
                .then((data) => {
                    if (!cancelled) {setGamesData(data)}
                })
                .catch(err => {
                    if (!cancelled) {setError(err.message || "Nie udało się pobrać gier")}
                })
                .finally(() => {
                    if (!cancelled) {setLoading(false)}
                })
        }, 250)
        return () => {
            cancelled = true
            clearTimeout(timerId)
        };
    }, [search, onlyAvailable, page])

   function handleSelectGame(game) {
        setSelectedGame(game)
        setPrediction(null)
        setPredictError("")

        setPlayersCount(game.min_player ? Math.max(game.min_player, Math.min(4, game.max_player || 4)) : 4)
        setNewPlayersCount(0)
        window.scrollTo({ top: 0, behavior: "smooth" })
    }

    async function handlePredictSubmit(e) {
        e.preventDefault()
        setPredictLoading(true)
        setPredictError("")

        try {
            const data = await predictGameDuration(selectedGame.id, {playersCount, newPlayersCount})
            setPrediction(data)
        } catch (err) {
            setPredictError(err.message || "Nie udało się policzyć przybliżonego czasu rozgrywki")
        } finally {
            setPredictLoading(false)
        }
    }

    return (
        <div>
            <div className={"d-flex flex-wrap align-items-center justify-content-between gap-3 mb-4"}>
                <div className={"d-flex flex-wrap align-items-center gap-3 flex-grow-1"}>
                    <div style={{ minWidth: "240px", maxWidth: "420px", flex: "1 1 280px" }}>
                        <input
                            type="text"
                            className="form-control bg-white"
                            placeholder="Szukaj po tytule..."
                            value={search}
                            onChange={(e) => {setSearch(e.target.value); goToPage(1)}}
                        />
                    </div>
                    <div className={"form-check form-switch mb-0"}>
                        <input
                            type="checkbox"
                            className={"form-check-input"}
                            id={"onlyAvailableCheck"}
                            checked={onlyAvailable}
                            onChange={(e) => {setOnlyAvailable(e.target.checked); goToPage(1)}}
                        />
                        <label htmlFor={"onlyAvailableCheck"} className={"form-check-label small"}>
                            Tylko dostępne w pubie
                        </label>
                    </div>
                </div>
                <div className={"small text-muted"}>
                    {loading ? "Ładowanie..." : `${gamesData.total} pozycji`}
                </div>
            </div>

            {error && <div className="alert alert-danger py-2">{error}</div>}
            {!loading && !error && gamesData.items.length === 0 && (
                <div className={"bg-white border rounded-3 p-4 text-center text-muted mb-4"}>
                    Brak gier pasujących do wyszukiwania.
                </div>
            )}

            {selectedGame && (
                <div className={"calc-panel p-3 p-md-4 mb-4"}>
                    <div className={"d-flex justify-content-between align-items-start gap-3 mb-3"}>
                        <div>
                            <div className={"small text-muted"}>Szacowanie czasu partii</div>
                            <h5 className={"fw-semibold mb-0"}>{selectedGame.title}</h5>
                        </div>
                        <button
                            type={"button"}
                            className={"btn btn-sm btn-outline-secondary"}
                            onClick={() => setSelectedGame(null)}
                        >
                            Zamknij
                        </button>
                    </div>

                    {predictError && <div className={"alert alert-danger py-2 mb-3"}>{predictError}</div>}

                    <form onSubmit={handlePredictSubmit} className={"row g-2 align-items-end"}>
                        <div className={"col-6 col-md-4 col-lg-3"}>
                            <label htmlFor={"calcPlayersCount"} className={"form-label small text-muted mb-1"}>
                                Gracze przy stole
                            </label>
                            <input
                                id={"calcPlayersCount"}
                                type="number"
                                className={"form-control"}
                                min={1}
                                max={20}
                                value={playersCount}
                                onChange={(e) => {
                                    const val = Number(e.target.value)
                                    setPlayersCount(val)
                                    if (newPlayersCount > val) setNewPlayersCount(val)
                                }}
                            />
                        </div>
                        <div className={"col-6 col-md-4 col-lg-3"}>
                            <label htmlFor={"calcNewPlayersCount"} className={"form-label small text-muted mb-1"}>
                                W tym nowi w tę grę
                            </label>
                            <input
                                id={"calcNewPlayersCount"}
                                type="number"
                                className={"form-control"}
                                min={0}
                                max={playersCount}
                                value={newPlayersCount}
                                onChange={(e) => setNewPlayersCount(Number(e.target.value))}
                            />
                        </div>
                        <div className={"col-12 col-md-4 col-lg-3"}>
                            <button
                                type={"submit"}
                                className={"btn btn-accent w-100"}
                                disabled={predictLoading || playersCount < 1}
                            >
                                {predictLoading ? "Liczenie..." : "Policz realny czas"}
                            </button>
                        </div>
                    </form>

                    {prediction && (
                        <div className={"mt-4 pt-3 border-top"}>
                            <div className={"calc-stats mb-2"}>
                                <div className={"calc-stat"}>
                                    <div className={"calc-stat-label"}>Przewidywany czas</div>
                                    <div className={"calc-stat-value is-highlight"}>
                                        {prediction.predicted_duration_minutes} min
                                    </div>
                                </div>
                                <div className={"calc-stat"}>
                                    <div className={"calc-stat-label"}>Czas z pudełka</div>
                                    <div className={"calc-stat-value"}>{prediction.base_time} min</div>
                                </div>
                                <div className={"calc-stat"}>
                                    <div className={"calc-stat-label"}>Różnica / mnożnik</div>
                                    <div className={"calc-stat-value d-flex align-items-center gap-2"}>
                                        <span>
                                            {prediction.delta_minutes > 0 ? `+${prediction.delta_minutes}` : prediction.delta_minutes} min
                                        </span>
                                        <span className={"calc-ratio-tag"}>{prediction.predicted_ratio}x</span>
                                    </div>
                                </div>
                            </div>
                            <div className={`calc-verdict ${prediction.will_extend ? "is-extend" : "is-ok"}`}>
                                {prediction.will_extend
                                    ? "Przy tym składzie partia najpewniej przeciągnie się ponad czas z pudełka."
                                    : "Czas rozgrywki powinien zmieścić się w okolicach deklaracji wydawcy."}
                            </div>
                        </div>
                    )}
                </div>
            )}

            <div className={"row row-cols-1 row-cols-sm-2 row-cols-lg-3 row-cols-xl-4 g-3"}>
                {gamesData.items.map((game) => (
                    <div key={game.id} className={"col"}>
                        <div className={`game-card h-100 d-flex flex-column ${selectedGame?.id === game.id ? "is-selected" : ""}`}>
                            <div className={"game-thumb-wrap"}>
                                {game.thumbnail_url ? (
                                    <img src={game.thumbnail_url} alt={game.title} />
                                ) : (
                                    <span className={"small text-muted"}>Brak okładki</span>
                                )}
                            </div>
                            <div className={"p-3 d-flex flex-column flex-grow-1"}>
                                <h6 className={"fw-semibold mb-1"} title={game.title}>{game.title}</h6>
                                {game.polish_title && (
                                    <div className={"text-muted small mb-2"}>{game.polish_title}</div>
                                )}
                                <div className={"game-meta mb-3"}>
                                    {game.min_player ?? "?"}–{game.max_player ?? "?"} gr. · {game.optimal_playtime ?? "—"} min · waga {game.weight ?? "—"}
                                </div>
                                <div className={"mt-auto d-flex align-items-center justify-content-between gap-2 pt-2 border-top"}>
                                    <span className={`stock-pill ${game.available_copies > 0 ? "in-stock" : "out-of-stock"}`}>
                                        <span className={"stock-dot"} />
                                        {game.available_copies > 0 ? `${game.available_copies} na półce` : "Brak w pubie"}
                                    </span>
                                    <button
                                        type={"button"}
                                        className={"btn btn-outline-dark btn-sm"}
                                        onClick={() => handleSelectGame(game)}
                                    >
                                        Czas gry
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                ))}
            </div>

            <div className={"d-flex justify-content-center gap-2 align-items-center mt-4 pt-2"}>
                <button
                    type="button"
                    className={"btn bg-white border btn-sm px-3"}
                    disabled={page <= 1 || loading}
                    onClick={() => goToPage(page - 1)}
                >
                    &#8592;
                </button>
                <span className={"text-muted small d-flex align-items-center gap-2"}>
                    Strona
                    <input
                        type="number"
                        className={"form-control form-control-sm text-center bg-white"}
                        style={{width: "64px"}}
                        min={1}
                        max={gamesData.total_pages || 1}
                        value={pageInput}
                        onChange={(e) => {
                            const raw = e.target.value
                            setPageInput(raw)
                            if (raw.trim() === "") return
                            const val = Number(raw)
                            if (Number.isInteger(val) && val >= 1 && val <= (gamesData.total_pages || 1)) {
                                setPage(val)
                            }
                        }}
                        onBlur={() => setPageInput(String(page))}
                    />
                    z {gamesData.total_pages || 1}
                </span>
                <button
                    type="button"
                    className={"btn bg-white border btn-sm px-3"}
                    disabled={page >= gamesData.total_pages || loading}
                    onClick={() => goToPage(page + 1)}
                >
                    &#8594;
                </button>
            </div>
        </div>
    )

}