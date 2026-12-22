import { useEffect, useMemo, useRef, useState } from "react";
import { extractErrorMessage, logOverride } from "../api/client.js";
import {
  MIN_CRITICAL_JUSTIFICATION,
  REASON_CODES,
  RULE_TYPE_LABELS,
  SEVERITY_META,
} from "../data/constants.js";

const SEVERITY_RANK = { INFO: 1, WARNING: 2, CRITICAL: 3 };

function reasonLabel(code) {
  return REASON_CODES.find((item) => item.code === code)?.label || code;
}

/**
 * AlertModal — 3-tier friction modal.
 *
 *  - INFO     (Cấp 1, xanh)  : "Đã hiểu" — only an acknowledgement.
 *  - WARNING  (Cấp 2, vàng)  : reason code + non-empty justification, logged
 *                              to /api/override-log before continuing.
 *  - CRITICAL (Cấp 3, đỏ)    : reason code + justification >= 15 chars + second
 *                              confirmation checkbox, logged to the append-only
 *                              audit trail. Never hard-locks prescribing.
 *
 * time_to_dismiss_ms is measured from the moment the alert is displayed.
 */
export default function AlertModal({
  alerts,
  focusAlertId,
  handled,
  doctorId,
  sessionId,
  onHandled,
  onClose,
}) {
  const ordered = useMemo(
    () =>
      alerts
        .map((alert, index) => ({ alert, index }))
        .sort(
          (a, b) =>
            SEVERITY_RANK[b.alert.severity] - SEVERITY_RANK[a.alert.severity] || a.index - b.index
        )
        .map((entry) => entry.alert),
    [alerts]
  );

  const [currentId, setCurrentId] = useState(focusAlertId || ordered[0]?.alert_id || null);
  const current = ordered.find((alert) => alert.alert_id === currentId) || ordered[0] || null;
  const activeId = current?.alert_id || null;

  const [reasonCode, setReasonCode] = useState("");
  const [justification, setJustification] = useState("");
  const [confirmedSecond, setConfirmedSecond] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const shownAtRef = useRef(performance.now());

  // Follow the alert the parent asked to focus.
  useEffect(() => {
    if (focusAlertId) setCurrentId(focusAlertId);
  }, [focusAlertId]);

  // Keep currentId valid when alerts change live.
  useEffect(() => {
    if (activeId && activeId !== currentId) setCurrentId(activeId);
  }, [activeId, currentId]);

  // Reset the override form & response timer whenever the displayed alert changes.
  useEffect(() => {
    setReasonCode("");
    setJustification("");
    setConfirmedSecond(false);
    setSubmitError(null);
    setSubmitting(false);
    shownAtRef.current = performance.now();
  }, [activeId]);

  // Escape closes (counts as "return to editing"), and lock background scroll.
  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [onClose]);

  if (!current) return null;

  const sevLower = current.severity.toLowerCase();
  const meta = SEVERITY_META[current.severity] || SEVERITY_META.INFO;
  const handledEntry = handled[activeId] || null;
  const isCritical = current.severity === "CRITICAL";
  const trimmed = justification.trim();
  const minLen = isCritical ? MIN_CRITICAL_JUSTIFICATION : 1;
  const doctorOk = Boolean((doctorId || "").trim());
  const canSubmit =
    !submitting &&
    doctorOk &&
    Boolean(reasonCode) &&
    trimmed.length >= minLen &&
    (!isCritical || confirmedSecond);
  const hasUnhandledOthers = ordered.some(
    (alert) => alert.alert_id !== activeId && !handled[alert.alert_id]
  );
  const position = ordered.findIndex((alert) => alert.alert_id === activeId) + 1;

  const goNext = () => {
    const next = ordered.find((alert) => alert.alert_id !== activeId && !handled[alert.alert_id]);
    if (next) setCurrentId(next.alert_id);
    else onClose();
  };

  const handleAcknowledge = () => {
    const timeToDismissMs = Math.max(0, Math.round(performance.now() - shownAtRef.current));
    onHandled(activeId, {
      type: "ack",
      acknowledgedAt: new Date().toISOString(),
      timeToDismissMs,
    });
    goNext();
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!canSubmit) return;
    const timeToDismissMs = Math.max(0, Math.round(performance.now() - shownAtRef.current));
    setSubmitting(true);
    setSubmitError(null);
    try {
      const response = await logOverride({
        session_id: sessionId,
        doctor_id: doctorId.trim(),
        alert_id: activeId,
        severity: current.severity,
        reason_code: reasonCode,
        justification_text: trimmed,
        time_to_dismiss_ms: timeToDismissMs,
      });
      onHandled(activeId, {
        type: "override",
        entryHash: response.entry_hash,
        reasonCode,
        justificationText: trimmed,
        timeToDismissMs,
        loggedAt: new Date().toISOString(),
      });
      const next = ordered.find(
        (alert) => alert.alert_id !== activeId && !handled[alert.alert_id]
      );
      if (next) setCurrentId(next.alert_id);
      else onClose();
    } catch (error) {
      setSubmitError(extractErrorMessage(error));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-overlay">
      <div
        className={`modal tier-${sevLower}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="alert-modal-title"
      >
        <div className="modal-topbar">
          <div className="modal-tier">
            <span className={`tier-badge tier-${sevLower}`}>
              {meta.name} • {meta.label}
            </span>
            <span className="modal-step">
              Cảnh báo {position}/{ordered.length}
            </span>
          </div>
          <button
            type="button"
            className="modal-close"
            onClick={onClose}
            aria-label="Đóng và quay lại chỉnh sửa đơn"
            title="Quay lại chỉnh sửa đơn (không ghi đè)"
          >
            ✕
          </button>
        </div>

        <div className="modal-tabs" role="tablist" aria-label="Danh sách cảnh báo">
          {ordered.map((alert) => {
            const done = Boolean(handled[alert.alert_id]);
            const active = alert.alert_id === activeId;
            return (
              <button
                type="button"
                key={alert.alert_id}
                role="tab"
                aria-selected={active}
                className={`alert-tab tab-${alert.severity.toLowerCase()}${
                  active ? " is-active" : ""
                }${done ? " is-done" : ""}`}
                onClick={() => setCurrentId(alert.alert_id)}
              >
                <span className="tab-dot" aria-hidden="true" />
                {RULE_TYPE_LABELS[alert.rule_type] || alert.rule_type}
                {done ? " ✓" : ""}
              </button>
            );
          })}
        </div>

        <div className="modal-body">
          <div className={`modal-alert-card sev-${sevLower}`}>
            <h3 id="alert-modal-title" className="modal-alert-title">
              {RULE_TYPE_LABELS[current.rule_type] || current.rule_type}
              <span className="alert-id">{current.alert_id}</span>
            </h3>
            <p className="modal-alert-message">{current.message}</p>

            {current.drug_involved?.length > 0 && (
              <div className="modal-drugs">
                <span className="mini-label">Thuốc liên quan:</span>
                <div className="chip-row">
                  {current.drug_involved.map((drug, index) => (
                    <span key={index} className="chip chip-drug">
                      {drug}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {current.evidence_quote && (
              <blockquote className="modal-quote">
                <span className="mini-label">Bằng chứng nguyên văn từ hội thoại</span>
                <q>{current.evidence_quote}</q>
              </blockquote>
            )}

            {current.recommendation && (
              <div className="modal-reco">
                <span className="mini-label">Khuyến nghị xử lý</span>
                <p>{current.recommendation}</p>
              </div>
            )}
          </div>

          {handledEntry ? (
            <div
              className={`modal-handled ${
                handledEntry.type === "override" ? "is-override" : "is-ack"
              }`}
            >
              <div className="modal-handled-title">
                {handledEntry.type === "override"
                  ? "✓ Đã ghi đè & ghi nhật ký kiểm toán"
                  : "✓ Đã xác nhận cảnh báo thông tin"}
              </div>
              {handledEntry.type === "override" ? (
                <>
                  <dl className="handled-details">
                    <div>
                      <dt>Mã lý do</dt>
                      <dd>{reasonLabel(handledEntry.reasonCode)}</dd>
                    </div>
                    <div>
                      <dt>Lý do chuyên môn</dt>
                      <dd>{handledEntry.justificationText}</dd>
                    </div>
                    <div>
                      <dt>Thời gian phản hồi</dt>
                      <dd>{handledEntry.timeToDismissMs} ms</dd>
                    </div>
                    <div>
                      <dt>entry_hash (SHA-256)</dt>
                      <dd className="mono">{handledEntry.entryHash}</dd>
                    </div>
                  </dl>
                  <p className="handled-note">
                    Bản ghi đã được thêm vĩnh viễn vào <code>audit.audit_logs</code> (append-only,
                    hash-chain SHA-256). Bác sĩ có thể tiếp tục kê đơn &amp; in.
                  </p>
                </>
              ) : (
                <p className="handled-note">
                  Cảnh báo cấp 1 chỉ mang tính tham khảo, không cản trở kê đơn.
                </p>
              )}
              <div className="modal-actions">
                <button type="button" className="btn btn-ghost" onClick={onClose}>
                  Quay lại chỉnh sửa đơn
                </button>
                <button type="button" className="btn btn-primary" onClick={goNext}>
                  {hasUnhandledOthers ? "Cảnh báo tiếp theo →" : "Hoàn tất"}
                </button>
              </div>
            </div>
          ) : current.severity === "INFO" ? (
            <div className="modal-info-box">
              <p>{meta.description}</p>
              <div className="modal-actions">
                <button type="button" className="btn btn-ghost" onClick={onClose}>
                  Quay lại chỉnh sửa đơn
                </button>
                <button type="button" className="btn btn-info" onClick={handleAcknowledge}>
                  Đã hiểu, tiếp tục
                </button>
              </div>
            </div>
          ) : (
            <form className="override-form" onSubmit={handleSubmit}>
              <div className={`override-banner ${isCritical ? "is-critical" : "is-warning"}`}>
                <strong>
                  {isCritical ? "Cấp 3 — Nghiêm trọng (Đỏ)" : "Cấp 2 — Cảnh báo (Vàng)"}
                </strong>
                <span>{meta.description}</span>
              </div>

              <div className="form-row">
                <label className="field-label" htmlFor="override-reason">
                  Lý do chuyên môn <span className="req">*</span>
                </label>
                <select
                  id="override-reason"
                  className="select"
                  value={reasonCode}
                  onChange={(event) => setReasonCode(event.target.value)}
                  disabled={submitting}
                >
                  <option value="">— Chọn lý do —</option>
                  {REASON_CODES.map((reason) => (
                    <option key={reason.code} value={reason.code}>
                      {reason.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-row">
                <label className="field-label" htmlFor="override-justification">
                  Giải trình chuyên môn{" "}
                  {isCritical
                    ? `(bắt buộc tối thiểu ${MIN_CRITICAL_JUSTIFICATION} ký tự)`
                    : "(bắt buộc)"}{" "}
                  <span className="req">*</span>
                </label>
                <textarea
                  id="override-justification"
                  className="input textarea"
                  rows={3}
                  value={justification}
                  onChange={(event) => setJustification(event.target.value)}
                  placeholder={
                    isCritical
                      ? "VD: Đã hội chẩn chuyên khoa, bệnh nhân dung nạp tốt trước đây, theo dõi sát tại bệnh viện…"
                      : "VD: Đã xem xét lại liều và theo dõi sát dấu hiệu sinh tồn…"
                  }
                  disabled={submitting}
                />
                <div className={`char-count${trimmed.length >= minLen ? " is-ok" : ""}`}>
                  {trimmed.length}/{minLen} ký tự tối thiểu
                </div>
              </div>

              {isCritical && (
                <label className={`second-confirm${confirmedSecond ? " is-checked" : ""}`}>
                  <input
                    type="checkbox"
                    checked={confirmedSecond}
                    onChange={(event) => setConfirmedSecond(event.target.checked)}
                    disabled={submitting}
                  />
                  <span>
                    <strong>Xác nhận lần 2:</strong> Tôi đã xem xét cảnh báo ĐỎ này, chịu trách nhiệm
                    chuyên môn và xác nhận kê đơn.
                  </span>
                </label>
              )}

              {!doctorOk && (
                <div className="inline-error" role="alert">
                  ⚠ Vui lòng nhập mã bác sĩ ở thanh đầu trang để ghi nhật ký kiểm toán.
                </div>
              )}
              {submitError && (
                <div className="inline-error" role="alert">
                  ⚠ {submitError}
                </div>
              )}

              <div className="modal-policy-note">
                Không khóa quyền kê đơn: bác sĩ có thể ghi đè cảnh báo nếu có lý do chuyên môn
                {isCritical ? " và xác nhận lần 2" : ""}. Mọi thao tác ghi đè được lưu vĩnh viễn vào
                nhật ký kiểm toán (SHA-256 hash-chain).
              </div>

              <div className="modal-actions">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={onClose}
                  disabled={submitting}
                >
                  Quay lại chỉnh sửa đơn
                </button>
                <button
                  type="submit"
                  className={`btn ${isCritical ? "btn-danger" : "btn-warning"}`}
                  disabled={!canSubmit}
                >
                  {submitting
                    ? "Đang ghi nhật ký…"
                    : isCritical
                      ? "Xác nhận ghi đè & ghi nhật ký"
                      : "Ghi nhận lý do & tiếp tục"}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
