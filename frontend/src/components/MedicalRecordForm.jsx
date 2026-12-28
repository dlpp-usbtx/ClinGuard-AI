import { useEffect, useMemo, useRef, useState } from "react";
import { collectEvidence } from "../utils/evidence.js";

const LIST_FIELDS = [
  {
    key: "past_medical_history",
    label: "Tiền sử bản thân / gia đình",
    placeholder: "VD: Tăng huyết áp 5 năm…",
  },
  {
    key: "allergies",
    label: "Tiền sử dị ứng",
    placeholder: "VD: Penicillin (nổi mề đay)…",
    emphasis: true,
  },
  {
    key: "current_meds",
    label: "Thuốc đang dùng",
    placeholder: "VD: Amlodipine 5mg mỗi ngày…",
  },
  {
    key: "clinical_examination",
    label: "Khám bệnh (toàn thân & các cơ quan)",
    placeholder: "VD: Ran ẩm đáy phổi phải…",
  },
];

function toNullableNumber(raw, { integer = false } = {}) {
  const text = String(raw ?? "").trim().replace(",", ".");
  if (!text) return null;
  const value = Number(text);
  if (!Number.isFinite(value)) return null;
  return integer ? Math.trunc(value) : Math.round(value * 1000) / 1000;
}

function parseIcdCodes(text) {
  const codes = String(text || "")
    .toUpperCase()
    .split(/[\s,;]+/)
    .map((code) => code.trim())
    .filter(Boolean);
  return Array.from(new Set(codes)).slice(0, 10);
}

/** Provenance chip: verified (green), unverified warning (amber border), or manual entry. */
function Evidence({ entity, onFocus, active }) {
  if (!entity) return null;
  const quote = String(entity.quote || "").trim();
  const verified = entity.verified === true;
  const canFocus = Boolean(quote && entity.utterance_id);

  if (!quote) {
    return (
      <div className="evidence evidence-manual">
        <span className="evidence-icon" aria-hidden="true">✎</span>
        <span className="evidence-text">
          <span className="evidence-label">Bác sĩ nhập thủ công — không có trích dẫn hội thoại</span>
        </span>
      </div>
    );
  }

  const className = `evidence ${verified ? "evidence-verified" : "evidence-unverified"}${
    active ? " evidence-active" : ""
  }`;
  const content = (
    <>
      <span className="evidence-icon" aria-hidden="true">{verified ? "✓" : "⚠"}</span>
      <span className="evidence-text">
        <span className="evidence-label">
          {verified
            ? `Đã kiểm chứng nguyên văn • ${entity.utterance_id}`
            : `Chưa kiểm chứng — không tìm thấy nguyên văn trong hội thoại (${entity.utterance_id || "?"})`}
        </span>
        <q className="evidence-quote">{entity.quote}</q>
      </span>
    </>
  );

  if (canFocus) {
    return (
      <button
        type="button"
        className={className}
        onClick={() => onFocus(entity.utterance_id)}
        title="Bấm để xem nguyên văn trong hội thoại bên trái"
      >
        {content}
      </button>
    );
  }
  return <div className={className}>{content}</div>;
}

/** Single optional grounded entity (chief complaint, HPI, specialty add-on). */
function EntityField({
  label,
  hint,
  entity,
  onChangeValue,
  onAdd,
  addLabel = "Bổ sung thủ công",
  onFocus,
  activeUtteranceId,
}) {
  if (!entity) {
    return (
      <div className="entity-block entity-null">
        <div className="entity-head">
          <span className="entity-label">{label}</span>
          {hint && <span className="entity-hint">{hint}</span>}
          <span className="badge-null">null — không có trong hội thoại</span>
        </div>
        {onAdd && (
          <button type="button" className="btn-ghost btn-xs" onClick={onAdd}>
            ＋ {addLabel}
          </button>
        )}
      </div>
    );
  }

  const verified = entity.verified === true;
  const active = Boolean(entity.utterance_id) && entity.utterance_id === activeUtteranceId;

  return (
    <div
      className={`entity-block ${verified ? "is-verified" : "is-unverified"}${
        active ? " is-active" : ""
      }`}
    >
      <div className="entity-head">
        <span className="entity-label">{label}</span>
        {hint && <span className="entity-hint">{hint}</span>}
      </div>
      <textarea
        className="input entity-input"
        rows={2}
        value={entity.value || ""}
        onChange={(event) => onChangeValue(event.target.value)}
        placeholder="Chưa có thông tin"
      />
      <Evidence entity={entity} onFocus={onFocus} active={active} />
    </div>
  );
}

