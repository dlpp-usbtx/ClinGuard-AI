import axios from "axios";

/**
 * Axios client for the local FastAPI backend.
 * Override with VITE_API_BASE_URL only when pointing at another on-premise host.
 */
export const API_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL && String(import.meta.env.VITE_API_BASE_URL).replace(/\/$/, "")) ||
  "http://localhost:8000";

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 180000,
});

const AUTH_TOKEN_STORAGE_KEY = "clinguard.authToken";

export function getAuthToken() {
  try {
    return sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY) || "";
  } catch {
    return "";
  }
}

export function setAuthToken(token) {
  try {
    if (token) sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
    else sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
  } catch {
    /* ignore */
  }
}

export function clearAuthToken() {
  setAuthToken("");
}

api.interceptors.request.use((config) => {
  const token = getAuthToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export function extractErrorCode(error) {
  return error?.response?.data?.error_code || null;
}

/** Extract a readable Vietnamese error message from an Axios / FastAPI error. */
export function extractErrorMessage(error) {
  if (!error) return "Đã xảy ra lỗi không xác định.";
  if (axios.isCancel?.(error) || error.code === "ERR_CANCELED") return "Yêu cầu đã bị hủy.";
  const data = error.response?.data;
  const detail = data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const loc = Array.isArray(item.loc) ? item.loc.filter((p) => p !== "body").join(".") : "";
        return loc ? `${loc}: ${item.msg}` : item.msg;
      })
      .join(" • ");
  }
  if (error.code === "ECONNABORTED") {
    return "Máy chủ nội bộ phản hồi quá lâu. Vui lòng thử lại.";
  }
  if (!error.response) {
    return `Không kết nối được backend nội bộ (${API_BASE_URL}). Hãy kiểm tra FastAPI đã chạy chưa.`;
  }
  return `Lỗi máy chủ (HTTP ${error.response.status}).`;
}

export async function getHealth() {
  const { data } = await api.get("/api/health");
  return data;
}

export async function getLlmStatus(candidateUrl = "") {
  const trimmed = String(candidateUrl || "").trim();
  const config = trimmed ? { params: { url: trimmed } } : undefined;
  const { data } = await api.get("/api/llm/status", config);
  return data;
}

export async function updateLlmConfig(payload) {
  const { data } = await api.put("/api/llm/config", payload);
  return data;
}

export async function resetLlmConfig() {
  const { data } = await api.delete("/api/llm/config");
  return data;
}

export async function getTemplates() {
  const { data } = await api.get("/api/templates");
  return data;
}

export async function transcribeAudio(wavBlob, filename = "recording.wav") {
  const form = new FormData();
  form.append("file", wavBlob, filename);
  const { data } = await api.post("/api/transcribe", form);
  return data;
}

export async function extractMedicalRecord(templateId, utterances) {
  const { data } = await api.post("/api/extract", {
    template_id: templateId,
    utterances,
  });
  return data;
}

export async function checkPrescription(payload, config = {}) {
  const { data } = await api.post("/api/check-prescription", payload, config);
  return data;
}

export async function logOverride(payload) {
  const { data } = await api.post("/api/override-log", payload);
  return data;
}

export async function listPatients() {
  const { data } = await api.get("/api/patients");
  return data;
}

export async function createPatient(payload) {
  const { data } = await api.post("/api/patients", payload);
  return data;
}

export async function listRecords() {
  const { data } = await api.get("/api/records");
  return data;
}

export async function createRecord(payload) {
  const { data } = await api.post("/api/records", payload);
  return data;
}

export async function approveRecord(id) {
  const { data } = await api.patch(`/api/records/${encodeURIComponent(id)}/status`, { status: "Đã duyệt" });
  return data;
}

export async function reviewPrescription(id) {
  const { data } = await api.patch(`/api/prescriptions/${encodeURIComponent(id)}/status`, { status: "Đã rà soát" });
  return data;
}

export async function listPrescriptions() {
  const { data } = await api.get("/api/prescriptions");
  return data;
}

export async function createPrescription(payload) {
  const { data } = await api.post("/api/prescriptions", payload);
  return data;
}

export async function listAudit(limit = 100) {
  const { data } = await api.get("/api/audit", { params: { limit } });
  return data;
}

export async function demoLogin(payload) {
  const { data } = await api.post("/api/auth/demo-login", payload);
  return data;
}

export async function demoLogout() {
  const { data } = await api.post("/api/auth/logout");
  return data;
}

export async function listQueue() {
  const { data } = await api.get("/api/queue");
  return data;
}

export async function getPatient(patientId) {
  const { data } = await api.get(`/api/patients/${encodeURIComponent(patientId)}`);
  return data;
}

export async function searchGuidelines(query = "") {
  const { data } = await api.get("/api/guidelines/search", { params: { q: query } });
  return data;
}

export async function deletePatient(patientId) {
  const { data } = await api.delete(`/api/patients/${encodeURIComponent(patientId)}`);
  return data;
}

export async function deleteRecord(recordId) {
  const { data } = await api.delete(`/api/records/${encodeURIComponent(recordId)}`);
  return data;
}

export async function deletePrescription(prescriptionId) {
  const { data } = await api.delete(`/api/prescriptions/${encodeURIComponent(prescriptionId)}`);
  return data;
}

export default api;
