import { useMemo } from "react";

/**
 * TemplateSelector — choose one of the 29 Ministry-of-Health standard medical
 * record templates (loaded from GET /api/templates). Displays the "1 common
 * core + specialty add-on fields" structure that is injected into the LLM prompt.
 */
export default function TemplateSelector({ templates, value, onChange }) {
  const list = templates || [];
  const grouped = useMemo(() => {
    const map = new Map();
    for (const template of list) {
      const key = template.specialty || "Khác";
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(template);
    }
    return Array.from(map.entries());
  }, [list]);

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
            {grouped.map(([specialty, items]) => (
              <optgroup key={specialty} label={specialty}>
                {items.map((template) => (
                  <option key={template.template_id} value={template.template_id}>
                    {template.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>
      </div>

    </section>
  );
}
