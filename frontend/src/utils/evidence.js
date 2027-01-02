/** Helpers to walk all grounded entities of an extracted medical record. */

export const CORE_FIELD_LABELS = {
  chief_complaint: "Lý do vào viện",
  history_of_present_illness: "Quá trình bệnh lý",
  past_medical_history: "Tiền sử bản thân / gia đình",
  allergies: "Tiền sử dị ứng",
  current_meds: "Thuốc đang dùng",
  clinical_examination: "Khám bệnh",
};

export const LIST_FIELDS = [
  "past_medical_history",
  "allergies",
  "current_meds",
  "clinical_examination",
];

/**
 * Flatten every grounded entity of `record` (core + specialty fields).
 * @returns {{key: string, sectionKey: string, label: string, value: string, quote: string, utteranceId: string, verified: boolean}[]}
 */
export function collectEvidence(record, template) {
  if (!record) return [];
  const items = [];

  const push = (sectionKey, label, entity) => {
    if (!entity) return;
    items.push({
      key: `${sectionKey}:${items.length}`,
      sectionKey,
      label,
      value: entity.value || "(chưa nhập)",
      quote: entity.quote || "",
      utteranceId: entity.utterance_id || "",
      verified: entity.verified === true,
    });
  };

  if (record.fields && template?.form_sections?.length) {
    for (const section of template.form_sections) {
      for (const field of section.fields) {
        const value = record.fields[field.key];
        for (const entity of Array.isArray(value) ? value : [value]) {
          if (entity?.quote) push(field.key, field.label, entity);
        }
      }
    }
    return items;
  }

  push("chief_complaint", CORE_FIELD_LABELS.chief_complaint, record.chief_complaint);
  push(
    "history_of_present_illness",
    CORE_FIELD_LABELS.history_of_present_illness,
    record.history_of_present_illness
  );

  for (const field of LIST_FIELDS) {
    for (const entity of record[field] || []) {
      push(field, CORE_FIELD_LABELS[field], entity);
    }
  }

  const labels = Object.fromEntries(
    (template?.add_on_fields || []).map((field) => [field.key, field.label])
  );
  for (const [key, entity] of Object.entries(record.specialty_fields || {})) {
    push(`specialty:${key}`, labels[key] || key, entity);
  }
  return items;
}

/** Map utterance_id -> array of verified quotes to highlight in the transcript. */
export function quotesByUtterance(evidence) {
  const map = new Map();
  for (const item of evidence) {
    if (!item.verified || !item.utteranceId || !item.quote) continue;
    if (!map.has(item.utteranceId)) map.set(item.utteranceId, []);
    map.get(item.utteranceId).push(item.quote);
  }
  return map;
}
