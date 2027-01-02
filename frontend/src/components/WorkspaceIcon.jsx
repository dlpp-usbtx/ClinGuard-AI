const paths = {
  dashboard: <><rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/><rect x="13" y="13" width="8" height="8" rx="2"/></>,
  queue: <><rect x="4" y="5" width="16" height="16" rx="2"/><path d="M8 3v4m8-4v4M4 10h16m-12 4h4m-4 3h7"/></>,
  session: <><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-4 0h8"/></>,
  patients: <><circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2m1-15a3 3 0 0 1 0 6m2 3a5 5 0 0 1 3 5v1"/></>,
  records: <><path d="M6 3h9l5 5v13H6zM14 3v6h6M9 13h8m-8 4h6"/></>,
  prescriptions: <><rect x="5" y="5" width="14" height="16" rx="2"/><rect x="9" y="2" width="6" height="5" rx="1"/><path d="M9 12h6m-6 4h6"/></>,
  guidelines: <><path d="M12 6c-3-3-6-3-9-2v15c4-1 7 0 9 2 2-2 5-3 9-2V4c-3-1-6-1-9 2zm0 0v15"/></>,
  audit: <><path d="M12 22c5-3 8-6 8-12V5l-8-3-8 3v5c0 6 3 9 8 12zM9 12l2 2 4-5"/></>,
  shield: <path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11z"/>,
  arrowRight: <path d="M5 12h14m-6-6 6 6-6 6"/>,
  checkCircle: <><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  activity: <path d="M2 12h5l3-8 4 16 3-8h5"/>,
  settings: <><circle cx="12" cy="12" r="3"/><path d="M10 3h4l1 3 3-1 3 3-1 3 2 2-2 4-3-1-2 4h-4l-1-3-3 1-3-3 1-3-2-2 2-4 3 1z"/></>,
  logout: <><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></>,
};

export default function WorkspaceIcon({ name, size = 19 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.activity}</svg>;
}