/** Editable list of grounded entities (past history, allergies, meds, exam…). */
function EntityList({
  label,
  placeholder,
  items,
  emphasis = false,
  onUpdate,
  onRemove,
  onAdd,
  onFocus,
  activeUtteranceId,
}) {
  return (
    <div className={`list-field${emphasis ? " is-emphasis" : ""}`}>
      <div className="list-head">
        <span className="entity-label">{label}</span>
        <span className="list-count">{items.length}</span>
      </div>
      {items.length === 0 && <div className="list-empty">Không có thông tin trong hội thoại ([])</div>}
      {items.map((entity, index) => {
        const verified = entity.verified === true;
        const active =
          Boolean(entity.utterance_id) && entity.utterance_id === activeUtteranceId;
        return (
          <div
            key={index}
            className={`entity-block list-item ${verified ? "is-verified" : "is-unverified"}${
              active ? " is-active" : ""
            }`}
          >
            <div className="list-item-row">
              <input
                className="input"
                value={entity.value || ""}
                onChange={(event) => onUpdate(index, event.target.value)}
                placeholder={placeholder}
                aria-label={`${label} — mục ${index + 1}`}
              />
              <button
                type="button"
                className="icon-btn"
                title="Xoá mục này"
                aria-label={`Xoá mục ${index + 1} của ${label}`}
                onClick={() => onRemove(index)}
              >
                ✕
              </button>
            </div>
            <Evidence entity={entity} onFocus={onFocus} active={active} />
          </div>
        );
      })}
      <button type="button" className="btn-ghost btn-xs" onClick={onAdd}>
        ＋ Thêm mục thủ công
      </button>
    </div>
  );
}

/**
 * MedicalRecordForm — renders the extracted record using the exact structure of
 * the selected MoH template: common core + specialty add-on fields. Every
 * grounded entity shows its verbatim provenance; unverified entities get a
 * warning border so fabricated data is never mistaken for evidence.
 */
const LLM_CONNECTION_ERROR_CODES = new Set([
  "LLM_DNS_ERROR",
  "LLM_TIMEOUT",
  "LLM_CONNECT_ERROR",
  "LLM_SSL_ERROR",
  "LLM_TUNNEL_OFFLINE",
  "LLM_BAD_GATEWAY",
  "LLM_SERVICE_UNAVAILABLE",
  "LLM_GATEWAY_TIMEOUT",
  "LLM_ENDPOINT_NOT_FOUND",
  "LLM_AUTH_ERROR",
  "LLM_REMOTE_DISALLOWED",
  "LLM_INVALID_URL",
]);

function isLlmConnectionError(errorCode, errorMessage) {
  if (errorCode && LLM_CONNECTION_ERROR_CODES.has(errorCode)) return true;
  return /colab llm|tunnel|mất kết nối|quá thời gian chờ|không phân giải|502|503|504|530/i.test(
    String(errorMessage || "")
  );
}

