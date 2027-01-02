import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import AlertModal from "./components/AlertModal.jsx";
import WorkspaceOverview from "./components/WorkspaceOverview.jsx";
import WorkspaceIcon from "./components/WorkspaceIcon.jsx";
import BrandMark from "./components/BrandMark.jsx";
import LoginBrandPanel from "./components/LoginBrandPanel.jsx";
import AccountSettings, { AccountSettingsDialog } from "./components/AccountSettings.jsx";
import AccountSettingsIcon from "./components/AccountSettingsIcon.jsx";
import { appVersion, getAccountDisplay, loadAccountSettings, saveAccountSettings } from "./data/accountSettings.js";
import ClinicalDetail from "./components/ClinicalDetail.jsx";
import PatientCreate from "./components/PatientCreate.jsx";
import PatientPicker, { formatAppointmentTime } from "./components/PatientPicker.jsx";
import PrintPrescription from "./components/PrintPrescription.jsx";
import AudioPanel from "./components/AudioPanel.jsx";
import MedicalRecordForm from "./components/MedicalRecordForm.jsx";
import PrescriptionForm from "./components/PrescriptionForm.jsx";
import TemplateSelector from "./components/TemplateSelector.jsx";
import VisitCompletionDialog from "./components/VisitCompletionDialog.jsx";
import {
  API_BASE_URL,
  approveRecord,
  reviewPrescription,
  checkPrescription,
  extractErrorMessage,
  extractMedicalRecord,
  getHealth,
  getTemplates,
  createPrescription,
  createRecord,
  demoLogin,
  deletePatient,
  deleteRecord,
  deletePrescription,
  getPatient,
  listAudit,
  listPatients,
  listPrescriptions,
  listRecords,
  listQueue,
  searchGuidelines,
  transcribeAudioStream,
} from "./api/client.js";
import { buildOrderPayloads, isRowComplete } from "./utils/prescription.js";
import { calculateBmi } from "./utils/anthropometrics.js";
import { sectionDemographics, sectionEntities, sectionRecordForSave } from "./utils/sectionRecord.js";
import { uid } from "./utils/text.js";

const EMPTY_DEMOGRAPHICS = {
  age: null,
  sex: null,
  weight_kg: null,
  serum_creatinine_mg_dl: null,
};

function pickEntity(entity) {
  return {
    value: entity.value || "",
    quote: entity.quote || "",
    utterance_id: entity.utterance_id || "",
    verified: entity.verified === true,
  };
}

function patientDemographics(patient) {
  const date = patient?.dob && /^\d{4}-\d{2}-\d{2}$/.test(patient.dob) ? new Date(patient.dob + "T00:00:00") : null;
  let age = null;
  if (date && !Number.isNaN(date.getTime())) {
    const today = new Date();
    const years = today.getFullYear() - date.getFullYear() - (today.getMonth() < date.getMonth() ||
      (today.getMonth() === date.getMonth() && today.getDate() < date.getDate()) ? 1 : 0);
    if (years >= 0 && years <= 120) age = years;
  }
  const sex = ({ M: "M", F: "F", Nam: "M", "Nữ": "F" })[patient?.sex] || null;
  return { ...EMPTY_DEMOGRAPHICS, age, sex };
}

function clinicalContext(record, patient) {
  const base = patientDemographics(patient);
  const demographics = { ...base };
  const recordDemographics = record?.fields ? sectionDemographics(record) : record?.demographics;
  for (const key of Object.keys(base)) {
    const value = recordDemographics?.[key];
    if (value != null) demographics[key] = value;
  }
  const allergies = record?.fields ? sectionEntities(record.fields.allergies) : [...(record?.allergies || [])];
  for (const entry of patient?.allergies || []) {
    const value = typeof entry === "string" ? entry : entry?.value;
    if (value && !allergies.some((a) => a.value?.trim().toLowerCase() === value.trim().toLowerCase())) {
      allergies.push({ value, quote: "", utterance_id: "", verified: false });
    }
  }
  const currentMeds = record?.fields ? sectionEntities(record.fields.current_meds) : record?.current_meds || [];
  return { demographics, allergies, current_meds: currentMeds };
}

function fillPatientDemographics(record, patient) {
  if (!record || !patient || record.fields) return record;
  const { age, sex } = patientDemographics(patient);
  const demographics = record.demographics || {};
  return {
    ...record,
    demographics: {
      ...demographics,
      age: demographics.age ?? age,
      sex: demographics.sex ?? sex,
    },
  };
}

function createEmptyRecord(template, patient) {
  if (template?.form_sections?.length) {
    return { template_id: template.template_id, template_name: template.name, fields: {} };
  }
  const demographics = patientDemographics(patient);
  const specialtyFields = {};
  for (const field of template?.add_on_fields || []) {
    specialtyFields[field.key] = null;
  }
  const allergies = (patient?.allergies || [])
    .map((entry) => (typeof entry === "string" ? entry.trim() : String(entry?.value || "").trim()))
    .filter(Boolean)
    .map((value) => ({ value, quote: "", utterance_id: "", verified: false }));
  return {
    template_id: template?.template_id || "BA_01_NOI_KHOA",
    template_name: template?.name || "Bệnh án Nội khoa",
    demographics,
    chief_complaint: null,
    history_of_present_illness: null,
    past_medical_history: [],
    allergies,
    current_meds: [],
    clinical_examination: [],
    suggested_icd10: [],
    specialty_fields: specialtyFields,
  };
}

function loadDoctorId() {
  try {
    return localStorage.getItem("clinguard.doctorId") || "BS_001";
  } catch {
    return "BS_001";
  }
}

function loadSessionId() {
  try {
    return sessionStorage.getItem("clinguard.sessionId") || uid("ses");
  } catch {
    return uid("ses");
  }
}

function loadSessionDoctorId() {
  try {
    return sessionStorage.getItem("clinguard.sessionDoctorId") || loadDoctorId();
  } catch {
    return loadDoctorId();
  }
}

