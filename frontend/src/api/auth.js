import {apiRequest} from "./client.js";

export async function registerUser(formData) {
  const payload = {
    email: formData.email.trim(),
    password: formData.password,
    nickname: formData.nickname?.trim() || null,
    name: formData.name?.trim() || null,
    surname: formData.surname?.trim() || null,
    phone_number: formData.phone_number?.trim() || null,
  };

  return apiRequest("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function loginUser(credential, password) {
  return apiRequest("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ credential: credential.trim(), password }),
  });
}

export async function fetchCurrentUser(token) {
  return apiRequest("/auth/me", {
    method: "GET",
    headers: { Authorization: `Bearer ${token}` },
  });
}
