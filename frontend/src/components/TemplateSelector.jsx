export default function TemplateSelector({ templates, value, onChange }) {
  const list = (templates || []).filter((template) => template.source_code && template.is_active);

  return (
    <section className="card template-card" aria-labelledby="template-heading">
      <div className="template-row">
        <label id="template-heading" className="field-label" htmlFor="template-select">
          Mẫu bệnh án
        </label>
        <div className="select-wrap">
          <select
            id="template-select"
            className="select select-lg"
            value={value || ""}
            onChange={(event) => onChange(event.target.value)}
            disabled={!list.length}
          >
            <option value="" disabled>
              {list.length ? "Chọn mẫu bệnh án…" : "Đang tải danh mục mẫu…"}
            </option>
            <optgroup label="Phu luc 2. Mau benh an">
              {list.map((template) => (
                <option key={template.template_id} value={template.template_id}>
                  {`${template.source_code} · ${template.name}`}
                </option>
              ))}
            </optgroup>
          </select>
        </div>
      </div>

    </section>
  );
}
