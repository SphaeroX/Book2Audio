// Thin client for the local JSON API (docs/api.md). Errors carry the server's German `detail`;
// in English, known error codes get an English message (i18n.js).
import { errorMessage, t } from "./i18n.js";

export const OFFLINE_MESSAGE = t("error.offline");

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function request(path, { method = "GET", body } = {}) {
  let response;
  try {
    response = await fetch(path, { method, body, headers: { Accept: "application/json" } });
  } catch {
    throw new ApiError(0, "offline", OFFLINE_MESSAGE);
  }
  if (response.status === 204) return null;
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const detail = data && typeof data.detail === "string" ? data.detail : null;
    const code = (data && data.code) || "http_error";
    throw new ApiError(response.status, code, errorMessage(code, detail) || t("error.http", { status: response.status }));
  }
  return data;
}

export const api = {
  options: () => request("/api/options"),
  upload(file) {
    const form = new FormData();
    form.append("file", file, file.name);
    return request("/api/uploads", { method: "POST", body: form });
  },
  deleteUpload: (id) => request(`/api/uploads/${encodeURIComponent(id)}`, { method: "DELETE" }),
  /** fields: { upload_id, mode, output_format, auto?, voice?, second_voice?, style? } */
  startJob(fields) {
    const form = new FormData();
    for (const [name, value] of Object.entries(fields)) {
      if (value !== null && value !== undefined && value !== "") form.append(name, String(value));
    }
    return request("/api/jobs", { method: "POST", body: form });
  },
  job: (id) => request(`/api/jobs/${encodeURIComponent(id)}`),
  cancelJob: (id) => request(`/api/jobs/${encodeURIComponent(id)}`, { method: "DELETE" }),
  script: (url) => request(url),
  health: () => request("/api/health"),
};
