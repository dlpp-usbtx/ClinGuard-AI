export function calculateBmi(weightKg, heightCm) {
  if (!Number.isFinite(weightKg) || weightKg <= 0 || !Number.isFinite(heightCm) || heightCm <= 0) {
    return null;
  }
  const heightMeters = heightCm / 100;
  const bmi = weightKg / heightMeters ** 2;
  return Number.isFinite(bmi) ? Number(bmi.toFixed(1)) : null;
}
