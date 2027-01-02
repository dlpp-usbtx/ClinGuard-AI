import { useId, useState } from "react";
import RecordEvidence from "./RecordEvidence.jsx";
import { sectionBmi, sectionEntities } from "../utils/sectionRecord.js";
import { API_BASE_URL } from "../api/client.js";

const manual = (value) => ({ value, quote: "", utterance_id: "", verified: false });

function RecordSection({ section, record, onChangeField, onFocus, activeUtteranceId }) {
  const id = useId();
  const readOnly = !onChangeField;
  const count = section.fields.filter((field) => sectionEntities(record.fields[field.key]).length).length;
  const [open, setOpen] = useState(() => Boolean(section.default_open || count));
  const evidence = (entity) => entity?.value?.trim() && (entity.quote || !readOnly) && (
    <RecordEvidence entity={entity} onFocus={onFocus} active={Boolean(activeUtteranceId && entity.utterance_id === activeUtteranceId)} />
  );

  return (
    <details className="section-record-panel" data-section={section.key}
      open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <span>{section.label}</span>
        <span className="section-record-count">{count ? `${count} mục đã ghi` : "Chưa có dữ liệu"}</span>
      </summary>
      <div className="section-record-grid">
        {section.fields.map((field) => {
          const inputId = `${id}-${field.key}`;
          const raw = record.fields[field.key];
          const wide = field.kind === "textarea" || field.kind === "list";
          const label = <label htmlFor={inputId}>{field.label}</label>;
          const common = { id: inputId, className: "input", placeholder: "Chưa ghi nhận" };
          if (field.kind === "calculated") {
            const bmi = sectionBmi(record);
            return (
              <div key={field.key} className="section-record-field">
                {label}
                <output id={inputId} className="input bmi-output">
                  {bmi === null ? "Chưa đủ dữ liệu" : bmi.toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}
                </output>
              </div>
            );
          }

          if (readOnly) {
            const entities = sectionEntities(raw);
            return (
              <div key={field.key} className={wide ? "section-record-field section-record-wide" : "section-record-field"}>
                <span id={inputId}>{field.label}</span>
                {entities.length ? entities.map((entity, index) => (
                  <div key={index} className="section-record-value">
                    {field.options?.find((option) => option.value === entity.value)?.label ?? entity.value}
                    {evidence(entity)}
                  </div>
                )) : <span className="section-record-empty">Chưa ghi nhận</span>}
              </div>
            );
          }

          if (field.kind === "list") {
            const items = raw || [];
            return (
              <div key={field.key} className="section-record-field section-record-wide">
                <span id={inputId}>{field.label}</span>
                {items.map((entity, index) => (
                  <div key={index} className="section-record-list-item">
                    <div className="section-record-list-row">
                      <input className="input" aria-label={`${field.label} ${index + 1}`}
                        value={entity.value} placeholder="Chưa ghi nhận"
                        onChange={(event) => onChangeField(field.key, items.map((item, i) => i === index ? manual(event.target.value) : item))} />
                      <button type="button" className="btn-ghost btn-xs"
                        aria-label={`Xóa ${field.label.toLowerCase()} ${index + 1}`}
                        onClick={() => onChangeField(field.key, items.filter((_, i) => i !== index))}>Xóa</button>
                    </div>
                    {evidence(entity)}
                  </div>
                ))}
                {items.length === 0 && <span className="section-record-empty">Chưa ghi nhận</span>}
                <button type="button" className="btn-ghost btn-xs section-record-add" aria-label={`Thêm ${field.label.toLowerCase()}`}
                  onClick={() => onChangeField(field.key, [...items, manual("")])}>+ Thêm mục</button>
              </div>
            );
          }

          const controls = {
            ...common,
            value: raw?.value ?? "",
            onChange: (event) => onChangeField(field.key, event.target.value === "" ? null : manual(event.target.value)),
          };
          return (
            <div key={field.key} className={wide ? "section-record-field section-record-wide" : "section-record-field"}>
              {label}
              {field.kind === "select" ? (
                <select {...controls}>
                  <option value="">Chưa ghi nhận</option>
                  {field.options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
                </select>
              ) : field.kind === "textarea" ? (
                <textarea {...controls} rows={2} />
              ) : field.kind === "integer" || field.kind === "number" ? (
                <input {...controls} type="number" min="0" step={field.kind === "integer" ? "1" : "any"} />
              ) : (
                <input {...controls} type={field.kind} />
              )}
              {evidence(raw)}
            </div>
          );
        })}
      </div>
    </details>
  );
}

export default function SectionRecordForm({ template, record, onChange, onFocus, activeUtteranceId }) {
  function updateField(key, value) {
    const fields = { ...record.fields };
    if (value === null || (Array.isArray(value) && value.length === 0)) delete fields[key];
    else fields[key] = value;
    onChange({ ...record, fields });
  }

  return (
    <div className="section-record">
      <div className="section-record-source">
        <span className="chip chip-mono">{template.source_code || template.official_code}</span>
        <span>{template.source}</span>
        {template.source_file && (
          <a href={`${API_BASE_URL}/api/templates/${encodeURIComponent(template.template_id)}/source`}>Tải mẫu Word gốc</a>
        )}
      </div>
      {template.form_sections.map((section) => (
        <RecordSection key={section.key} section={section} record={record}
          onChangeField={onChange ? updateField : undefined} onFocus={onFocus} activeUtteranceId={activeUtteranceId} />
      ))}
    </div>
  );
}
