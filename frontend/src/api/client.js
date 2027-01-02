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

export async function getTemplates() {
  const { data } = await api.get("/api/templates", { params: { include_legacy: true } });
  return data;
}

export async function transcribeAudio(wavBlob, filename = "recording.wav") {
  const form = new FormData();
  form.append("file", wavBlob, filename);
  const { data } = await api.post("/api/transcribe", form);
  return data;
}

export async function transcribeAudioStream(
  wavBlob,
  filename = "recording.wav",
  { onUtterance, onSpeakerMapping, onWarning } = {},
) {
  const form = new FormData();
  form.append("file", wavBlob, filename);
  const response = await fetch(`${API_BASE_URL}/api/transcribe/stream`, {
    method: "POST",
    body: form,
  });
  if (!response.ok) {
    let detail = `Lỗi máy chủ (HTTP ${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // Keep the HTTP status message when the server does not return JSON.
    }
    throw new Error(detail);
  }
  if (!response.body) {
    throw new Error("Backend không hỗ trợ truyền transcript dạng streaming.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;
  const handleFrame = (frame) => {
    const dataLine = frame.split(/\r?\n/).find((line) => line.startsWith("data:"));
    if (!dataLine) return;
    const event = JSON.parse(dataLine.slice(5).trim());
    if (event.type === "utterance") onUtterance?.(event.utterance);
    if (event.type === "speaker_mapping") onSpeakerMapping?.(event.assignments || {});
    if (event.type === "warning") onWarning?.(event.detail || "Một số đoạn ASR cần được nghe lại.");
    if (event.type === "error") throw new Error(event.detail || "Lỗi ASR không xác định.");
    if (event.type === "complete") completed = true;
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        handleFrame(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");
      }
      if (done) break;
    }
    if (buffer.trim()) handleFrame(buffer);
  } finally {
    reader.releaseLock();
  }
  if (!completed) throw new Error("Luồng ASR kết thúc trước khi transcript hoàn tất.");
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

export async function listQueue() {
  const { data } = await api.get("/api/queue");
  return data;
}

export async function getPatient(patientId, signal) {
  const { data } = await api.get(`/api/patients/${encodeURIComponent(patientId)}`, { signal });
  return data;
}

export async function listAppointments(day, signal) {
  const { data } = await api.get("/api/appointments", { params: { day }, signal });
  return data;
}

export async function getAppointmentForSelection(id, signal) {
  const { data } = await api.get(`/api/appointments/${encodeURIComponent(id)}/selection`, { signal });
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
