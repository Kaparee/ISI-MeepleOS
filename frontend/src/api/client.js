const API_BASE_URL = "http://127.0.0.1:8000/api";

function parseErrorMessage(data, fallback) {
  if (!data || !data.detail) return fallback;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((err) => {
        const field = Array.isArray(err.loc) ? err.loc[err.loc.length - 1] : "";
        return field ? `${field}: ${err.msg}` : err.msg;
      })
      .join(" | ");
  }
  return fallback;
}

export async function apiRequest(endpoint, options = {}) {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, options);
  const data = await response.json().catch(() => null);

  if (!response.ok) {
    const error = new Error(parseErrorMessage(data, `Błąd HTTP ${response.status}`));
    error.status = response.status;
    throw error;
  }

  return data;
}