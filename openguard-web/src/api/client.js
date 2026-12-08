const CSRF_STORAGE_KEY = "ogk_csrf_token";

export function getStoredCsrf() {
  return sessionStorage.getItem(CSRF_STORAGE_KEY) || "";
}

export function setStoredCsrf(token) {
  if (token) {
    sessionStorage.setItem(CSRF_STORAGE_KEY, token);
  } else {
    sessionStorage.removeItem(CSRF_STORAGE_KEY);
  }
}

export async function apiRequest(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = {
    Accept: "application/json",
    ...(options.headers || {}),
  };

  if (options.body !== undefined && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getStoredCsrf();
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  const res = await fetch(path, {
    ...options,
    method,
    headers,
    credentials: "include",
    body:
      options.body !== undefined && typeof options.body !== "string"
        ? JSON.stringify(options.body)
        : options.body,
  });

  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await res.json()
    : await res.text();

  if (!res.ok) {
    const message =
      (data && typeof data === "object" && (data.detail || data.message)) ||
      `HTTP ${res.status}`;
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }

  if (data && typeof data === "object" && data.csrf_token) {
    setStoredCsrf(data.csrf_token);
  }
  return data;
}

export const api = {
  me: () => apiRequest("/auth/me"),
  login: (email, password) =>
    apiRequest("/auth/login", { method: "POST", body: { email, password } }),
  register: (email, password) =>
    apiRequest("/auth/register", { method: "POST", body: { email, password } }),
  logout: () => apiRequest("/auth/logout", { method: "POST" }),
  enableChildView: (child_id) =>
    apiRequest("/auth/child-view", { method: "POST", body: { child_id } }),
  overview: () => apiRequest("/children/overview"),
  createChild: (name, age_group) =>
    apiRequest("/children", { method: "POST", body: { name, age_group } }),
  createEnrollCode: (child_id, parent_consent_confirmed = true) =>
    apiRequest("/enroll/create-code", {
      method: "POST",
      body: { child_id, parent_consent_confirmed },
    }),
  sendCommand: (device_id, type, extra = {}) =>
    apiRequest(`/commands/send/${device_id}`, {
      method: "POST",
      body: { type, ...extra },
    }),
  getDevicePolicy: (device_id) => apiRequest(`/devices/${device_id}/policy`),
  updateDevicePolicy: (device_id, content) =>
    apiRequest(`/policy/${device_id}`, { method: "POST", body: { content } }),
  getDailyReport: (child_id) => apiRequest(`/reports/${child_id}/daily`),
  getWeeklyReport: (child_id) => apiRequest(`/reports/${child_id}/weekly`),
  getTopApps: (child_id) => apiRequest(`/reports/${child_id}/top-apps`),
  getTopDomains: (child_id) => apiRequest(`/reports/${child_id}/top-domains`),
  getBlockedReport: (child_id) => apiRequest(`/reports/${child_id}/blocked`),
  wipeChildData: (child_id) =>
    apiRequest(`/privacy/${child_id}/delete-all`, { method: "POST" }),
  listRequests: () => apiRequest("/requests/api"),
  respondRequest: (request_id, action, parent_note = "") =>
    apiRequest(`/requests/${request_id}/respond`, {
      method: "POST",
      body: { action, parent_note },
    }),
  listAudit: (child_id = "") =>
    apiRequest(child_id ? `/audit?child_id=${encodeURIComponent(child_id)}` : "/audit"),
  adminListParents: () => apiRequest("/admin/parents"),
  adminCreateParent: (email, password) =>
    apiRequest("/admin/parents", { method: "POST", body: { email, password } }),
  adminCreateChild: (parent_id, name, age_group) =>
    apiRequest("/admin/children", {
      method: "POST",
      body: { parent_id, name, age_group },
    }),
};
