import axios from "axios";

export const api = axios.create({ baseURL: "/api", headers: { "X-Requested-With": "newsglobe" }, withCredentials: true });

// A session can end elsewhere (expiry, suspension, password change). Tell the app so it stops looking signed in.
api.interceptors.response.use(undefined, (error) => {
  if (error.response?.status === 401 && !error.config.url.startsWith("/auth/") && error.config.url !== "/users/me/preferences") {
    window.dispatchEvent(new Event("session-ended"));
  }
  return Promise.reject(error);
});

export const errorText = (e) => e?.response?.data?.error?.message || e?.message || "Request failed";
export const fmtDate = (s) => (s ? new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "Never");
export const fmtTime = (s) => (s ? new Date(s).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Never");
