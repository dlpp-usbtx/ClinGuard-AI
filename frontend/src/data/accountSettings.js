import { version as appVersion } from "../../package.json";

export const demoOrganization = {
  facility: "Cơ sở y tế demo",
  department: "Khoa Khám bệnh",
  role: "Bác sĩ",
};

const defaults = {
  profile: { name: "", title: "", phone: "" },
  preferences: { recordReminders: true, visitReminders: true, productUpdates: false },
  seenVersion: appVersion,
};

const storageKey = (doctorId) => `clinguard.accountSettings.${doctorId}`;

export function loadAccountSettings(doctorId) {
  let saved;
  try {
    saved = JSON.parse(localStorage.getItem(storageKey(doctorId)));
  } catch {
    return defaults;
  }
  return {
    profile: { ...defaults.profile, ...saved?.profile },
    preferences: { ...defaults.preferences, ...saved?.preferences },
    seenVersion: saved?.seenVersion || appVersion,
  };
}

export function saveAccountSettings(doctorId, settings) {
  localStorage.setItem(storageKey(doctorId), JSON.stringify(settings));
}

export function getAccountDisplay(profile) {
  const name = [profile.title, profile.name].filter(Boolean).join(" ") || "Bác sĩ demo";
  const initials = profile.name.split(/\s+/).filter(Boolean).slice(-2).map((word) => word[0]).join("");
  return { name, initials: initials.toLocaleUpperCase("vi-VN") || "BS" };
}

export { appVersion };
