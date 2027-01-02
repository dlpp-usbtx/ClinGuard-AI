import { useEffect, useRef, useState } from "react";
import WorkspaceIcon from "./WorkspaceIcon.jsx";
import SectionRecordForm from "./SectionRecordForm.jsx";
import { calculateBmi } from "../utils/anthropometrics.js";

const labels = {
  chief_complaint: "Lý do vào viện", history_of_present_illness: "Quá trình bệnh lý",
  past_medical_history: "Tiền sử", allergies: "Dị ứng", current_meds: "Thuốc đang dùng",
  clinical_examination: "Khám lâm sàng", suggested_icd10: "Mã ICD-10", specialty_fields: "Mục chuyên khoa",
};

function Value({ value }) {
  if (value == null || value === "") return <span>Chưa ghi nhận</span>;
  if (Array.isArray(value)) return value.length ? <ul>{value.map((item, index) => <li key={index}><Value value={item}/></li>)}</ul> : <span>Chưa ghi nhận</span>;
  if (typeof value === "object") {
    if ("value" in value) return <span>{value.value}</span>;
    return <dl>{Object.entries(value).map(([key, item]) => <div key={key}><dt>{labels[key] || key}</dt><dd><Value value={item}/></dd></div>)}</dl>;
  }
  return <span>{String(value)}</span>;
}

