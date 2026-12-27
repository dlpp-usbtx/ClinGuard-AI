import { useMemo } from "react";
import { DRUG_BRANDS, findGenericForBrand } from "../data/drugCatalog.js";
import { REASON_CODES, RULE_TYPE_LABELS, SEVERITY_META } from "../data/constants.js";
import { formatNumber, truncateHash } from "../utils/text.js";
import { buildOrderPayloads, isRowComplete, newOrderRow } from "../utils/prescription.js";

const SEVERITY_RANK = { INFO: 1, WARNING: 2, CRITICAL: 3 };

function missingCrclInputs(demographics) {
  const missing = [];
  if (demographics?.age === null || demographics?.age === undefined) missing.push("tuổi");
  if (!demographics?.sex) missing.push("giới tính");
  if (demographics?.weight_kg === null || demographics?.weight_kg === undefined) missing.push("cân nặng");
  if (demographics?.serum_creatinine_mg_dl === null || demographics?.serum_creatinine_mg_dl === undefined) {
    missing.push("creatinin");
  }
  return missing;
}

function reasonLabel(code) {
  return REASON_CODES.find((item) => item.code === code)?.label || code;
}

/**
 * PrescriptionForm — right column prescription editor with real-time
 * /api/check-prescription calls (debounced in App), Cockcroft-Gault CrCl card,
 * 3-tier alert list and print gating. CRITICAL alerts can never be printed
 * directly; they unlock only after a logged override.
 */
