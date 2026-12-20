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
  verifyTotpLogin: (challenge_token, otp_code) =>
    apiRequest("/auth/login/totp", { method: "POST", body: { challenge_token, otp_code } }),
  getTotpStatus: () => apiRequest("/auth/totp/status"),
  setupTotp: () => apiRequest("/auth/totp/setup", { method: "POST" }),
  enableTotp: (otp_code) =>
    apiRequest("/auth/totp/enable", { method: "POST", body: { otp_code } }),
  disableTotp: (password, otp_code) =>
    apiRequest("/auth/totp/disable", { method: "POST", body: { password, otp_code } }),
  createChildViewCode: (child_id) =>
    apiRequest("/auth/child-view-code", { method: "POST", body: { child_id } }),
  childLogin: (code) =>
    apiRequest("/auth/child-login", { method: "POST", body: { code } }),
  logout: () => apiRequest("/auth/logout", { method: "POST" }),
  changePassword: (current_password, new_password) =>
    apiRequest("/auth/change-password", {
      method: "POST",
      body: { current_password, new_password },
    }),
  adminListParents: (page = 1, page_size = 10) =>
    apiRequest(`/admin/parents?page=${page}&page_size=${page_size}`),
  adminCreateParent: (email, password) =>
    apiRequest("/admin/parents", { method: "POST", body: { email, password } }),
  adminUnlockParent: (parent_id) =>
    apiRequest(`/admin/parents/${parent_id}/unlock`, { method: "POST" }),
  adminCreateChild: (parent_id, name, age_group) =>
    apiRequest("/admin/children", { method: "POST", body: { parent_id, name, age_group } }),
  overview: () => apiRequest("/children/overview"),
  listDeviceAlerts: () => apiRequest("/devices/alerts"),
  ackDeviceAlert: (alert_id) =>
    apiRequest(`/devices/alerts/${alert_id}/ack`, { method: "POST" }),
  createChild: (name, age_group) =>
    apiRequest("/children", { method: "POST", body: { name, age_group } }),
  createEnrollCode: (child_id, parent_consent_confirmed = true) =>
    apiRequest("/enroll/create-code", {
      method: "POST",
      body: { child_id, parent_consent_confirmed },
    }),
  revokeDevice: (device_id) =>
    apiRequest(`/enroll/revoke/${device_id}`, {
      method: "POST",
    }),
  sendCommand: (device_id, type, extra = {}) =>
    apiRequest(`/commands/send/${device_id}`, {
      method: "POST",
      body: { type, ...extra },
    }),
  getDevicePolicy: (device_id) => apiRequest(`/devices/${device_id}/policy`),
  getPolicyHistory: (device_id, page = 1, page_size = 10) =>
    apiRequest(`/policy/${device_id}/history?page=${page}&page_size=${page_size}`),
  updateDevicePolicy: (device_id, content) =>
    apiRequest(`/policy/${device_id}`, { method: "POST", body: { content } }),
  getDailyReport: (child_id) =>
    apiRequest(`/reports/${child_id}/daily?tz_offset_min=${-new Date().getTimezoneOffset()}`),
  getWeeklyReport: (child_id) =>
    apiRequest(`/reports/${child_id}/weekly?tz_offset_min=${-new Date().getTimezoneOffset()}`),
  getTopApps: (child_id) => apiRequest(`/reports/${child_id}/top-apps`),
  getTopDomains: (child_id) => apiRequest(`/reports/${child_id}/top-domains`),
  getBlockedReport: (child_id) => apiRequest(`/reports/${child_id}/blocked`),
  getCurrentChildPolicy: (child_id) => apiRequest(`/reports/${child_id}/current-policy`),
  getActivitySlots: (child_id, days = 4, slotMin = 15) => {
    const tzOffsetMin = -new Date().getTimezoneOffset();
    return apiRequest(
      `/reports/${child_id}/activity-slots?days=${days}&slot_min=${slotMin}&tz_offset_min=${tzOffsetMin}`
    );
  },
  wipeChildData: (child_id) =>
    apiRequest(`/privacy/${child_id}/delete-all`, { method: "POST" }),
  listRequests: () =>
    apiRequest(`/requests/api?tz_offset_min=${-new Date().getTimezoneOffset()}`),
  respondRequest: (request_id, action, parent_note = "") =>
    apiRequest(
      `/requests/${request_id}/respond?tz_offset_min=${-new Date().getTimezoneOffset()}`,
      {
        method: "POST",
        body: { action, parent_note },
      }
    ),
  listAudit: (child_id = "") =>
    apiRequest(child_id ? `/audit?child_id=${encodeURIComponent(child_id)}` : "/audit"),
  listRewards: (child_id = "") =>
    apiRequest(child_id ? `/rewards?child_id=${encodeURIComponent(child_id)}` : "/rewards"),
  createReward: (payload) => apiRequest("/rewards", { method: "POST", body: payload }),
  submitReward: (task_id, child_note = "") =>
    apiRequest(`/rewards/${task_id}/submit`, { method: "POST", body: { child_note } }),
  reviewReward: (task_id, action, parent_note = "") =>
    apiRequest(`/rewards/${task_id}/review`, { method: "POST", body: { action, parent_note } }),
  deleteReward: (task_id) => apiRequest(`/rewards/${task_id}`, { method: "DELETE" }),
};
