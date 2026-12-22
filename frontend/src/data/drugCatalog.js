/**
 * Frontend suggestion catalogue mirroring the 10 seeded drugs / 23 brands
 * (knowledge.drug_brands). Used only for datalist autocomplete and auto-filling
 * the generic name. The backend safety engine resolves brands authoritatively.
 */
export const DRUG_BRANDS = [
  { brand_name: "Paracetamol 500mg", generic_name: "Paracetamol" },
  { brand_name: "Hapacol 500mg", generic_name: "Paracetamol" },
  { brand_name: "Panadol 500mg", generic_name: "Paracetamol" },
  { brand_name: "Ibuprofen 400mg", generic_name: "Ibuprofen" },
  { brand_name: "Ibuprofen 200mg", generic_name: "Ibuprofen" },
  { brand_name: "Amoxicillin 500mg", generic_name: "Amoxicillin" },
  { brand_name: "Amoxicillin 250mg", generic_name: "Amoxicillin" },
  { brand_name: "Augmentin 625mg", generic_name: "Amoxicillin/Clavulanic acid" },
  { brand_name: "Augmentin 1g", generic_name: "Amoxicillin/Clavulanic acid" },
  { brand_name: "Azithromycin 250mg", generic_name: "Azithromycin" },
  { brand_name: "Azithromycin 500mg", generic_name: "Azithromycin" },
  { brand_name: "Zithromax 250mg", generic_name: "Azithromycin" },
  { brand_name: "Levofloxacin 500mg", generic_name: "Levofloxacin" },
  { brand_name: "Levofloxacin 750mg", generic_name: "Levofloxacin" },
  { brand_name: "Ceftriaxone 1g", generic_name: "Ceftriaxone" },
  { brand_name: "Ceftriaxone 2g", generic_name: "Ceftriaxone" },
  { brand_name: "Aspirin 81mg", generic_name: "Aspirin" },
  { brand_name: "Aspirin 325mg", generic_name: "Aspirin" },
  { brand_name: "Warfarin 5mg", generic_name: "Warfarin" },
  { brand_name: "Warfarin 2.5mg", generic_name: "Warfarin" },
  { brand_name: "Metformin 500mg", generic_name: "Metformin" },
  { brand_name: "Metformin 850mg", generic_name: "Metformin" },
  { brand_name: "Glucophage 500mg", generic_name: "Metformin" },
];

const STRENGTH_SUFFIX = /\s*\d+(?:[.,]\d+)?\s*(?:mg|mcg|g|ml|iu|%)(?:\s*\/\s*\d+(?:[.,]\d+)?\s*(?:mg|mcg|g|ml))?\s*$/i;

function normalize(text) {
  return String(text || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

function brandRoot(brand) {
  return normalize(brand).replace(STRENGTH_SUFFIX, "").trim();
}

/** Find the generic name for a typed brand ("augmentin 625 mg" -> co-amoxiclav). */
export function findGenericForBrand(brandName) {
  const key = normalize(brandName);
  if (!key) return "";
  const exact = DRUG_BRANDS.find((item) => normalize(item.brand_name) === key);
  if (exact) return exact.generic_name;
  const root = brandRoot(brandName);
  if (!root) return "";
  const byRoot = DRUG_BRANDS.find((item) => brandRoot(item.brand_name) === root);
  return byRoot ? byRoot.generic_name : "";
}
