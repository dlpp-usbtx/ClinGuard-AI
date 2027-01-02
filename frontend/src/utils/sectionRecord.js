import { calculateBmi } from "./anthropometrics.js";

export function sectionEntities(value) {
  return (Array.isArray(value) ? value : [value]).filter((entity) => entity?.value?.trim());
}

export function sectionDemographics(record) {
  const fields = record.fields;
  const number = (key) => {
    const value = fields[key]?.value?.trim();
    return value && Number.isFinite(Number(value)) ? Number(value) : null;
  };
  return {
    age: number("age"),
    sex: fields.sex?.value || null,
    weight_kg: number("weight_kg"),
    height_cm: number("height_cm"),
    serum_creatinine_mg_dl: number("serum_creatinine_mg_dl"),
  };
}

export function sectionBmi(record) {
  const { weight_kg, height_cm } = sectionDemographics(record);
  return calculateBmi(weight_kg, height_cm);
}

export function sectionRecordForSave(record) {
  const fields = {};
  for (const [key, value] of Object.entries(record.fields)) {
    const entities = sectionEntities(value);
    if (entities.length) fields[key] = Array.isArray(value) ? entities : entities[0];
  }
  return { ...record, fields };
}
