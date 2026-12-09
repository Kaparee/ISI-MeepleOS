import { useEffect, useState } from "react";
import { fetchCurrentUser } from "./api/auth";
import AuthForm from "./components/AuthForm";
import Profile from "./components/Profile";
import GamesCatalog from "./components/GamesCatalog.jsx";

const TOKEN_STORAGE_KEY = "isi_access_token";

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_STORAGE_KEY));
  const [user, setUser] = useState(null);
  const [sessionError, setSessionError] = useState("");
  const [activeTab, setActiveTab] = useState("catalog")

  useEffect(() => {
    if (!token) return;

    let cancelled = false;

    fetchCurrentUser(token)
      .then((profile) => {
        if (!cancelled) {
          setUser(profile);
          setSessionError("");
        }
      })
      .catch((err) => {
        if (cancelled) return;
        localStorage.removeItem(TOKEN_STORAGE_KEY);
        setToken(null);
        setUser(null);
        setSessionError(
          err.status === 401
            ? "Sesja wygasła. Zaloguj się ponownie."
            : "Nie udało się połączyć z API (sprawdź czy backend działa na porcie 8000)."
        );
      });

    return () => {
      cancelled = true;
    };
  }, [token]);

  function handleLoginSuccess(newToken) {
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken);
    setSessionError("");
    setToken(newToken);
  }

  function handleLogout() {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(null);
    setSessionError("");
  }

  const loadingProfile = Boolean(token) && user === null;

  return (
    <div className="min-vh-100">
      {user && (
        <header className="topbar sticky-top mb-4">
          <div className="container d-flex flex-wrap align-items-center justify-content-between gap-3" style={{ maxWidth: "1140px" }}>
            <div className="d-flex align-items-center gap-4">
              <span className="fw-bold fs-5 tracking-tight">MeepleOS</span>
              <nav className="d-flex gap-3">
                <button
                  type="button"
                  className={`topbar-tab ${activeTab === "catalog" ? "is-active" : ""}`}
                  onClick={() => setActiveTab("catalog")}
                >
                  Katalog gier
                </button>
                <button
                  type="button"
                  className={`topbar-tab ${activeTab === "profile" ? "is-active" : ""}`}
                  onClick={() => setActiveTab("profile")}
                >
                  Profil
                </button>
              </nav>
            </div>

            <div className="d-flex align-items-center gap-3 py-2">
              <span className="small text-muted d-none d-sm-inline">
                {user.nickname || user.email}
              </span>
              <button
                type="button"
                className="btn btn-sm btn-outline-secondary"
                onClick={handleLogout}
              >
                Wyloguj
              </button>
            </div>
          </div>
        </header>
      )}

      <main className={`container ${user ? "pb-5" : "py-5"}`} style={{ maxWidth: user ? "1140px" : "460px" }}>
        {!user && (
          <div className="text-center mb-4">
            <h2 className="fw-bold mb-1">MeepleOS</h2>
            <p className="text-muted small mb-0">Katalog gier planszowych i estymacja czasu partii</p>
          </div>
        )}

        {sessionError && (
          <div className="alert alert-warning py-2">{sessionError}</div>
        )}

        {loadingProfile ? (
          <div className="bg-white border rounded-3 p-4 text-center">
            <div className="spinner-border text-secondary mx-auto mb-2" role="status" />
            <div className="text-muted small">Ładowanie profilu...</div>
          </div>
        ) : user ? (
          activeTab === "catalog" ? (
            <GamesCatalog />
          ) : (
            <div className="mx-auto" style={{ maxWidth: "600px" }}>
              <Profile user={user} onLogout={handleLogout} />
            </div>
          )
        ) : (
          <AuthForm onLoginSuccess={handleLoginSuccess} />
        )}
      </main>
    </div>
  );
}