export default function ClinicalDetail({ detail, patients, records, prescriptions, templates, onClose, onDetail, onBack, onStartSession, onStatusChange }) {
  const closeRef = useRef(null);
  const [confirmed, setConfirmed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [reviewError, setReviewError] = useState("");
  useEffect(() => {
    setConfirmed(false);
    setReviewError("");
  }, [detail?.type, detail?.item?.id]);
  const open = Boolean(detail);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement;
    closeRef.current?.focus();
    const onKey = (event) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); previous?.focus?.(); };
  }, [open, onClose]);
  if (!detail) return null;
  const { type, item } = detail;
  const measurements = type === "record" ? item.data?.demographics : null;
  const bmi = calculateBmi(measurements?.weight_kg, measurements?.height_cm);
  const recordTemplate = type === "record" && item.data?.fields
    ? templates.find((template) => template.template_id === item.template_id)
    : null;
  const patient = type === "patient" ? item : patients.find((p) => p.id === item.patient_id);
  const linked = records.find((r) => r.id === item.record_id);
  const patientRecords = records.filter((r) => r.patient_id === patient?.id);
  const patientOrders = prescriptions.filter((r) => r.patient_id === patient?.id);
  const canReview = (type === "record" && item.status === "Nháp") ||
    (type === "rx" && item.status === "Chờ rà soát");
  const submitReview = async () => {
    if (!confirmed || saving) return;
    setSaving(true);
    setReviewError("");
    try {
      await onStatusChange(type, item.id);
      setConfirmed(false);
    } catch (error) {
      setReviewError(error.response?.data?.detail || "Không thể cập nhật trạng thái. Vui lòng thử lại.");
    } finally {
      setSaving(false);
    }
  };
  const linkRow = (entry, kind, subtitle) => <button className="clinical-link-row" type="button" key={entry.id} onClick={() => onDetail(kind, entry)}>
    <span className="clinical-link-icon"><WorkspaceIcon name={kind === "record" ? "records" : "prescriptions"}/></span>
    <span className="clinical-link-text"><strong>{entry.id}</strong><small>{subtitle}</small></span>
    <span className="workspace-badge">{entry.status || "—"}</span><span className="clinical-chevron" aria-hidden="true">›</span>
  </button>;
  return <div className="clinical-overlay" onClick={onClose}>
    <section className="clinical-dialog" role="dialog" aria-modal="true" aria-label="Chi tiết" onClick={(e) => e.stopPropagation()}>
      <header><h2>{type === "patient" ? "Thông tin bệnh nhân" : type === "record" ? "Chi tiết bệnh án" : type === "rx" ? "Chi tiết đơn thuốc" : "Chi tiết nhật ký"}</h2>
        <button ref={closeRef} type="button" className="clinical-close" aria-label="Đóng" onClick={onClose}>×</button></header>
      {detail.previous && <button className="clinical-back" type="button" onClick={onBack}>← Quay lại</button>}
      <p className="clinical-meta">{item.id} · {item.status || item.severity || ""}</p>
      {patient && <div className="clinical-section"><h3>{type === "patient" ? patient.name : "Bệnh nhân"}</h3>
        {type !== "patient" && <p>{patient.name} · {patient.id}</p>}
        {type === "patient" && <p>{patient.sex || "—"} · Ngày sinh {patient.dob || "—"} · {patient.phone || "—"}</p>}
        <p>Dị ứng · {(patient.allergies || []).join(", ") || "Chưa ghi nhận"}</p></div>}
      {type === "patient" && <>
        <div className="clinical-section"><h3>Bệnh án trước đây</h3><div className="clinical-links">
          {patientRecords.map((entry) => linkRow(entry, "record", entry.template_id))}
          {!patientRecords.length && <p className="clinical-meta">Chưa có bệnh án.</p>}</div></div>
        <div className="clinical-section"><h3>Đơn thuốc trước đây</h3><div className="clinical-links">
          {patientOrders.map((entry) => linkRow(entry, "rx", entry.created_at || "Đơn thuốc"))}
          {!patientOrders.length && <p className="clinical-meta">Chưa có đơn thuốc.</p>}</div></div>
        <button className="figma-primary" type="button" onClick={() => onStartSession(patient.id)}>Phiên khám mới</button>
      </>}
      {type === "record" && recordTemplate?.form_sections?.length && (
        <SectionRecordForm key={item.id} template={recordTemplate} record={item.data} />
      )}
      {type === "record" && !recordTemplate?.form_sections?.length && <>
        {measurements?.height_cm != null && <div className="clinical-section">
          <h3>Nhân trắc</h3>
          <dl>
            <div><dt>Chiều cao</dt><dd>{measurements.height_cm.toLocaleString("vi-VN")} cm</dd></div>
            <div><dt>BMI</dt><dd>{bmi === null ? "Chưa đủ dữ liệu" : `${bmi.toLocaleString("vi-VN", { minimumFractionDigits: 1 })} kg/m²`}</dd></div>
          </dl>
        </div>}
        <div className="clinical-section"><h3>Nội dung bệnh án</h3><Value value={Object.fromEntries(Object.entries(item.data || {}).filter(([key]) => key in labels))}/></div>
      </>}
      {type === "rx" && <>
        <div className="clinical-section"><h3>Thuốc trong đơn</h3>{(item.data?.orders || []).map((order, i) => <p key={i}>
          {order.brand_name} · {order.generic_name} · {order.dose_mg_per_day} mg/ngày · {order.frequency_per_day} lần/ngày</p>)}</div>
        <div className="clinical-section"><h3>Cảnh báo</h3>{item.data?.safety?.alerts?.length
          ? item.data.safety.alerts.map((alert) => <p key={alert.alert_id}><b>{alert.severity}</b> · {alert.message}</p>)
          : <p>Không có cảnh báo được lưu.</p>}</div>
        <div className="clinical-section"><h3>Bệnh án tương ứng</h3>
          {linked ? linkRow(linked, "record", linked.template_id) : <p>{item.record_id || "Chưa liên kết"}</p>}</div>
      </>}
      {type === "audit" && <div className="clinical-section"><h3>Thông tin ghi nhận</h3><p>{item.timestamp} · {item.doctor_id}</p>
        <p>{item.severity} · {item.reason_code}</p><p>{item.justification_text}</p><p> Mã cảnh báo · {item.alert_id}</p></div>}
      {canReview && <div className="clinical-review-actions">
        <label><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)}/>
          {type === "record" ? "Tôi đã kiểm tra nội dung bệnh án." : "Tôi đã rà soát đơn thuốc và các cảnh báo liên quan."}</label>
        {reviewError && <p role="alert">{reviewError}</p>}
        <button className="figma-primary" type="button" disabled={!confirmed || saving} onClick={submitReview}>
          {saving ? "Đang cập nhật…" : type === "record" ? "Duyệt bệnh án" : "Xác nhận đã rà soát"}
        </button>
      </div>}
    </section>
  </div>;
}

