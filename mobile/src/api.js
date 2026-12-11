import AsyncStorage from "@react-native-async-storage/async-storage";

// An iPad or iPhone cannot reach 127.0.0.1 on this computer.
// The installed app uses the deployed Django site.
export const API_BASE = "https://byway-7d03.onrender.com";
const TOKEN_KEY = "byway-token";

export async function getToken() {
  return AsyncStorage.getItem(TOKEN_KEY);
}

export async function setToken(token) {
  if (token) await AsyncStorage.setItem(TOKEN_KEY, token);
  else await AsyncStorage.removeItem(TOKEN_KEY);
}

export async function api(path, { method = "GET", body } = {}) {
  const headers = { Accept: "application/json" };
  const token = await getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    throw new Error("Byway could not reach the Django server.");
  }
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) {
    await setToken(null);
    const expired = new Error(data.error || "Sign in again.");
    expired.status = 401;
    throw expired;
  }
  if (!response.ok) {
    throw new Error(data.error || "Byway could not complete that.");
  }
  return data;
}