export default function MedicalRecordForm({
  record,
  template,
  extracting,
  extractError,
  extractErrorCode,
  hasUtterances,
  onRetry,
  onOpenLlmSettings,
  onCreateManualRecord,
  onChange,
  onFocusUtterance,
  activeUtteranceId,
}) {
  const [icdText, setIcdText] = useState("");
  const icdRef = useRef(null);

  useEffect(() => {
    if (typeof document !== "undefined" && document.activeElement === icdRef.current) return;
    setIcdText((record?.suggested_icd10 || []).join(", "));
  }, [record]);

  const evidence = useMemo(() => collectEvidence(record, template), [record, template]);
  const verifiedCount = evidence.filter((item) => item.verified).length;
  const unverifiedCount = evidence.length - verifiedCount;

  const heading = (
    <div className="card-head">
      <div>
        <h2 id="record-heading" className="card-title">
          Bệnh án điện tử{" "}
          {record?.template_name ? <span className="title-soft">— {record.template_name}</span> : null}
        </h2>
        <p className="card-sub">
          Trích xuất theo mẫu Bộ Y tế • mỗi thông tin neo vào trích dẫn nguyên văn của hội thoại
        </p>
      </div>
      {record && (
        <div className="record-head-pills">
          <span className="chip chip-ok">✓ {verifiedCount} đã kiểm chứng</span>
          {unverifiedCount > 0 && (
            <span className="chip chip-warn">⚠ {unverifiedCount} chưa kiểm chứng</span>
          )}
        </div>
      )}
    </div>
  );

  if (extracting) {
    return (
      <section className="card record-card" aria-busy="true" aria-labelledby="record-heading">
        <div className="card-head">
          <div>
            <h2 id="record-heading" className="card-title">
              Bệnh án điện tử{" "}
              {template?.name ? <span className="title-soft">— {template.name}</span> : null}
            </h2>
            <p className="card-sub">Local LLM + kiểm chứng chuỗi con (verify_quotes)</p>
          </div>
          <span className="pill pill-brand">Đang trích xuất</span>
        </div>
        <div className="record-state" role="status">
          <span className="spinner" />
          <div>
            <strong>Đang trích xuất &amp; kiểm chứng bệnh án…</strong>
            <p>
              Local LLM điền đúng các mục của mẫu {template?.name || "Bộ Y tế"}, sau đó từng trích dẫn
              được đối chiếu chuỗi con với hội thoại gốc. Mục nào không có trong hội thoại sẽ để trống
              (null).
            </p>
          </div>
        </div>
      </section>
    );
  }

  if (extractError) {
    const isTunnelError = isLlmConnectionError(extractErrorCode, extractError);
    return (
      <section className="card record-card" aria-labelledby="record-heading">
        <div className="card-head">
          <div>
            <h2 id="record-heading" className="card-title">
              Bệnh án điện tử{" "}
              {template?.name ? <span className="title-soft">— {template.name}</span> : null}
            </h2>
            <p className="card-sub">Chưa thể hoàn tất trích xuất</p>
          </div>
        </div>
        <div className="record-state record-state-error" role="alert">
          <span className="state-icon">⚠</span>
          <div className="record-error-content">
            <strong>{isTunnelError ? "Mất kết nối tới Colab LLM" : "Không trích xuất được bệnh án"}</strong>
            <p>{extractError}</p>
            <div className="record-error-actions">
              {isTunnelError && onOpenLlmSettings && (
                <button type="button" className="figma-primary btn-sm" onClick={onOpenLlmSettings}>
                  Mở cài đặt link LLM
                </button>
              )}
              {hasUtterances && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
                  Thử trích xuất lại
                </button>
              )}
              {onCreateManualRecord && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={onCreateManualRecord}>
                  Tạo bệnh án nhập tay
                </button>
              )}
            </div>
          </div>
        </div>
      </section>
    );
  }

  if (!record) {
    return (
      <section className="card record-card" aria-labelledby="record-heading">
        <div className="card-head">
          <div>
            <h2 id="record-heading" className="card-title">
              Bệnh án điện tử{" "}
              {template?.name ? <span className="title-soft">— {template.name}</span> : null}
            </h2>
            <p className="card-sub">Phần I Hành chính • Lý do vào viện • Bệnh sử • Tiền sử • Khám bệnh • ICD-10 • Mục đặc thù</p>
          </div>
        </div>
        <div className="record-state record-state-empty">
          <div>
            <strong>Chưa có bệnh án để hiển thị</strong>
            <p>
              {hasUtterances
                ? "Chọn mẫu bệnh án Bộ Y tế ở trên để trích xuất hội thoại theo đúng cấu trúc mẫu."
                : "Hãy ghi âm, tải tệp .wav hoặc chọn hội thoại mẫu ở cột bên trái. Hệ thống sẽ tự động trích xuất và neo từng thông tin vào nguyên văn hội thoại."}
            </p>
          </div>
        </div>
      </section>
    );
  }

  const update = (patch) => onChange({ ...record, ...patch });
  const demographics = record.demographics || {};
  const updateDemo = (patch) => update({ demographics: { ...demographics, ...patch } });

  const updateList = (field, index, value) => {
    const next = (record[field] || []).map((item, i) => (i === index ? { ...item, value } : item));
    update({ [field]: next });
  };
  const removeFromList = (field, index) => {
    update({ [field]: (record[field] || []).filter((_, i) => i !== index) });
  };
  const addToList = (field) => {
    update({
      [field]: [...(record[field] || []), { value: "", quote: "", utterance_id: "", verified: false }],
    });
  };

  const addOns = template?.add_on_fields || [];

  return (
    <section className="card record-card" aria-labelledby="record-heading">
      {heading}

      <div className="record-body">
        <div className="record-banner">
          <span className="chip chip-mono">{record.template_id}</span>
        </div>

        {/* Phần I — Hành chính */}
        <fieldset className="record-section">
          <legend>
            <span className="section-index">I</span> Hành chính &amp; nhân trắc
          </legend>
          <div className="demo-grid">
            <label className="field">
              <span className="field-label">Tuổi</span>
              <input
                type="number"
                className="input"
                min={0}
                max={120}
                step={1}
                value={demographics.age ?? ""}
                placeholder="Chưa có"
                onChange={(event) => {
                  const value = toNullableNumber(event.target.value, { integer: true });
                  updateDemo({ age: value === null ? null : Math.min(120, Math.max(0, value)) });
                }}
              />
            </label>
            <label className="field">
              <span className="field-label">Giới tính</span>
              <select
                className="select"
                value={demographics.sex ?? ""}
                onChange={(event) => updateDemo({ sex: event.target.value || null })}
              >
                <option value="">Chưa có</option>
                <option value="M">Nam (M)</option>
                <option value="F">Nữ (F)</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Cân nặng (kg)</span>
              <input
                type="number"
                className="input"
                min={0}
                step="any"
                value={demographics.weight_kg ?? ""}
                placeholder="Chưa có"
                onChange={(event) => {
                  const value = toNullableNumber(event.target.value);
                  updateDemo({ weight_kg: value === null ? null : Math.max(0, value) });
                }}
              />
            </label>
            <label className="field">
              <span className="field-label">Creatinin máu (mg/dL)</span>
              <input
                type="number"
                className="input"
                min={0}
                step="any"
                value={demographics.serum_creatinine_mg_dl ?? ""}
                placeholder="Chưa có"
                onChange={(event) => {
                  const value = toNullableNumber(event.target.value);
                  updateDemo({ serum_creatinine_mg_dl: value === null ? null : Math.max(0, value) });
                }}
              />
            </label>
          </div>
          <p className="section-hint">
            Không tự điền giá trị mặc định: thiếu bất kỳ thông số nào (tuổi, cân nặng, giới tính,
            creatinin) thì CrCl để trống (null) và bác sĩ cần bổ sung trước khi kiểm tra liều theo thận.
          </p>
        </fieldset>

        {/* Lý do vào viện & bệnh sử */}
        <fieldset className="record-section">
          <legend>
            <span className="section-index">II</span> Lý do vào viện &amp; quá trình bệnh lý
          </legend>
          <EntityField
            label="Lý do vào viện"
            entity={record.chief_complaint}
            onChangeValue={(value) => update({ chief_complaint: { ...record.chief_complaint, value } })}
            onAdd={() =>
              update({ chief_complaint: { value: "", quote: "", utterance_id: "", verified: false } })
            }
            addLabel="Thêm lý do vào viện"
            onFocus={onFocusUtterance}
            activeUtteranceId={activeUtteranceId}
          />
          <EntityField
            label="Quá trình bệnh lý (bệnh sử)"
            entity={record.history_of_present_illness}
            onChangeValue={(value) =>
              update({ history_of_present_illness: { ...record.history_of_present_illness, value } })
            }
            onAdd={() =>
              update({
                history_of_present_illness: { value: "", quote: "", utterance_id: "", verified: false },
              })
            }
            addLabel="Thêm bệnh sử"
            onFocus={onFocusUtterance}
            activeUtteranceId={activeUtteranceId}
          />
        </fieldset>

        {/* Tiền sử & thuốc */}
        <fieldset className="record-section">
          <legend>
            <span className="section-index">III</span> Tiền sử bệnh, dị ứng &amp; thuốc đang dùng
          </legend>
          <div className="list-grid">
            {LIST_FIELDS.map((field) => (
              <EntityList
                key={field.key}
                label={field.label}
                placeholder={field.placeholder}
                emphasis={field.emphasis}
                items={record[field.key] || []}
                onUpdate={(index, value) => updateList(field.key, index, value)}
                onRemove={(index) => removeFromList(field.key, index)}
                onAdd={() => addToList(field.key)}
                onFocus={onFocusUtterance}
                activeUtteranceId={activeUtteranceId}
              />
            ))}
          </div>
        </fieldset>

        {/* Chẩn đoán */}
        <fieldset className="record-section">
          <legend>
            <span className="section-index">IV</span> Chẩn đoán sơ bộ — ICD-10
          </legend>
          <label className="field">
            <span className="field-label">Mã ICD-10 gợi ý (cách nhau bằng dấu phẩy)</span>
            <input
              ref={icdRef}
              className="input"
              value={icdText}
              placeholder="VD: J18.9, R05"
              onChange={(event) => {
                setIcdText(event.target.value);
                update({ suggested_icd10: parseIcdCodes(event.target.value) });
              }}
              onBlur={() => setIcdText((record.suggested_icd10 || []).join(", "))}
            />
          </label>
          {(record.suggested_icd10 || []).length > 0 && (
            <div className="chip-row">
              {record.suggested_icd10.map((code) => (
                <span key={code} className="chip chip-icd">
                  {code}
                </span>
              ))}
            </div>
          )}
        </fieldset>

        {/* Mục đặc thù */}
        <fieldset className="record-section">
          <legend>
            <span className="section-index">V</span> Mục đặc thù chuyên khoa —{" "}
            {template?.specialty || "theo mẫu Bộ Y tế"}
          </legend>
          {addOns.length === 0 && (
            <div className="list-empty">Mẫu này không có mục đặc thù bổ sung.</div>
          )}
          <div className="specialty-grid">
            {addOns.map((field) => {
              const entity = record.specialty_fields?.[field.key] ?? null;
              return (
                <EntityField
                  key={field.key}
                  label={field.label}
                  hint={field.hint || ""}
                  entity={entity}
                  onChangeValue={(value) =>
                    update({
                      specialty_fields: {
                        ...record.specialty_fields,
                        [field.key]: { ...entity, value },
                      },
                    })
                  }
                  onAdd={() =>
                    update({
                      specialty_fields: {
                        ...record.specialty_fields,
                        [field.key]: { value: "", quote: "", utterance_id: "", verified: false },
                      },
                    })
                  }
                  addLabel="Bổ sung thủ công"
                  onFocus={onFocusUtterance}
                  activeUtteranceId={activeUtteranceId}
                />
              );
            })}
          </div>
        </fieldset>
      </div>
    </section>
  );
}
