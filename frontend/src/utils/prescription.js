/** Prescription row helpers shared by App and PrescriptionForm. */
import { findGenericForBrand } from "../data/drugCatalog.js";
import { uid } from "./text.js";

export function newOrderRow(overrides = {}) {
  return {
    id: uid("ord"),
    brand_name: "",
    generic_name: "",
    dose_mg_per_day: "",
    frequency_per_day: 2,
    ...overrides,
  };
}

/**
 * Convert an editable grid row into a valid DrugOrderItem payload, or null
 * when the row is incomplete (never send invalid rows to the rules engine).
 */
export function toOrderPayload(row) {
  const brand = String(row?.brand_name ?? "").trim();
  const dose = Number(String(row?.dose_mg_per_day ?? "").trim().replace(",", "."));
  if (!brand || !Number.isFinite(dose) || dose <= 0) return null;

  const generic =
    String(row?.generic_name ?? "").trim() || findGenericForBrand(brand) || brand;
  const rawFrequency = Number(row?.frequency_per_day);
  const frequency = Number.isFinite(rawFrequency)
    ? Math.min(24, Math.max(1, Math.round(rawFrequency)))
    : 2;

  return {
    brand_name: brand,
    generic_name: generic,
    dose_mg_per_day: Math.round(dose * 100) / 100,
    frequency_per_day: frequency,
  };
}

export function buildOrderPayloads(rows) {
  return (rows || []).map(toOrderPayload).filter(Boolean);
}

export function isRowComplete(row) {
  return toOrderPayload(row) !== null;
}