export default function App() {
  const [authenticated, setAuthenticated] = useState(() => {
    try { return sessionStorage.getItem("clinguard.demoAuth") === "1"; } catch { return false; }
  });
  const [loginDoctorId, setLoginDoctorId] = useState(loadDoctorId);
  const [loginError, setLoginError] = useState(null);
  const [route, setRoute] = useState("dashboard");
  const [workspaceRouteBeforeSettings, setWorkspaceRouteBeforeSettings] = useState("dashboard");
  const [patients, setPatients] = useState([]);
  const [records, setRecords] = useState([]);
  const [prescriptions, setPrescriptions] = useState([]);
  const [auditEntries, setAuditEntries] = useState([]);
  const [workspaceLoading, setWorkspaceLoading] = useState(false);
  const [workspaceError, setWorkspaceError] = useState(null);
  const [queue, setQueue] = useState([]);
  const [guidelines, setGuidelines] = useState([]);
  const [guidelineQuery, setGuidelineQuery] = useState("");
  const [selectedPatient, setSelectedPatient] = useState(null);
  const [sessionPatient, setSessionPatientState] = useState(null);
  const [sessionAppointment, setSessionAppointment] = useState(null);
  const [patientPickerOpen, setPatientPickerOpen] = useState(false);
  const patientPickerButton = useRef(null);
  const sessionPatientRef = useRef(null);
  const liveGeneration = useRef(0);
  const setSessionPatient = useCallback((patient) => {
    if (sessionPatientRef.current?.id !== patient?.id) liveGeneration.current += 1;
    sessionPatientRef.current = patient;
    setSessionPatientState(patient);
  }, []);
  const [sessionStep, setSessionStep] = useState(1);
  const [visitCompleted, setVisitCompleted] = useState(false);
  const [visitCompletionOpen, setVisitCompletionOpen] = useState(false);
  const [detail, setDetail] = useState(null);
  const closeDetail = useCallback(() => setDetail(null), []);
  const [creatingPatient, setCreatingPatient] = useState(false);
  const [printDocument, setPrintDocument] = useState(null);
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [savedRecord, setSavedRecord] = useState(null);
  const [savedPrescription, setSavedPrescription] = useState(null);
  const savedRecordId = savedRecord?.id ?? null;
  const savedPrescriptionId = savedPrescription?.id ?? null;
  const [savingRecord, setSavingRecord] = useState(false);
  const [savingPrescription, setSavingPrescription] = useState(false);
  const [sessionNotice, setSessionNotice] = useState(null);

  useEffect(() => {
    if (!authenticated || route === "settings") return;
    let cancelled = false;
    setWorkspaceLoading(true);
    setWorkspaceError(null);
    const loaders =
      route === "queue" ? [listQueue]
      : route === "guidelines" ? [() => searchGuidelines(guidelineQuery)]
      : route === "session" ? [listPatients]
      : route === "patient-detail" ? [listRecords, listPrescriptions]
      : route === "patients" ? [listPatients]
      : route === "records" ? [listRecords, listPatients]
      : route === "prescriptions" ? [listPrescriptions, listPatients, listRecords]
      : route === "audit" ? [listAudit]
      : [listPatients, listRecords, listPrescriptions, listAudit];
    Promise.all(loaders.map((loader) => loader()))
      .then((results) => {
        if (cancelled) return;
        if (route === "queue") setQueue(results[0] || []);
        if (route === "guidelines") setGuidelines(results[0] || []);
        if (route === "patients") setPatients(results[0] || []);
        if (route === "session") setPatients(results[0] || []);
        if (route === "patient-detail") { setRecords(results[0] || []); setPrescriptions(results[1] || []); }
        if (route === "records") { setRecords(results[0] || []); setPatients(results[1] || []); }
        if (route === "prescriptions") { setPrescriptions(results[0] || []); setPatients(results[1] || []); setRecords(results[2] || []); }
        if (route === "audit") setAuditEntries(results[0] || []);
        if (route === "dashboard") {
          setPatients(results[0] || []);
          setRecords(results[1] || []);
          setPrescriptions(results[2] || []);
          setAuditEntries(results[3] || []);
        }
      })
      .catch((error) => {
        if (!cancelled) setWorkspaceError(extractErrorMessage(error));
      })
      .finally(() => {
        if (!cancelled) setWorkspaceLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [route, authenticated, guidelineQuery]);

  // --- Backend status & templates -------------------------------------------
  const [health, setHealth] = useState({ state: "checking", db: null, mode: null });
  const [templates, setTemplates] = useState([]);
  const [templatesError, setTemplatesError] = useState(null);
  const [selectedTemplateId, setSelectedTemplateId] = useState(null);

  // --- Transcript & audio ----------------------------------------------------
  const [utterances, setUtterances] = useState([]);
  const [audioUrl, setAudioUrl] = useState(null);
  const [sourceLabel, setSourceLabel] = useState("");
  const [transcribing, setTranscribing] = useState(false);
  const [transcribeError, setTranscribeError] = useState(null);
  const [transcribeWarning, setTranscribeWarning] = useState(null);

  // --- Extraction ------------------------------------------------------------
  const [record, setRecord] = useState(null);
  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState(null);
  const [extractAttempt, setExtractAttempt] = useState(0);
  const extractSeq = useRef(0);
  const extractWork = useRef({ template: null, pending: null, running: false });

  // --- Evidence focus --------------------------------------------------------
  const [activeUtteranceId, setActiveUtteranceId] = useState(null);

  // --- Prescription & safety checks -----------------------------------------
  const [orders, setOrders] = useState([]);
  const [checkResult, setCheckResult] = useState(null);
  const [checking, setChecking] = useState(false);
  const [checkError, setCheckError] = useState(null);
  const checkSeq = useRef(0);

  // --- Alert handling / audit overrides -------------------------------------
  const [handled, setHandled] = useState({});
  const [modal, setModal] = useState({ open: false, alertId: null });

  // --- Clinician identity ----------------------------------------------------
  const [doctorId, setDoctorId] = useState(loadSessionDoctorId);
  const [sessionId, setSessionId] = useState(loadSessionId);
  const [accountSettings, setAccountSettings] = useState(() => loadAccountSettings(loadSessionDoctorId()));
  const [confirmLogout, setConfirmLogout] = useState(false);

  const audioUrlRef = useRef(null);

  function updateAccountSettings(next) {
    saveAccountSettings(doctorId, next);
    setAccountSettings(next);
  }

  // Revoke the last object URL when the app unmounts.
  useEffect(
    () => () => {
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
    },
    []
  );

  const replaceAudioUrl = useCallback((nextUrl) => {
    if (audioUrlRef.current && audioUrlRef.current !== nextUrl) {
      URL.revokeObjectURL(audioUrlRef.current);
    }
    audioUrlRef.current = nextUrl;
    setAudioUrl(nextUrl);
  }, []);

  // --- Health + template catalogue on mount ---------------------------------
  useEffect(() => {
    let cancelled = false;

    getTemplates()
      .then((list) => {
        if (cancelled) return;
        const items = Array.isArray(list) ? list : [];
        setTemplates(items);
        setTemplatesError(null);
      })
      .catch((error) => {
        if (cancelled) return;
        setTemplatesError(extractErrorMessage(error));
      });

    getHealth()
      .then((data) => {
        if (cancelled) return;
        setHealth({
          state: data.status === "ok" ? "ok" : "degraded",
          db: data.db,
          mode: data.mode,
        });
      })
      .catch((error) => {
        if (cancelled) return;
        const data = error?.response?.data;
        if (data?.status === "degraded") {
          setHealth({ state: "degraded", db: data.db, mode: data.mode });
        } else {
          setHealth({ state: "offline", db: null, mode: "offline" });
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const selectedTemplate = useMemo(
    () => templates.find((template) => template.template_id === selectedTemplateId) || null,
    [templates, selectedTemplateId]
  );

  // --- Reset patient-specific state when a new dialogue / audio arrives -----
  const resetForNewPatient = useCallback(() => {
    extractSeq.current += 1;
    extractWork.current.pending = null;
    setSavedRecord(null);
    setSavedPrescription(null);
    setVisitCompleted(false);
    setVisitCompletionOpen(false);
    setSessionNotice(null);
    setPrintDocument(null);
    setRecord(null);
    setExtractError(null);
    setOrders([]);
    setCheckResult(null);
    setCheckError(null);
    setChecking(false);
    setHandled({});
    setModal({ open: false, alertId: null });
    setActiveUtteranceId(null);
    setSourceLabel("");
    setTranscribeWarning(null);
  }, []);

  const handleTranscribeAudio = useCallback(
    async (blob, filename) => {
      setTranscribing(true);
      setTranscribeError(null);
      resetForNewPatient();
      setUtterances([]);
      setSourceLabel(`Âm thanh xử lý cục bộ • ${filename}`);
      try {
        replaceAudioUrl(URL.createObjectURL(blob));
      } catch {
        replaceAudioUrl(null);
      }
      try {
        await transcribeAudioStream(blob, filename, {
          onUtterance: (utterance) => {
            setUtterances((previous) => [...previous, utterance]);
          },
          onWarning: (detail) => setTranscribeWarning(detail),
          onSpeakerMapping: (assignments) => {
            setUtterances((previous) => previous.map((utterance) => ({
              ...utterance,
              speaker_id: assignments[utterance.utterance_id] || utterance.speaker_id,
            })));
          },
        });
        setExtractAttempt((count) => count + 1);
      } catch (error) {
        setTranscribeError(error instanceof Error ? error.message : extractErrorMessage(error));
      } finally {
        setTranscribing(false);
      }
    },
    [replaceAudioUrl, resetForNewPatient]
  );

  const beginLiveTranscript = useCallback(() => {
    resetForNewPatient();
    replaceAudioUrl(null);
    setUtterances([]);
    setTranscribeError(null);
    setSourceLabel("Ghi âm hội thoại");
  }, [resetForNewPatient, replaceAudioUrl]);

  const changeSpeaker = (id, speaker, speakerId = null) => setUtterances((items) =>
    items.map((item) => (speakerId ? item.speaker_id === speakerId : item.utterance_id === id)
      ? { ...item, speaker }
      : item));

  const handleDeleteUtterance = useCallback((utteranceId) => {
    if (!utterances.some((item) => item.utterance_id === utteranceId)) return;
    if (!window.confirm(
      `Xóa lượt ${utteranceId} khỏi transcript? Audio gốc và bệnh án đã lưu không bị thay đổi.`
    )) return;
    extractSeq.current += 1;
    extractWork.current.pending = null;
    setUtterances((items) => items.filter((item) => item.utterance_id !== utteranceId));
    setActiveUtteranceId((current) => current === utteranceId ? null : current);
    setRecord(null);
    setSavedRecord(null);
    setExtractError(null);
    setExtracting(false);
  }, [utterances]);

  const selectedTemplateIdRef = useRef(selectedTemplateId);
  selectedTemplateIdRef.current = selectedTemplateId;

  const handleTemplateChange = useCallback((templateId) => {
    if (!templateId || selectedTemplateIdRef.current === templateId) return;
    setSelectedTemplateId(templateId);
    setRecord(null);
    setExtractError(null);
  }, []);

  const handleRetryExtract = useCallback(() => setExtractAttempt((count) => count + 1), []);

  // --- Extraction: runs whenever transcript, template or retry changes ------
  useEffect(() => {
    const work = extractWork.current;
    if (work.template !== selectedTemplateId || utterances.length === 0) {
      extractSeq.current += 1;
      work.template = selectedTemplateId;
      work.pending = null;
    }
    if (!selectedTemplateId || utterances.length === 0) {
      setExtracting(false);
      return undefined;
    }
    const seq = ++extractSeq.current;
    const drain = async () => {
      if (work.running) return;
      work.running = true;
      while (work.pending) {
        const job = work.pending;
        work.pending = null;
        setExtracting(true);
        setExtractError(null);
        try {
          const result = await extractMedicalRecord(job.template, job.utterances);
          if (job.seq === extractSeq.current) {
            setRecord(fillPatientDemographics(result, sessionPatientRef.current));
          }
        } catch (error) {
          if (job.seq === extractSeq.current) setExtractError(extractErrorMessage(error));
        }
      }
      work.running = false;
      setExtracting(false);
    };
    const timer = setTimeout(() => {
      work.pending = { template: selectedTemplateId, utterances, seq };
      void drain();
    }, 600);
    return () => clearTimeout(timer);
  }, [utterances, selectedTemplateId, extractAttempt]);

  // --- Real-time prescription check (debounced) ------------------------------
  const payloadOrders = useMemo(() => buildOrderPayloads(orders), [orders]);
  const recordDraft = useMemo(() => JSON.stringify(record), [record]);
  const prescriptionDraft = useMemo(() => JSON.stringify(payloadOrders), [payloadOrders]);
  const clinical = useMemo(() => clinicalContext(record, sessionPatient), [record, sessionPatient]);
  const { demographics, allergies, current_meds: currentMeds } = clinical;

  useEffect(() => {
    if (payloadOrders.length === 0) {
      checkSeq.current += 1;
      setCheckResult(null);
      setCheckError(null);
      setChecking(false);
      setHandled((previous) => (Object.keys(previous).length ? {} : previous));
      setModal((previous) => (previous.open ? { open: false, alertId: null } : previous));
      return undefined;
    }

    const seq = ++checkSeq.current;
    setChecking(true);
    setCheckError(null);
    const request = {
      demographics,
      allergies: (allergies || []).filter((item) => (item.value || "").trim()).map(pickEntity),
      current_meds: (currentMeds || []).filter((item) => (item.value || "").trim()).map(pickEntity),
      orders: payloadOrders,
    };
    const timer = setTimeout(() => {
      checkPrescription(request)
        .then((result) => {
          if (seq !== checkSeq.current) return;
          setCheckResult(result);
          setChecking(false);
        })
        .catch((error) => {
          if (seq !== checkSeq.current) return;
          setCheckResult(null);
          setCheckError(extractErrorMessage(error));
          setChecking(false);
        });
    }, 900);

    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    payloadOrders,
    demographics?.age,
    demographics?.sex,
    demographics?.weight_kg,
    demographics?.serum_creatinine_mg_dl,
    allergies,
    currentMeds,
  ]);

  // Keep acknowledgements only for alerts in the latest result.
  useEffect(() => {
    if (!checkResult) return;
    const ids = new Set(checkResult.alerts.map((alert) => alert.alert_id));

    setHandled((previous) => {
      let changed = false;
      const next = {};
      for (const [alertId, entry] of Object.entries(previous)) {
        if (ids.has(alertId)) {
          next[alertId] = entry;
        } else {
          changed = true;
        }
      }
      return changed ? next : previous;
    });

  }, [checkResult]);

  const handleSelectUtterance = useCallback((utteranceId) => {
    if (!utteranceId) return;
    setActiveUtteranceId(utteranceId);
  }, []);

  const handleOpenAlert = useCallback((alertId) => {
    setModal({ open: true, alertId });
  }, []);

  const handleCloseModal = useCallback(() => {
    setModal({ open: false, alertId: null });
  }, []);

  const handleAlertHandled = useCallback((alertId, entry) => {
    setHandled((previous) => ({ ...previous, [alertId]: entry }));
  }, []);

  const handlePrintClick = useCallback(() => {
    if (checking || !checkResult || payloadOrders.length === 0) return;
    if (!sessionPatient) {
      setSessionNotice({
        type: "warning",
        text: "Vui lòng chọn hoặc tạo bệnh nhân trước khi in đơn thuốc.",
      });
      document.querySelector(".patient-context")?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    const unhandled = checkResult.alerts.filter((alert) => !handled[alert.alert_id]);
    if (unhandled.length > 0) {
      setSessionNotice({
        type: "warning",
        text: `Còn ${unhandled.length} cảnh báo chưa xử lý — vui lòng rà soát trước khi in đơn thuốc.`,
      });
      document.getElementById("prescription-alerts")?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    setSessionNotice(null);
    setPrintDocument({
      printSeq: Date.now(),
      patient: sessionPatient,
      record: record ? { ...record, id: savedRecordId } : null,
      clinical,
      checkResult,
      handled,
      orders: payloadOrders,
      prescriptionId: savedPrescriptionId,
      doctor: doctorId,
      sessionId,
    });
  }, [
    checking,
    checkResult,
    payloadOrders,
    handled,
    sessionPatient,
    record,
    savedRecordId,
    savedPrescriptionId,
    clinical,
    doctorId,
    sessionId,
  ]);

  const openRow = (type, item) => ({
    className: "clickable-row", tabIndex: 0,
    onClick: () => type === "patient" ? handleOpenPatient(item.id) : setDetail({ type, item }),
    onKeyDown: (event) => {
      if (event.target !== event.currentTarget || !["Enter", " "].includes(event.key)) return;
      event.preventDefault();
      if (type === "patient") handleOpenPatient(item.id); else setDetail({ type, item });
    },
  });

  const firstFolderTemplate = templates.find((template) => template.source_code && template.is_active);
  const activeTemplateId = selectedTemplateId || record?.template_id || firstFolderTemplate?.template_id;

  const handleSaveRecord = useCallback(async () => {
    const templateId = activeTemplateId;
    if (!sessionPatient) {
      setSessionNotice({
        type: "warning",
        text: "Vui lòng chọn hoặc tạo bệnh nhân trước khi lưu bệnh án.",
      });
      return;
    }
    if (!record || !templateId) {
      setSessionNotice({
        type: "warning",
        text: "Chưa có dữ liệu bệnh án. Hãy trích xuất từ hội thoại ở Bước 1 hoặc bấm 'Tạo bệnh án nhập tay'.",
      });
      return;
    }
    if (savingRecord) return;
    const generation = liveGeneration.current;
    setSavingRecord(true);
    setSessionNotice(null);
    try {
      const id = uid("rec");
      const recordDemographics = record.demographics || {};
      const data = record.fields
        ? sectionRecordForSave(record)
        : {
          ...record,
          demographics: {
            ...recordDemographics,
            height_cm: recordDemographics.height_cm ?? null,
            bmi: calculateBmi(recordDemographics.weight_kg, recordDemographics.height_cm),
          },
        };
      await createRecord({
        id,
        patient_id: sessionPatient.id,
        template_id: templateId,
        status: "Nháp",
        data,
      });
      if (generation !== liveGeneration.current || sessionPatientRef.current?.id !== sessionPatient.id) return;
      setSavedRecord({ id, draft: recordDraft, templateId, patientId: sessionPatient.id });
      setWorkspaceError(null);
      setSessionNotice({
        type: "success",
        text: `Đã lưu bệnh án ${id} cho bệnh nhân ${sessionPatient.name}.`,
        actionLabel: "Xem mục Bệnh án",
        actionRoute: "records",
      });
      listRecords().then((list) => setRecords(list || [])).catch(() => {});
    } catch (error) {
      if (generation !== liveGeneration.current || sessionPatientRef.current?.id !== sessionPatient.id) return;
      const message = extractErrorMessage(error);
      setWorkspaceError(message);
      setSessionNotice({ type: "error", text: `Lưu bệnh án thất bại: ${message}` });
    } finally {
      setSavingRecord(false);
    }
  }, [record, recordDraft, activeTemplateId, sessionPatient, savingRecord]);

  const handleSavePrescription = useCallback(async () => {
    if (!sessionPatient) {
      setSessionNotice({
        type: "warning",
        text: "Vui lòng chọn hoặc tạo bệnh nhân trước khi lưu đơn thuốc.",
      });
      return;
    }
    if (!payloadOrders.length) {
      setSessionNotice({
        type: "warning",
        text: "Vui lòng nhập ít nhất 1 thuốc hợp lệ (tên thuốc và tổng liều mg/ngày > 0) trước khi lưu đơn.",
      });
      return;
    }
    if (savingPrescription) return;
    const generation = liveGeneration.current;
    setSavingPrescription(true);
    setSessionNotice(null);
    try {
      const id = uid("rx");
      await createPrescription({
        id,
        patient_id: sessionPatient.id,
        record_id: savedRecordId,
        status: "Chờ rà soát",
        data: { orders: payloadOrders, safety: checkResult, overrides: handled },
      });
      if (generation !== liveGeneration.current || sessionPatientRef.current?.id !== sessionPatient.id) return;
      setSavedPrescription({ id, draft: prescriptionDraft, patientId: sessionPatient.id });
      setWorkspaceError(null);
      setSessionNotice({
        type: "success",
        text: `Đã lưu đơn thuốc ${id} cho bệnh nhân ${sessionPatient.name}.`,
        actionLabel: "Xem mục Đơn thuốc",
        actionRoute: "prescriptions",
      });
      listPrescriptions().then((list) => setPrescriptions(list || [])).catch(() => {});
    } catch (error) {
      if (generation !== liveGeneration.current || sessionPatientRef.current?.id !== sessionPatient.id) return;
      const message = extractErrorMessage(error);
      setWorkspaceError(message);
      setSessionNotice({ type: "error", text: `Lưu đơn thuốc thất bại: ${message}` });
    } finally {
      setSavingPrescription(false);
    }
  }, [payloadOrders, prescriptionDraft, checkResult, handled, sessionPatient, savedRecordId, savingPrescription]);

  const handleDemoLogin = useCallback(async (event) => {
    event?.preventDefault();
    setLoginError(null);
    try {
      const normalizedDoctorId = (loginDoctorId || "BS_001").trim() || "BS_001";
      await demoLogin({ doctor_id: normalizedDoctorId });
      const nextSessionId = uid("ses");
      setDoctorId(normalizedDoctorId);
      setSessionId(nextSessionId);
      setAccountSettings(loadAccountSettings(normalizedDoctorId));
      try {
        sessionStorage.setItem("clinguard.demoAuth", "1");
        sessionStorage.setItem("clinguard.sessionId", nextSessionId);
        sessionStorage.setItem("clinguard.sessionDoctorId", normalizedDoctorId);
        localStorage.setItem("clinguard.doctorId", normalizedDoctorId);
      } catch {
        /* ignore */
      }
      setAuthenticated(true);
    } catch (error) {
      setLoginError(extractErrorMessage(error));
    }
  }, [loginDoctorId]);

  const handleLogout = useCallback(() => {
    try {
      sessionStorage.removeItem("clinguard.demoAuth");
      sessionStorage.removeItem("clinguard.sessionId");
      sessionStorage.removeItem("clinguard.sessionDoctorId");
      localStorage.removeItem("clinguard.doctorId");
    } catch {
      /* ignore */
    }
    resetForNewPatient();
    setSessionPatient(null);
    setSessionAppointment(null);
    setPatientPickerOpen(false);
    setSelectedPatient(null);
    setSessionStep(1);
    setUtterances([]);
    replaceAudioUrl(null);
    setTranscribeError(null);
    setDetail(null);
    setCreatingPatient(false);
    setWorkspaceError(null);
    setPatients([]);
    setRecords([]);
    setPrescriptions([]);
    setAuditEntries([]);
    setQueue([]);
    setGuidelines([]);
    setGuidelineQuery("");
    setSeverityFilter("ALL");
    setRoute("dashboard");
    setConfirmLogout(false);
    setLoginError(null);
    setLoginDoctorId("BS_001");
    setDoctorId("BS_001");
    setSessionId(uid("ses"));
    setAuthenticated(false);
  }, [resetForNewPatient, replaceAudioUrl, setSessionPatient]);

  const handleOpenPatient = useCallback(async (patientId) => {
    try {
      const [patient, medicalRecords, medicationOrders] = await Promise.all([
        getPatient(patientId), listRecords(), listPrescriptions(),
      ]);
      setRecords(medicalRecords || []);
      setPrescriptions(medicationOrders || []);
      setDetail({ type: "patient", item: patient });
    } catch (error) {
      setWorkspaceError(extractErrorMessage(error));
    }
  }, []);

  const bindSessionPatient = useCallback((patient, appointment = null) => {
    setSessionPatient(patient);
    setSessionAppointment(appointment);
    setPatientPickerOpen(false);
    setRecord((current) => fillPatientDemographics(current, patient));
    setWorkspaceError(null);
    setVisitCompleted(false);
    setSessionNotice({
      type: "success",
      text: `Đã chọn bệnh nhân ${patient.name} (${patient.id}) cho phiên khám.`,
    });
  }, [setSessionPatient]);

  const attachSessionPatient = useCallback(async (patientId) => {
    try {
      bindSessionPatient(await getPatient(patientId));
      listPatients().then((list) => setPatients(list || [])).catch(() => {});
    } catch (error) {
      const message = extractErrorMessage(error);
      setWorkspaceError(message);
      setSessionNotice({ type: "error", text: message });
    }
  }, [bindSessionPatient]);

  async function selectPatientForVisit(patientId, appointment, signal) {
    const patient = await getPatient(patientId, signal);
    if (signal.aborted) return;
    bindSessionPatient(patient, appointment);
    patientPickerButton.current?.focus();
  }

  const startPatientSession = useCallback(async (patientId) => {
    try {
      const patient = await getPatient(patientId);
      setSessionPatient(patient);
      setSessionAppointment(null);
      setPatientPickerOpen(false);
      resetForNewPatient();
      setUtterances([]);
      replaceAudioUrl(null);
      setTranscribeError(null);
      setSessionStep(1);
      setRoute("session");
      setWorkspaceError(null);
    } catch (error) {
      setWorkspaceError(extractErrorMessage(error));
    }
  }, [resetForNewPatient, replaceAudioUrl, setSessionPatient]);

  const startNewSession = () => {
    setSessionPatient(null);
    setSessionAppointment(null);
    setPatientPickerOpen(false);
    resetForNewPatient();
    setUtterances([]);
    replaceAudioUrl(null);
    setTranscribeError(null);
    setSessionStep(1);
    setRoute("session");
  };

  const patientName = (id) => patients.find((patient) => patient.id === id)?.name || id || "—";

  const handleDeletePatient = useCallback(async (patientId) => {
    if (!window.confirm(`Xóa bệnh nhân ${patientId} và dữ liệu liên quan?`)) return;
    await deletePatient(patientId);
    setPatients((items) => items.filter((item) => item.id !== patientId));
  }, []);

  const handleDeleteRecord = useCallback(async (recordId) => {
    if (!window.confirm(`Xóa bệnh án ${recordId}?`)) return;
    await deleteRecord(recordId);
    setRecords((items) => items.filter((item) => item.id !== recordId));
  }, []);

  const handleDeletePrescription = useCallback(async (prescriptionId) => {
    if (!window.confirm(`Xóa đơn thuốc ${prescriptionId}?`)) return;
    await deletePrescription(prescriptionId);
    setPrescriptions((items) => items.filter((item) => item.id !== prescriptionId));
  }, []);

  if (!authenticated) {
    return (
      <div className="figma-login">
        <LoginBrandPanel />
        <section className="figma-login-right">
          <form className="figma-login-form" onSubmit={handleDemoLogin}>
            <h2>Đăng nhập demo</h2>
            <p>Chế độ demo nội bộ — chưa tích hợp IAM/chữ ký số thật.</p>
            <label>Mã bác sĩ
              <input value={loginDoctorId} onChange={(event) => setLoginDoctorId(event.target.value)} />
            </label>
            {loginError && <div className="app-banner banner-danger">{loginError}</div>}
            <button className="figma-primary" type="submit">Đăng nhập →</button>
            <small>Offline · LAN nội bộ · Zero-Data-Egress</small>
          </form>
        </section>
      </div>
    );
  }

  const nav = [
    ["dashboard", "Tổng quan"],
    ["session", "Phiên khám"],
    ["patients", "Bệnh nhân"],
    ["records", "Bệnh án"],
    ["prescriptions", "Đơn thuốc"],
    ["audit", "Nhật ký kiểm toán"],
  ];

  const steps = ["Ghi nhận hội thoại", "Xác minh bệnh án", "Kê đơn & rà soát"];
  const waitingForOfficialRecord = Boolean((selectedTemplate?.source_code || selectedTemplate?.official_code) && (transcribing || extracting));
  const canSaveRecord = Boolean(record && activeTemplateId && sessionPatient && !savingRecord && !waitingForOfficialRecord);
  const canSavePrescription = Boolean(payloadOrders.length > 0 && sessionPatient && !savingPrescription);
  const recordIsSaved = Boolean(record && savedRecord && savedRecord.draft === recordDraft &&
    savedRecord.templateId === activeTemplateId && savedRecord.patientId === sessionPatient?.id);
  const hasIncompleteOrders = orders.some((row) => !isRowComplete(row) &&
    [row.brand_name, row.generic_name, row.dose_mg_per_day].some((value) => String(value ?? "").trim()));
  const hasPrescriptionDraft = payloadOrders.length > 0 || hasIncompleteOrders;
  const prescriptionIsSaved = Boolean(savedPrescription && savedPrescription.patientId === sessionPatient?.id &&
    !hasIncompleteOrders && (!hasPrescriptionDraft || savedPrescription.draft === prescriptionDraft));
  const canPickPatient = !sessionPatient || !(sourceLabel || transcribing || utterances.length || record || orders.length);
  const showPatientPicker = canPickPatient && patientPickerOpen;

  const quickPatientPicker = (
    <div className="quick-patient-controls">
      <button type="button" className="btn btn-secondary btn-sm" onClick={() => {
        setPatientPickerOpen(true);
        if (showPatientPicker) document.getElementById("patient-picker-heading")?.focus();
      }}>Chọn bệnh nhân</button>
      <button type="button" className="btn btn-secondary btn-sm" onClick={() => setCreatingPatient(true)}>
        + Bệnh nhân mới
      </button>
    </div>
  );

  const sessionView = (
    <section className="workspace-session">
      <div className="patient-context">
        <div className="patient-identity">
          <span className="patient-avatar">{sessionPatient?.name?.split(" ").slice(-2).map((part) => part[0]).join("").toUpperCase() || "PK"}</span>
          <div>
            <strong>{sessionPatient?.name || "Phiên khám mới"}</strong>
            <p>{sessionPatient?.id || "Chưa chọn bệnh nhân"}{sessionPatient?.sex ? ` · ${sessionPatient.sex}` : ""}</p>
            {sessionAppointment && <p className="patient-picker-visit-meta">
              {sessionAppointment.queue_number && <span className="workspace-badge">STT {sessionAppointment.queue_number}</span>}
              <span>{formatAppointmentTime(sessionAppointment.scheduled_at)}</span>
              {sessionAppointment.patient_code !== sessionPatient?.id && <span>Mã bệnh nhân trên lịch: {sessionAppointment.patient_code}</span>}
              {sessionAppointment.source === "demo" && <span>Lịch mẫu</span>}
            </p>}
          </div>
        </div>
        {sessionPatient?.allergies?.length > 0 && <span className="workspace-badge danger">Dị ứng · {sessionPatient.allergies.join(", ")}</span>}
        {canPickPatient && <div className="workspace-header-actions">
          <button type="button" className="btn btn-secondary patient-picker-launch" ref={patientPickerButton}
            aria-expanded={showPatientPicker} aria-controls={showPatientPicker ? "session-patient-picker" : undefined}
            onClick={() => setPatientPickerOpen(!showPatientPicker)}>
            {sessionPatient ? "Đổi bệnh nhân" : "Chọn bệnh nhân"}
          </button>
          {!sessionPatient && <button type="button" className="figma-primary" onClick={() => {
            setPatientPickerOpen(false);
            setCreatingPatient(true);
          }}><WorkspaceIcon name="plus" /> Bệnh nhân mới</button>}
        </div>}
      </div>
      {showPatientPicker && <PatientPicker patients={patients} patientsLoading={workspaceLoading} patientsError={workspaceError}
        onSelect={selectPatientForVisit} onClose={() => { setPatientPickerOpen(false); patientPickerButton.current?.focus(); }} />}
      {sessionNotice && (
        <div
          className={`session-notice session-notice-${sessionNotice.type}`}
          role={sessionNotice.type === "error" ? "alert" : "status"}
        >
          <span>{sessionNotice.text}</span>
          <div className="session-notice-actions">
            {sessionNotice.actionRoute && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setRoute(sessionNotice.actionRoute)}
              >
                {sessionNotice.actionLabel}
              </button>
            )}
            <button
              type="button"
              className="session-notice-close"
              aria-label="Đóng thông báo"
              onClick={() => setSessionNotice(null)}
            >
              ×
            </button>
          </div>
        </div>
      )}
      <div className="workspace-steps" aria-label="Các bước phiên khám">
        {steps.map((label, index) => <button type="button" key={label} aria-current={sessionStep === index + 1 ? "step" : undefined}
          className={sessionStep === index + 1 ? "current" : sessionStep > index + 1 ? "completed" : ""}
          disabled={index > 0 && !selectedTemplateId}
          onClick={() => setSessionStep(index + 1)}><span>{sessionStep > index + 1 ? "✓" : index + 1}</span>{label}</button>)}
      </div>
      <div className="workspace-step-content" hidden={sessionStep !== 1}>
        <TemplateSelector templates={templates} value={selectedTemplateId || ""} onChange={handleTemplateChange} />
        {!selectedTemplateId && (
          <div className="action-hint action-hint-warn" role="status">
            Chọn mẫu bệnh án trước khi trích xuất nội dung hội thoại.
          </div>
        )}
        <AudioPanel utterances={utterances} audioUrl={audioUrl} record={record} template={selectedTemplate}
          transcribing={transcribing} transcribeError={transcribeError} transcribeWarning={transcribeWarning}
          sourceLabel={sourceLabel}
          activeUtteranceId={activeUtteranceId} onSelectUtterance={handleSelectUtterance}
          onDeleteUtterance={handleDeleteUtterance}
          onTranscribeAudio={handleTranscribeAudio}
          onStartLive={beginLiveTranscript} onSpeakerChange={changeSpeaker} />
      </div>
      <div className="workspace-step-content" hidden={sessionStep !== 2}>
        <MedicalRecordForm record={record} template={selectedTemplate} extracting={extracting || waitingForOfficialRecord} extractError={extractError}
          hasUtterances={utterances.length > 0} onRetry={handleRetryExtract} onChange={setRecord}
          onFocusUtterance={(id) => { handleSelectUtterance(id); setSessionStep(1); }} activeUtteranceId={activeUtteranceId} />
        <div className="action-row session-action-bar">
          <button
            className="figma-primary"
            type="button"
            onClick={handleSaveRecord}
            disabled={!canSaveRecord}
          >
            {savingRecord ? "Đang lưu bệnh án…" : "Lưu bệnh án"}
          </button>
          {!sessionPatient ? (
            <div className="action-hint action-hint-warn" role="status">
              <span>⚠ Cần chọn bệnh nhân trước khi lưu bệnh án:</span>
              {quickPatientPicker}
            </div>
          ) : !record ? (
            <div className="action-hint" role="status">
              <span>
                {extracting || waitingForOfficialRecord
                  ? "Đang trích xuất bệnh án từ hội thoại…"
                  : "Chưa có nội dung bệnh án — trích xuất từ Bước 1 hoặc"}
              </span>
              {!extracting && !waitingForOfficialRecord && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setRecord(createEmptyRecord(selectedTemplate || firstFolderTemplate, sessionPatient))}
                >
                  Tạo bệnh án nhập tay
                </button>
              )}
            </div>
          ) : recordIsSaved ? (
            <span className="action-saved-badge" role="status">✓ Đã lưu: {savedRecordId}</span>
          ) : null}
        </div>
      </div>
      <div className="workspace-step-content" hidden={sessionStep !== 3}>
        <PrescriptionForm orders={orders} onOrdersChange={setOrders} record={{ ...record, ...clinical }} checkResult={checkResult}
          checking={checking} checkError={checkError} handled={handled} onOpenAlert={handleOpenAlert}
          onPrintClick={handlePrintClick} hasPatient={Boolean(sessionPatient)} />
        <div className="action-row session-action-bar">
          <button
            className="figma-primary"
            type="button"
            onClick={handleSavePrescription}
            disabled={!canSavePrescription}
          >
            {savingPrescription ? "Đang lưu đơn thuốc…" : "Lưu đơn thuốc"}
          </button>
          {!sessionPatient ? (
            <div className="action-hint action-hint-warn" role="status">
              <span>⚠ Cần chọn bệnh nhân trước khi lưu và in đơn thuốc:</span>
              {quickPatientPicker}
            </div>
          ) : !payloadOrders.length ? (
            <div className="action-hint" role="status">
              <span>
                {orders.length === 0
                  ? "Chưa có thuốc trong đơn — bấm '＋ Thêm thuốc' ở trên để kê đơn."
                  : "Nhập đầy đủ tên thuốc và tổng liều (mg/ngày > 0) cho ít nhất 1 dòng thuốc để lưu đơn."}
              </span>
            </div>
          ) : prescriptionIsSaved ? (
            <span className="action-saved-badge" role="status">✓ Đã lưu: {savedPrescriptionId}</span>
          ) : null}
        </div>
      </div>
      <div className="workspace-step-footer">
        <button className="btn btn-secondary" type="button" onClick={() => sessionStep > 1 ? setSessionStep(sessionStep - 1) : setRoute("dashboard")}>{sessionStep > 1 ? "← Bước trước" : "← Tổng quan"}</button>
        {sessionStep < 3 ? <button className="figma-primary" type="button" onClick={() => setSessionStep(sessionStep + 1)}>Tiếp tục →</button>
          : <button className="btn btn-secondary" type="button" disabled={savingRecord || savingPrescription}
              onClick={() => setVisitCompletionOpen(true)}>Hoàn tất phiên khám</button>}
      </div>
    </section>
  );

  const tableState = workspaceLoading ? (
    <div className="empty-state">Đang tải dữ liệu nội bộ…</div>
  ) : workspaceError ? (
    <div className="app-banner banner-danger" role="alert">{workspaceError}</div>
  ) : null;

  const dataView = (
    <>
      {route === "queue" && (
        <section>
          <div className="page-heading"><div><h1>Hàng đợi khám</h1><p>Phiếu chờ xử lý từ dữ liệu nội bộ.</p></div></div>
          {tableState || <div className="table-card"><table><thead><tr><th>Phiếu</th><th>Bệnh nhân</th><th>Khoa</th><th>Ưu tiên</th><th>Trạng thái</th><th>Phòng</th><th>Thao tác</th></tr></thead>
            <tbody>{queue.map((ticket) => <tr key={ticket.id}><td>{ticket.id}</td><td>{ticket.patient_id}</td><td>{ticket.department}</td><td>{ticket.priority}</td><td>{ticket.status}</td><td>{ticket.room || "—"}</td><td><button className="btn btn-secondary" type="button" onClick={() => startPatientSession(ticket.patient_id)}>Vào khám</button></td></tr>)}</tbody>
          </table>{!queue.length && <div className="empty-state">Chưa có phiếu chờ.</div>}</div>}
        </section>
      )}
      {route === "guidelines" && (
        <section>
          <div className="page-heading"><div><h1>Tra cứu phác đồ</h1><p>Tìm trong tài liệu guideline nội bộ (không dùng dịch vụ ngoài).</p></div></div>
          <div className="guideline-search"><input value={guidelineQuery} onChange={(event) => setGuidelineQuery(event.target.value)} placeholder="Từ khóa: hạ sốt, penicillin, creatinine…" /></div>
          {tableState || <div className="guideline-results">{guidelines.map((item) => <article key={item.title}><h3>{item.title}</h3><p>{item.excerpt}</p></article>)}{!guidelines.length && <div className="empty-state">Không có kết quả.</div>}</div>}
        </section>
      )}
      {route === "patient-detail" && (
        <section>
        <div className="page-heading"><div><h1>Chi tiết bệnh nhân</h1><p>{selectedPatient?.id || ""}</p></div><div className="workspace-header-actions"><button className="btn btn-secondary" type="button" onClick={() => setRoute("patients")}>Quay lại</button>{selectedPatient && <button className="figma-primary" type="button" onClick={() => startPatientSession(selectedPatient.id)}>Phiên khám mới</button>}</div></div>
          {selectedPatient ? (
            <div className="detail-grid">
              <div className="metric-card"><span>Họ tên</span><strong>{selectedPatient.name}</strong></div>
              <div className="metric-card"><span>Giới tính / DOB</span><strong>{selectedPatient.sex || "—"} · {selectedPatient.dob || "—"}</strong></div>
              <div className="metric-card"><span>Dị ứng</span><strong>{(selectedPatient.allergies || []).join(", ") || "Không ghi nhận"}</strong></div>
              <div className="table-card"><h3>Bệnh án trước đây</h3>{records.filter((item) => item.patient_id === selectedPatient.id).map((item) => <div className="detail-row" key={item.id}><button className="table-link" type="button" onClick={() => setDetail({ type: "record", item })}>{item.id} · {item.template_id}</button> — {item.status}</div>)}
                {!records.some((item) => item.patient_id === selectedPatient.id) && <p>Chưa có bệnh án.</p>}</div>
              <div className="table-card"><h3>Đơn thuốc trước đây</h3>{prescriptions.filter((item) => item.patient_id === selectedPatient.id).map((item) => <div className="detail-row" key={item.id}><button className="table-link" type="button" onClick={() => setDetail({ type: "rx", item })}>{item.id}</button> — {item.status}</div>)}</div>
            </div>
          ) : <div className="empty-state">Chưa chọn bệnh nhân.</div>}
        </section>
      )}
      {route === "dashboard" && (
        <WorkspaceOverview patients={patients} records={records} prescriptions={prescriptions}
          auditEntries={auditEntries} queue={queue} loading={workspaceLoading} error={workspaceError}
          recordReminders={accountSettings.preferences.recordReminders}
          unfinishedVisit={accountSettings.preferences.visitReminders && !visitCompleted && Boolean(sessionPatient || utterances.length || record || orders.length)}
          onResumeVisit={() => setRoute("session")}
          updateVersion={accountSettings.preferences.productUpdates && accountSettings.seenVersion !== appVersion ? appVersion : null}
          onDismissUpdate={() => {
            const next = { ...accountSettings, seenVersion: appVersion };
            try { saveAccountSettings(doctorId, next); } catch { /* Dismiss for this session. */ }
            setAccountSettings(next);
          }}
          onNavigate={(target) => target === "session" ? startNewSession() : setRoute(target)}
          onDetail={(type, item) => setDetail({ type, item })} />
      )}
      {route === "patients" && (
        <section>
          <div className="page-heading"><div><h1>Bệnh nhân</h1><p>Danh bạ bệnh nhân đã lưu trong hệ thống.</p></div><button type="button" className="figma-primary" onClick={() => setCreatingPatient(true)}><WorkspaceIcon name="plus"/> Bệnh nhân mới</button></div>
          {tableState || (
            <div className="table-card"><table><thead><tr><th>Mã</th><th>Họ tên</th><th>Giới tính</th><th>Điện thoại</th><th>Trạng thái</th><th>Thao tác</th></tr></thead>
              <tbody>{patients.map((patient) => <tr key={patient.id} {...openRow("patient", patient)}><td>{patient.id}</td><td><b>{patient.name}</b></td><td>{patient.sex || "—"}</td><td>{patient.phone || "—"}</td><td>{patient.status}</td><td><button className="delete-btn" type="button" onClick={(e) => { e.stopPropagation(); handleDeletePatient(patient.id); }}>Xóa</button></td></tr>)}</tbody>
            </table>{!patients.length && <div className="empty-state">Chưa có bệnh nhân.</div>}</div>
          )}
        </section>
      )}
      {route === "records" && (
        <section>
          <div className="page-heading"><div><h1>Bệnh án</h1><p>Bệnh án đã lưu từ phiên khám; các mã BA-MOCK là dữ liệu giả có thể xóa.</p></div></div>
          {tableState || (
            <div className="table-card"><table><thead><tr><th>Mã</th><th>Bệnh nhân</th><th>Mẫu</th><th>Trạng thái</th><th>Thời gian</th><th>Thao tác</th></tr></thead>
              <tbody>{records.map((record) => <tr key={record.id} {...openRow("record", record)}><td>{record.id}</td><td><b>{patientName(record.patient_id)}</b></td><td>{record.template_id}</td><td>{record.status}</td><td>{record.created_at || "—"}</td><td><button className="delete-btn" type="button" onClick={(e) => { e.stopPropagation(); handleDeleteRecord(record.id); }}>Xóa</button></td></tr>)}</tbody>
            </table>{!records.length && <div className="empty-state">Chưa có bệnh án.</div>}</div>
          )}
        </section>
      )}
      {route === "prescriptions" && (
        <section>
          <div className="page-heading"><div><h1>Đơn thuốc</h1><p>Đơn đã lưu cùng kết quả rà soát an toàn; các mã DT-MOCK là dữ liệu giả có thể xóa.</p></div></div>
          <label className="workspace-filter">Mức cảnh báo <select className="select" value={severityFilter} onChange={(event) => setSeverityFilter(event.target.value)}>
            <option value="ALL">Tất cả</option><option value="CRITICAL">Cấp 3 · Nghiêm trọng</option><option value="WARNING">Cấp 2 · Cảnh báo</option><option value="INFO">Cấp 1 · Thông tin</option><option value="NONE">Không có cảnh báo lưu</option>
          </select></label>
          {tableState || (
            <div className="table-card"><table><thead><tr><th>Mã</th><th>Bệnh nhân</th><th>Trạng thái</th><th>Thời gian</th><th>Thao tác</th></tr></thead>
              <tbody>{prescriptions.filter((item) => severityFilter === "ALL" || (severityFilter === "NONE" ? Array.isArray(item.data?.safety?.alerts) && !item.data.safety.alerts.length : item.data?.safety?.alerts?.some((a) => a.severity === severityFilter))).map((prescription) => <tr key={prescription.id} {...openRow("rx", prescription)}><td>{prescription.id}</td><td><b>{patientName(prescription.patient_id)}</b></td><td>{prescription.status}</td><td>{prescription.created_at || "—"}</td><td><button className="delete-btn" type="button" onClick={(e) => { e.stopPropagation(); handleDeletePrescription(prescription.id); }}>Xóa</button></td></tr>)}</tbody>
            </table>{!prescriptions.length && <div className="empty-state">Chưa có đơn thuốc.</div>}</div>
          )}
        </section>
      )}
      {route === "audit" && (
        <section>
          <div className="page-heading"><div><h1>Nhật ký kiểm toán</h1><p>Các sự kiện ghi đè đã được backend ghi chuỗi hash.</p></div></div>
          {tableState || (
            <div className="table-card"><table><thead><tr><th>ID</th><th>Thời gian</th><th>Bác sĩ</th><th>Mức</th><th>Lý do</th><th>Hash</th></tr></thead>
              <tbody>{auditEntries.map((entry) => <tr key={entry.id} {...openRow("audit", entry)}><td>{entry.id}</td><td>{entry.timestamp || "—"}</td><td>{entry.doctor_id}</td><td>{entry.severity}</td><td>{entry.reason_code}</td><td className="hash-cell">{entry.entry_hash}</td></tr>)}</tbody>
            </table>{!auditEntries.length && <div className="empty-state">Chưa có sự kiện kiểm toán.</div>}</div>
          )}
        </section>
      )}
    </>
  );

  const inSettings = route === "settings";
  const workspaceRoute = inSettings ? workspaceRouteBeforeSettings : route;
  const accountDisplay = getAccountDisplay(accountSettings.profile);

  return (
    <div className="figma-app">
      <aside className="figma-sidebar">
        <div className="figma-brand">
          <BrandMark />
          <div><strong>ClinGuard AI</strong><span>Trợ lý lâm sàng</span></div>
        </div>
        <nav>
          {nav.map(([key, label]) => (
            <button type="button" key={key} className={workspaceRoute === key || (workspaceRoute === "patient-detail" && key === "patients") ? "active" : ""} onClick={() => setRoute(key)}>
              <WorkspaceIcon name={key} />{label}
            </button>
          ))}
        </nav>
        <div className="figma-doctor">
          <button type="button" className="account-settings-entry" aria-label="Tài khoản & Cài đặt"
            aria-current={inSettings ? "page" : undefined} onClick={() => {
              if (inSettings) return;
              setWorkspaceRouteBeforeSettings(route);
              setRoute("settings");
            }}>
            <span className="patient-avatar" aria-hidden="true">{accountDisplay.initials}</span>
            <span><strong>{accountDisplay.name}</strong><small>{doctorId}</small></span>
            <AccountSettingsIcon name="settings" />
          </button>
        </div>
      </aside>
      <main className={`figma-main${inSettings ? " account-settings-main" : ""}`}>
        {(health.state === "offline" || (health.state !== "offline" && templatesError)) && (
          <div className="app-banner banner-danger" role="alert">
            {health.state === "offline" ? `Không kết nối backend nội bộ tại ${API_BASE_URL}.` : templatesError}
          </div>
        )}
        {route === "dashboard" && visitCompleted && sessionPatient && (
          <div className="session-notice session-notice-success visit-completed-notice" role="status">
            <div><strong>Đã hoàn tất phiên khám</strong><p>{sessionPatient.name} · {sessionPatient.id}</p></div>
          </div>
        )}
        {route === "session" && sessionView}
        {inSettings && <AccountSettings key={doctorId} settings={accountSettings}
          onSave={updateAccountSettings} onRequestLogout={() => setConfirmLogout(true)} />}
        {route !== "session" && !inSettings && dataView}
      </main>
      {route === "session" && visitCompletionOpen && <VisitCompletionDialog patient={sessionPatient}
        recordSaved={recordIsSaved} prescriptionSaved={prescriptionIsSaved} hasPrescriptionDraft={hasPrescriptionDraft}
        hasIncompleteOrders={hasIncompleteOrders} onClose={() => setVisitCompletionOpen(false)}
        onReturnToSave={(step) => {
          setVisitCompletionOpen(false);
          setSessionStep(step);
          requestAnimationFrame(() => document.querySelector(".workspace-steps [aria-current='step']")?.focus());
        }}
        onComplete={() => {
          setVisitCompletionOpen(false);
          setVisitCompleted(true);
          setRoute("dashboard");
        }} />}
      {confirmLogout && <AccountSettingsDialog title="Đăng xuất tài khoản?"
        message="Bạn sẽ kết thúc phiên đăng nhập hiện tại. Hãy kiểm tra và lưu các thay đổi đang thực hiện trước khi đăng xuất."
        onClose={() => setConfirmLogout(false)} onConfirm={handleLogout} />}
      <ClinicalDetail detail={detail} patients={patients} records={records} prescriptions={prescriptions} templates={templates}
        onStatusChange={async (type, id) => {
          const result = await (type === "record" ? approveRecord(id) : reviewPrescription(id));
          const update = (items) => items.map((item) => item.id === id ? { ...item, status: result.status } : item);
          if (type === "record") setRecords(update);
          else setPrescriptions(update);
          setDetail((current) => {
            const refresh = (entry) => entry ? {
              ...entry,
              item: entry.type === type && entry.item.id === id ? { ...entry.item, status: result.status } : entry.item,
              previous: refresh(entry.previous),
            } : null;
            return refresh(current);
          });
        }}
        onDetail={(type, item) => setDetail((previous) => ({ type, item, previous }))}
        onBack={() => setDetail(detail?.previous || null)} onStartSession={(id) => { setDetail(null); startPatientSession(id); }}
        onClose={closeDetail} />
      {creatingPatient && <PatientCreate onClose={() => setCreatingPatient(false)} onCreated={(id) => {
        setCreatingPatient(false);
        if (route === "session") attachSessionPatient(id);
        else { listPatients().then(setPatients).catch((e) => setWorkspaceError(extractErrorMessage(e))); }
      }}/>}
      <PrintPrescription document={printDocument} onClose={() => setPrintDocument(null)}/>
      {modal.open && checkResult && checkResult.alerts.length > 0 && (
        <AlertModal
          alerts={checkResult.alerts}
          focusAlertId={modal.alertId}
          handled={handled}
          doctorId={doctorId}
          sessionId={sessionId}
          onHandled={handleAlertHandled}
          onClose={handleCloseModal}
        />
      )}
    </div>
  );
}