export default function PrescriptionForm({
  orders,
  onOrdersChange,
  record,
  checkResult,
  checking,
  checkError,
  handled,
  onOpenAlert,
  onPrintClick,
  doctorId,
  sessionId,
}) {
  const payloadOrders = useMemo(() => buildOrderPayloads(orders), [orders]);
  const alerts = useMemo(() => {
    const list = checkResult?.alerts || [];
    return list
      .map((alert, index) => ({ alert, index }))
      .sort(
        (a, b) =>
          SEVERITY_RANK[b.alert.severity] - SEVERITY_RANK[a.alert.severity] || a.index - b.index
      )
      .map((entry) => entry.alert);
  }, [checkResult]);

  const unhandled = alerts.filter((alert) => !handled[alert.alert_id]);
  const unhandledCritical = unhandled.filter((alert) => alert.severity === "CRITICAL");
  const hasValidOrders = payloadOrders.length > 0;
  const demographics = record?.demographics || {};
  const missing = missingCrclInputs(demographics);
  const crcl = checkResult?.crcl_ml_min;
  const allergies = (record?.allergies || []).filter((item) => (item.value || "").trim());
  const currentMeds = (record?.current_meds || []).filter((item) => (item.value || "").trim());
  const canPrintNow =
    Boolean(checkResult) && hasValidOrders && !checking && unhandled.length === 0;
  const printDisabled = checking || !hasValidOrders || !checkResult || unhandled.length > 0;

  const updateRow = (id, patch) =>
    onOrdersChange(orders.map((row) => (row.id === id ? { ...row, ...patch } : row)));

  const handleBrandChange = (row, value) => {
    const known = findGenericForBrand(value);
    updateRow(row.id, {
      brand_name: value,
      generic_name: known || (row.generic_auto ? "" : row.generic_name),
      generic_auto: Boolean(known),
    });
  };

  const addRow = () => onOrdersChange([...orders, newOrderRow()]);
  const removeRow = (id) => onOrdersChange(orders.filter((row) => row.id !== id));

  let statusCaption;
  if (!hasValidOrders) {
    statusCaption = "Nhập ít nhất một thuốc hợp lệ (tên thuốc + tổng liều mg/ngày) để kiểm tra và in đơn.";
  } else if (checking || !checkResult) {
    statusCaption = "Đang kiểm tra an toàn toàn bộ toàn đơn thuốc…";
  } else if (unhandledCritical.length > 0) {
    statusCaption = `Còn ${unhandledCritical.length} cảnh báo ĐỎ chưa ghi đè — cần lý do chuyên môn + xác nhận lần 2 trước khi in.`;
  } else if (unhandled.length > 0) {
    statusCaption = `Còn ${unhandled.length} cảnh báo chưa xử lý — bấm để xem & xác nhận trước khi in.`;
  } else if (alerts.length > 0) {
    statusCaption = "Đã xử lý toàn bộ cảnh báo — sẵn sàng in đơn.";
  } else if (checkResult?.review_notes?.length) {
    statusCaption = "Chưa đủ dữ liệu để rà soát đầy đủ. Cần bác sĩ kiểm tra các mục bên dưới.";
  } else {
    statusCaption = "Không phát hiện cảnh báo trong phạm vi danh mục đã kiểm tra.";
  }

  const printLabel = checking
    ? "Đang kiểm tra…"
    : !checkResult
      ? "Kê đơn & In"
      : unhandled.length > 0
        ? `Xử lý cảnh báo để in (${unhandled.length})`
        : "In đơn thuốc";

  return (
    <section className="card rx-card" aria-label="Kê đơn">
      <div className="rx-body">
        {(allergies.length > 0 || currentMeds.length > 0) && (
          <div className="rx-context">
            {allergies.length > 0 && (
              <div className="rx-context-row">
                <span className="mini-label">Dị ứng của bệnh nhân:</span>
                <div className="chip-row">
                  {allergies.map((item, index) => (
                    <span
                      key={index}
                      className={`chip ${item.verified ? "chip-danger-soft" : "chip-warn"}`}
                      title={item.quote || "Bác sĩ nhập thủ công"}
                    >
                      {item.verified ? "⛔" : "⚠"} {item.value}
                    </span>
                  ))}
                </div>
              </div>
            )}
            {currentMeds.length > 0 && (
              <div className="rx-context-row">
                <span className="mini-label">Thuốc đang dùng:</span>
                <div className="chip-row">
                  {currentMeds.map((item, index) => (
                    <span key={index} className="chip chip-soft" title={item.quote || ""}>
                      {item.value}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        <datalist id="clinguard-brands">
          {DRUG_BRANDS.map((item) => (
            <option key={item.brand_name} value={item.brand_name}>
              {item.generic_name}
            </option>
          ))}
        </datalist>

        <div className="rx-orders">
          {orders.length === 0 && (
            <div className="list-empty rx-empty">
              Chưa có thuốc trong đơn.
            </div>
          )}

          {orders.map((row, index) => {
            const complete = isRowComplete(row);
            const dose = Number(String(row.dose_mg_per_day ?? "").replace(",", "."));
            const freq = Number(row.frequency_per_day);
            const perDose =
              Number.isFinite(dose) && dose > 0 && Number.isFinite(freq) && freq > 0
                ? dose / freq
                : null;
            return (
              <div key={row.id} className={`rx-row${complete ? "" : " is-incomplete"}`}>
                <div className="rx-row-index">{index + 1}</div>
                <div className="rx-field rx-field-brand">
                  <label className="rx-mini-label" htmlFor={`brand-${row.id}`}>
                    Biệt dược / tên thuốc
                  </label>
                  <input
                    id={`brand-${row.id}`}
                    className="input"
                    list="clinguard-brands"
                    value={row.brand_name || ""}
                    onChange={(event) => handleBrandChange(row, event.target.value)}
                    placeholder="VD: Augmentin 625mg"
                    autoComplete="off"
                  />
                </div>
                <div className="rx-field rx-field-generic">
                  <label className="rx-mini-label" htmlFor={`generic-${row.id}`}>
                    Hoạt chất
                  </label>
                  <input
                    id={`generic-${row.id}`}
                    className="input"
                    value={row.generic_name || ""}
                    onChange={(event) =>
                      updateRow(row.id, { generic_name: event.target.value, generic_auto: false })
                    }
                    placeholder="Tự điền nếu nhận diện được"
                    autoComplete="off"
                  />
                </div>
                <div className="rx-field rx-field-dose">
                  <label className="rx-mini-label" htmlFor={`dose-${row.id}`}>
                    Tổng liều (mg/ngày)
                  </label>
                  <input
                    id={`dose-${row.id}`}
                    className="input"
                    type="number"
                    min={0}
                    step="any"
                    inputMode="decimal"
                    value={row.dose_mg_per_day ?? ""}
                    onChange={(event) => updateRow(row.id, { dose_mg_per_day: event.target.value })}
                    placeholder="VD: 1500"
                  />
                </div>
                <div className="rx-field rx-field-freq">
                  <label className="rx-mini-label" htmlFor={`freq-${row.id}`}>
                    Lần/ngày
                  </label>
                  <input
                    id={`freq-${row.id}`}
                    className="input"
                    type="number"
                    min={1}
                    max={24}
                    step={1}
                    value={row.frequency_per_day ?? ""}
                    onChange={(event) =>
                      updateRow(row.id, { frequency_per_day: event.target.value })
                    }
                  />
                </div>
                <div className="rx-field rx-field-perdose">
                  <span className="rx-mini-label">Mỗi lần</span>
                  <span className="rx-perdose">{perDose !== null ? `${formatNumber(perDose, 1)} mg` : "—"}</span>
                </div>
                <button
                  type="button"
                  className="icon-btn rx-remove"
                  title="Xoá thuốc khỏi đơn"
                  aria-label={`Xoá thuốc ${index + 1}`}
                  onClick={() => removeRow(row.id)}
                >
                  ✕
                </button>
              </div>
            );
          })}

          <div className="rx-orders-actions">
            <button type="button" className="btn btn-secondary btn-sm" onClick={addRow}>
              ＋ Thêm thuốc
            </button>
          </div>
        </div>

        {/* CrCl + kết quả kiểm tra */}
        <div className="rx-results" id="prescription-alerts">
          {checkResult?.review_notes?.length > 0 && <div className="review-notes" role="status">
            <strong>Giới hạn rà soát</strong><ul>{checkResult.review_notes.map((note) => <li key={note}>{note}</li>)}</ul>
          </div>}
          <div className="crcl-card">
            <div className="crcl-head">
                <span className="mini-label">Độ thanh thải creatinin</span>
              <span className="chip chip-mono">CrCl</span>
            </div>
            {crcl !== null && crcl !== undefined ? (
              <div className="crcl-value">
                <strong>{formatNumber(crcl, 2)}</strong>
                <span>mL/phút</span>
              </div>
            ) : (
              <div className="crcl-value is-empty">
                <strong>—</strong>
                <span>chưa đủ dữ liệu</span>
              </div>
            )}
            {missing.length > 0 && <p className="crcl-note">Thiếu {missing.join(", ")}.</p>}
          </div>

          <div className="rx-status">
            {checkError ? (
              <div className="inline-error" role="alert">
                ⚠ {checkError}
              </div>
            ) : null}

            {checking && checkResult && <div className="rx-updating" role="status">Đang cập nhật kết quả rà soát…</div>}
            {checking && !checkResult ? (
              <div className="inline-status" role="status">
                <span className="spinner spinner-sm" /> Đang kiểm tra toàn đơn thuốc…
              </div>
            ) : !hasValidOrders ? (
              null
            ) : checkResult && alerts.length === 0 ? (
              <div className="rx-safe" role="status">
                <span className="rx-safe-icon">✓</span>
                <div>
                  <strong>Không có cảnh báo trong phạm vi đã kiểm tra</strong>
                  <p>
                    {checkResult.review_notes?.length ? "Có mục cần rà soát thủ công." : "Đã cập nhật kết quả."}
                  </p>
                </div>
              </div>
            ) : checkResult && alerts.length > 0 ? (
              <div className="alert-list">
                <div className="alert-list-head">
                  <strong>{alerts.length} cảnh báo cần xem xét</strong>
                  <div className="chip-row">
                    {["CRITICAL", "WARNING", "INFO"].map((severity) => {
                      const count = alerts.filter((alert) => alert.severity === severity).length;
                      if (!count) return null;
                      return (
                        <span key={severity} className={`chip chip-${severity.toLowerCase()}`}>
                          {count} {SEVERITY_META[severity].label}
                        </span>
                      );
                    })}
                  </div>
                </div>
                {alerts.map((alert) => {
                  const entry = handled[alert.alert_id];
                  const sev = alert.severity.toLowerCase();
                  return (
                    <div key={alert.alert_id} className={`alert-card sev-${sev}${entry ? " is-handled" : ""}`}>
                      <div className="alert-card-head">
                        <span className={`tier-badge tier-${sev}`}>
                          {SEVERITY_META[alert.severity].name} • {SEVERITY_META[alert.severity].label}
                        </span>
                        <span className="alert-rule">{RULE_TYPE_LABELS[alert.rule_type] || alert.rule_type}</span>
                        {entry ? (
                          <span className="alert-done">
                            ✓ {entry.type === "override" ? "Đã ghi đè & ghi log" : "Đã xác nhận"}
                            {entry.entryHash ? ` • ${truncateHash(entry.entryHash, 8)}` : ""}
                          </span>
                        ) : (
                          <span className="alert-open">Chưa xử lý</span>
                        )}
                      </div>
                      <p className="alert-message">{alert.message}</p>
                      {alert.evidence_quote && (
                        <p className="alert-quote">
                          <span className="mini-label">Bằng chứng:</span> <q>{alert.evidence_quote}</q>
                        </p>
                      )}
                      {alert.recommendation && (
                        <p className="alert-reco">
                          <span className="mini-label">Khuyến nghị:</span> {alert.recommendation}
                        </p>
                      )}
                      <div className="alert-card-foot">
                        <span className="alert-id">{alert.alert_id}</span>
                        <button
                          type="button"
                          className={`btn btn-sm ${entry ? "btn-ghost" : sev === "critical" ? "btn-danger-outline" : sev === "warning" ? "btn-warning-outline" : "btn-info-outline"}`}
                          onClick={() => onOpenAlert(alert.alert_id)}
                        >
                          {entry ? "Xem chi tiết" : "Xem & xử lý"}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : null}
          </div>
        </div>

        {/* Hành động in */}
        <div className="rx-footer">
          <div className="rx-footer-status">
            <span className={`rx-footer-dot${canPrintNow ? " is-ok" : unhandledCritical.length > 0 ? " is-danger" : " is-warn"}`} />
            <span>{statusCaption}</span>
          </div>
          <button
            type="button"
            className="btn btn-primary btn-lg"
            onClick={onPrintClick}
            disabled={printDisabled}
          >
            {printLabel}
          </button>
        </div>
      </div>

      {/* Bản in (chỉ hiện khi in — @media print) */}
      {checkResult && hasValidOrders && (
        <div className="print-sheet" aria-hidden="true">
          <div className="print-head">
            <div>
              <h1>ĐƠN THUỐC</h1>
              <p>ClinGuard AI — Bệnh án {record?.template_name || "Bộ Y tế"}</p>
            </div>
            <div className="print-meta">
              <p>Mã bác sĩ: {doctorId || "—"}</p>
              <p>Phiên: {sessionId}</p>
              <p>Ngày in: {new Date().toLocaleString("vi-VN")}</p>
            </div>
          </div>

          <div className="print-patient">
            <p>
              <strong>Tuổi:</strong> {demographics.age ?? "—"} &nbsp;•&nbsp;
              <strong>Giới tính:</strong>{" "}
              {demographics.sex === "M" ? "Nam" : demographics.sex === "F" ? "Nữ" : "—"} &nbsp;•&nbsp;
              <strong>Cân nặng:</strong> {demographics.weight_kg ?? "—"} kg &nbsp;•&nbsp;
              <strong>Creatinin:</strong> {demographics.serum_creatinine_mg_dl ?? "—"} mg/dL &nbsp;•&nbsp;
              <strong>CrCl:</strong> {crcl !== null && crcl !== undefined ? `${formatNumber(crcl, 2)} mL/phút` : "—"}
            </p>
            <p>
              <strong>Chẩn đoán ICD-10:</strong>{" "}
              {(record?.suggested_icd10 || []).join(", ") || "—"}
            </p>
            <p>
              <strong>Dị ứng:</strong> {allergies.map((item) => item.value).join(", ") || "Không ghi nhận"}
            </p>
          </div>

          <table className="print-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Biệt dược</th>
                <th>Hoạt chất</th>
                <th>Tổng liều/ngày</th>
                <th>Lần/ngày</th>
              </tr>
            </thead>
            <tbody>
              {payloadOrders.map((order, index) => (
                <tr key={index}>
                  <td>{index + 1}</td>
                  <td>{order.brand_name}</td>
                  <td>{order.generic_name}</td>
                  <td>{formatNumber(order.dose_mg_per_day, 2)} mg</td>
                  <td>{order.frequency_per_day}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {alerts.filter((alert) => handled[alert.alert_id]?.type === "override").length > 0 && (
            <div className="print-overrides">
              <h2>Ghi đè cảnh báo đã ghi nhật ký kiểm toán</h2>
              {alerts
                .filter((alert) => handled[alert.alert_id]?.type === "override")
                .map((alert) => {
                  const entry = handled[alert.alert_id];
                  return (
                    <p key={alert.alert_id}>
                      [{SEVERITY_META[alert.severity].label}] {RULE_TYPE_LABELS[alert.rule_type] || alert.rule_type} (
                      {alert.alert_id}) — {reasonLabel(entry.reasonCode)}: {entry.justificationText} (hash:{" "}
                      {entry.entryHash})
                    </p>
                  );
                })}
            </div>
          )}

          <div className="print-sign">
            <div>
              <p>Bác sĩ kê đơn</p>
              <p className="print-sign-space">(Ký, ghi rõ họ tên)</p>
            </div>
            <div className="print-disclaimer">
              Bản in hỗ trợ từ ClinGuard AI (offline). Bác sĩ chịu trách nhiệm rà soát và ký xác nhận
              trước khi sử dụng.
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
