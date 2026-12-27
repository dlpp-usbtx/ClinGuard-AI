import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { REASON_CODES, RULE_TYPE_LABELS, SEVERITY_META } from "../data/constants.js";
import { formatNumber } from "../utils/text.js";

function reasonLabel(code) {
  return REASON_CODES.find((item) => item.code === code)?.label || code;
}

export default function PrintPrescription({ document: doc, onClose }) {
  const printedSeqRef = useRef(null);

  useEffect(() => {
    if (!doc) return undefined;
    const onKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose?.();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    const previousOverflow = window.document.body.style.overflow;
    window.document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.document.body.style.overflow = previousOverflow;
    };
  }, [doc, onClose]);

  useEffect(() => {
    if (!doc?.printSeq || printedSeqRef.current === doc.printSeq) return undefined;
    printedSeqRef.current = doc.printSeq;
    const timer = setTimeout(() => {
      try {
        window.print();
      } catch {
        /* Fallback: preview dialog remains visible for manual print */
      }
    }, 150);
    return () => clearTimeout(timer);
  }, [doc?.printSeq]);

  if (!doc) return null;

  const {
    patient,
    record,
    clinical,
    checkResult,
    handled = {},
    orders = [],
    prescriptionId,
    doctor,
    sessionId,
  } = doc;

  const data = record?.data || record || {};
  const demographics = clinical?.demographics || data.demographics || {};
  const crcl = checkResult?.crcl_ml_min;
  const alerts = checkResult?.alerts || [];
  const overrides = alerts.filter((alert) => handled[alert.alert_id]?.type === "override");

  const allergySet = new Set();
  for (const item of patient?.allergies || []) {
    const text = typeof item === "string" ? item.trim() : String(item?.value || "").trim();
    if (text) allergySet.add(text);
  }
  for (const item of clinical?.allergies || data.allergies || []) {
    const text = typeof item === "string" ? item.trim() : String(item?.value || "").trim();
    if (text) allergySet.add(text);
  }
  const allergyList = Array.from(allergySet);

  const sexLabel =
    patient?.sex ||
    (demographics.sex === "M" ? "Nam" : demographics.sex === "F" ? "Nữ" : "—");
  const value = (field) => field?.value || "—";

  return createPortal(
    <div
      className="print-preview-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Xem trước đơn thuốc"
      onClick={onClose}
    >
      <div className="print-preview-dialog" onClick={(event) => event.stopPropagation()}>
        <div className="print-preview-toolbar">
          <div>
            <strong>Xem trước &amp; In đơn thuốc</strong>
            <span>Kiểm tra thông tin trước khi in hoặc lưu PDF</span>
          </div>
          <div className="print-preview-actions">
            <button
              type="button"
              className="figma-primary"
              onClick={() => window.print()}
            >
              In / Lưu PDF
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={onClose}
            >
              Đóng
            </button>
          </div>
        </div>

        <article className="print-prescription">
          <header className="print-rx-header">
            <div>
              <p className="print-rx-kicker">ClinGuard AI · Hồ sơ lâm sàng nội bộ</p>
              <h1>ĐƠN THUỐC</h1>
            </div>
            <div className="print-rx-meta">
              <p>Ngày in: {new Date().toLocaleString("vi-VN")}</p>
              {prescriptionId && <p>Mã đơn: {prescriptionId}</p>}
              {sessionId && <p>Phiên: {sessionId}</p>}
            </div>
          </header>

          <section className="print-rx-section">
            <h2>1. Thông tin bệnh nhân</h2>
            <p>
              <strong>Họ và tên:</strong> {patient?.name || "—"} &nbsp;·&nbsp;
              <strong>Mã BN:</strong> {patient?.id || "—"}
            </p>
            <p>
              <strong>Ngày sinh:</strong> {patient?.dob || "—"} &nbsp;·&nbsp;
              <strong>Tuổi:</strong> {demographics.age ?? "—"} &nbsp;·&nbsp;
              <strong>Giới tính:</strong> {sexLabel}
            </p>
            <p>
              <strong>Cân nặng:</strong>{" "}
              {demographics.weight_kg != null ? `${demographics.weight_kg} kg` : "—"} &nbsp;·&nbsp;
              <strong>Creatinin:</strong>{" "}
              {demographics.serum_creatinine_mg_dl != null
                ? `${demographics.serum_creatinine_mg_dl} mg/dL`
                : "—"}{" "}
              &nbsp;·&nbsp;
              <strong>CrCl:</strong>{" "}
              {crcl !== null && crcl !== undefined ? `${formatNumber(crcl, 2)} mL/phút` : "—"}
            </p>
            <p>
              <strong>Dị ứng:</strong> {allergyList.join(", ") || "Chưa ghi nhận"}
            </p>
          </section>

          {record && (
            <section className="print-rx-section">
              <h2>2. Tóm tắt bệnh án</h2>
              <p>
                <strong>Mã bệnh án:</strong> {record?.id || "Chưa lưu"} &nbsp;·&nbsp;
                <strong>Mẫu:</strong> {record?.template_name || record?.template_id || data.template_id || "—"}
              </p>
              <p><strong>Lý do vào viện:</strong> {value(data.chief_complaint)}</p>
              <p><strong>Bệnh sử:</strong> {value(data.history_of_present_illness)}</p>
              <p>
                <strong>Khám lâm sàng:</strong>{" "}
                {(data.clinical_examination || []).map((v) => v.value).filter(Boolean).join("; ") || "—"}
              </p>
              <p>
                <strong>Chẩn đoán ICD-10:</strong> {(data.suggested_icd10 || []).join(", ") || "—"}
              </p>
            </section>
          )}

          <section className="print-rx-section">
            <h2>{record ? "3. Danh sách thuốc kê đơn" : "2. Danh sách thuốc kê đơn"}</h2>
            <table className="print-rx-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Biệt dược / tên thuốc</th>
                  <th>Hoạt chất</th>
                  <th>Tổng liều / ngày</th>
                  <th>Lần / ngày</th>
                  <th>Liều mỗi lần</th>
                </tr>
              </thead>
              <tbody>
                {orders.map((order, index) => {
                  const perDose =
                    order.dose_mg_per_day && order.frequency_per_day
                      ? `${formatNumber(order.dose_mg_per_day / order.frequency_per_day, 1)} mg`
                      : "—";
                  return (
                    <tr key={index}>
                      <td>{index + 1}</td>
                      <td>{order.brand_name}</td>
                      <td>{order.generic_name}</td>
                      <td>{formatNumber(order.dose_mg_per_day, 2)} mg</td>
                      <td>{order.frequency_per_day}</td>
                      <td>{perDose}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>

          {overrides.length > 0 && (
            <section className="print-rx-section print-rx-overrides">
              <h2>Ghi đè cảnh báo đã ghi nhật ký kiểm toán</h2>
              {overrides.map((alert) => {
                const entry = handled[alert.alert_id];
                return (
                  <p key={alert.alert_id}>
                    [{SEVERITY_META[alert.severity]?.label || alert.severity}]{" "}
                    {RULE_TYPE_LABELS[alert.rule_type] || alert.rule_type} ({alert.alert_id}) —{" "}
                    {reasonLabel(entry.reasonCode)}: {entry.justificationText}
                    {entry.entryHash ? ` (hash: ${entry.entryHash.slice(0, 16)}…)` : ""}
                  </p>
                );
              })}
            </section>
          )}

          <footer className="print-rx-footer">
            <div className="print-rx-disclaimer">
              Bản in hỗ trợ từ ClinGuard AI (nội bộ). Bác sĩ chịu trách nhiệm rà soát và ký xác
              nhận trước khi sử dụng.
            </div>
            <div className="print-rx-signature">
              <p><strong>Bác sĩ kê đơn:</strong> {doctor || "—"}</p>
              <p className="print-rx-sign-note">(Ký và ghi rõ họ tên)</p>
            </div>
          </footer>
        </article>
      </div>
    </div>,
    window.document.body
  );
}
