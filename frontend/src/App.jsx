import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import AlertModal from "./components/AlertModal.jsx";
import WorkspaceOverview from "./components/WorkspaceOverview.jsx";
import WorkspaceIcon from "./components/WorkspaceIcon.jsx";
import BrandMark from "./components/BrandMark.jsx";
import ClinicalDetail from "./components/ClinicalDetail.jsx";
import PatientCreate from "./components/PatientCreate.jsx";
import PrintPrescription from "./components/PrintPrescription.jsx";
import AudioPanel from "./components/AudioPanel.jsx";
import MedicalRecordForm from "./components/MedicalRecordForm.jsx";
import PrescriptionForm from "./components/PrescriptionForm.jsx";
import TemplateSelector from "./components/TemplateSelector.jsx";
import {
  API_BASE_URL,
  approveRecord,
  reviewPrescription,
  checkPrescription,
  clearAuthToken,
  demoLogout,
  extractErrorCode,
  extractErrorMessage,
  extractMedicalRecord,
  getAuthToken,
  getHealth,
  getLlmStatus,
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
  resetLlmConfig,
  searchGuidelines,
  setAuthToken,
  transcribeAudio,
  updateLlmConfig,
} from "./api/client.js";
import { buildOrderPayloads } from "./utils/prescription.js";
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
  for (const [key, value] of Object.entries(record?.demographics || {})) {
    if (value != null) demographics[key] = value;
  }
  const allergies = [...(record?.allergies || [])];
  for (const entry of patient?.allergies || []) {
    const value = typeof entry === "string" ? entry : entry?.value;
    if (value && !allergies.some((a) => a.value?.trim().toLowerCase() === value.trim().toLowerCase())) {
      allergies.push({ value, quote: "", utterance_id: "", verified: false });
    }
  }
  return { demographics, allergies, current_meds: record?.current_meds || [] };
}

function createEmptyRecord(template, patient) {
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

export default function App() {
  const [authenticated, setAuthenticated] = useState(() => {
    try {
      return sessionStorage.getItem("clinguard.demoAuth") === "1" && Boolean(getAuthToken());
    } catch {
      return false;
    }
  });
  const [loginDoctorId, setLoginDoctorId] = useState(loadDoctorId);
  const [loginError, setLoginError] = useState(null);
  const [route, setRoute] = useState("dashboard");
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
  const [sessionPatient, setSessionPatient] = useState(null);
  const [sessionStep, setSessionStep] = useState(1);
  const [detail, setDetail] = useState(null);
  const closeDetail = useCallback(() => setDetail(null), []);
  const [creatingPatient, setCreatingPatient] = useState(false);
  const [printDocument, setPrintDocument] = useState(null);
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [savedRecordId, setSavedRecordId] = useState(null);
  const [savedPrescriptionId, setSavedPrescriptionId] = useState(null);
  const [savingRecord, setSavingRecord] = useState(false);
  const [savingPrescription, setSavingPrescription] = useState(false);
  const [sessionNotice, setSessionNotice] = useState(null);

  useEffect(() => {
    if (!authenticated) return;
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
  const [llmStatus, setLlmStatus] = useState({
    state: "idle",
    baseUrl: "",
    defaultBaseUrl: "",
    source: "env",
    latencyMs: null,
    errorCode: null,
    message: "",
  });
  const [llmUrlInput, setLlmUrlInput] = useState("");
  const [llmChecking, setLlmChecking] = useState(false);
  const [llmSaving, setLlmSaving] = useState(false);
  const [llmFeedback, setLlmFeedback] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const llmInputRef = useRef(null);
  const settingsDetailsRef = useRef(null);
  const [templates, setTemplates] = useState([]);
  const [templatesError, setTemplatesError] = useState(null);
  const [selectedTemplateId, setSelectedTemplateId] = useState(null);

  // --- Transcript & audio ----------------------------------------------------
  const [utterances, setUtterances] = useState([]);
  const [audioUrl, setAudioUrl] = useState(null);
  const [sourceLabel, setSourceLabel] = useState("");
  const [transcribing, setTranscribing] = useState(false);
  const [transcribeError, setTranscribeError] = useState(null);

  // --- Extraction ------------------------------------------------------------
  const [record, setRecord] = useState(null);
  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState(null);
  const [extractErrorCodeState, setExtractErrorCodeState] = useState(null);
  const [extractAttempt, setExtractAttempt] = useState(0);
  const extractSeq = useRef(0);
  const extractWork = useRef({ template: null, pending: null, running: false });
  const liveGeneration = useRef(0);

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
  const [doctorId, setDoctorId] = useState(loadDoctorId);
  const [sessionId, setSessionId] = useState(loadSessionId);

  const audioUrlRef = useRef(null);

  useEffect(() => {
    if (!authenticated) return;
    try {
      localStorage.setItem("clinguard.doctorId", doctorId);
    } catch {
      /* ignore */
    }
  }, [authenticated, doctorId]);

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
        setSelectedTemplateId((previous) => previous || items[0]?.template_id || null);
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

  const refreshLlmStatus = useCallback(async ({ syncInput = false, showFeedback = false } = {}) => {
    setLlmChecking(true);
    setLlmStatus((prev) => (prev.state === "idle" ? { ...prev, state: "checking" } : prev));
    try {
      const data = await getLlmStatus();
      const connected = data?.connected === true;
      setLlmStatus({
        state: connected ? "connected" : "disconnected",
        baseUrl: data?.base_url || "",
        defaultBaseUrl: data?.default_base_url || "",
        source: data?.source || "env",
        latencyMs: data?.latency_ms ?? null,
        errorCode: data?.error_code || null,
        message: data?.message || "",
      });
      if (syncInput && data?.base_url) {
        setLlmUrlInput(data.base_url);
      } else {
        setLlmUrlInput((prev) => prev || data?.base_url || "");
      }
      if (showFeedback) {
        setLlmFeedback({
          type: connected ? "success" : "error",
          text: data?.message || (connected ? "Đã kết nối Colab LLM." : "Mất kết nối tới Colab LLM."),
        });
      }
      return data;
    } catch (error) {
      const msg = extractErrorMessage(error);
      setLlmStatus((prev) => ({
        ...prev,
        state: "disconnected",
        errorCode: extractErrorCode(error) || "LLM_STATUS_ERROR",
        message: msg,
      }));
      if (showFeedback) {
        setLlmFeedback({ type: "error", text: msg });
      }
      return null;
    } finally {
      setLlmChecking(false);
    }
  }, []);

  useEffect(() => {
    if (!authenticated) return;
    void refreshLlmStatus({ syncInput: true });
  }, [authenticated, refreshLlmStatus]);

  const handleTestLlmUrl = useCallback(async () => {
    const candidate = llmUrlInput.trim();
    if (!candidate) {
      await refreshLlmStatus({ syncInput: true, showFeedback: true });
      return;
    }
    setLlmChecking(true);
    setLlmFeedback(null);
    try {
      const data = await getLlmStatus(candidate);
      const connected = data?.connected === true;
      setLlmFeedback({
        type: connected ? "success" : "error",
        text: data?.message || (connected ? "Kết nối thành công." : "Không kết nối được tới link LLM này."),
      });
      if (data?.base_url && data.base_url === llmStatus.baseUrl) {
        setLlmStatus((prev) => ({
          ...prev,
          state: connected ? "connected" : "disconnected",
          latencyMs: data?.latency_ms ?? null,
          errorCode: data?.error_code || null,
          message: data?.message || "",
        }));
      }
    } catch (error) {
      setLlmFeedback({ type: "error", text: extractErrorMessage(error) });
    } finally {
      setLlmChecking(false);
    }
  }, [llmUrlInput, llmStatus.baseUrl, refreshLlmStatus]);

  const handleApplyLlmUrl = useCallback(async (event) => {
    event?.preventDefault();
    const candidate = llmUrlInput.trim();
    if (!candidate) {
      setLlmFeedback({ type: "error", text: "Vui lòng dán link Colab LLM (https://...trycloudflare.com/v1)." });
      return;
    }
    setLlmSaving(true);
    setLlmFeedback(null);
    try {
      const updated = await updateLlmConfig({ base_url: candidate });
      if (updated?.base_url) setLlmUrlInput(updated.base_url);
      const status = await refreshLlmStatus({ syncInput: true });
      if (status?.connected) {
        setLlmFeedback({
          type: "success",
          text: `${updated?.message || "Đã áp dụng link LLM mới."} ${status.message || ""}`.trim(),
        });
      } else {
        setLlmFeedback({
          type: "error",
          text: `Đã áp dụng link mới (${updated?.base_url || candidate}), nhưng chưa kết nối được: ${status?.message || "Vui lòng kiểm tra lại Colab."}`,
        });
      }
    } catch (error) {
      setLlmFeedback({ type: "error", text: extractErrorMessage(error) });
    } finally {
      setLlmSaving(false);
    }
  }, [llmUrlInput, refreshLlmStatus]);

  const handleResetLlmUrl = useCallback(async () => {
    setLlmSaving(true);
    setLlmFeedback(null);
    try {
      const reset = await resetLlmConfig();
      if (reset?.base_url) setLlmUrlInput(reset.base_url);
      const status = await refreshLlmStatus({ syncInput: true });
      setLlmFeedback({
        type: status?.connected ? "success" : "info",
        text: `${reset?.message || "Đã khôi phục link mặc định."}${status?.message ? ` ${status.message}` : ""}`,
      });
    } catch (error) {
      setLlmFeedback({ type: "error", text: extractErrorMessage(error) });
    } finally {
      setLlmSaving(false);
    }
  }, [refreshLlmStatus]);

  const handleOpenLlmSettings = useCallback(() => {
    setSettingsOpen(true);
    setTimeout(() => {
      settingsDetailsRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      llmInputRef.current?.focus();
      llmInputRef.current?.select();
    }, 60);
  }, []);

  const selectedTemplate = useMemo(
    () => templates.find((template) => template.template_id === selectedTemplateId) || null,
    [templates, selectedTemplateId]
  );

  // --- Reset patient-specific state when a new dialogue / audio arrives -----
  const resetForNewPatient = useCallback(() => {
    liveGeneration.current += 1;
    extractSeq.current += 1;
    extractWork.current.pending = null;
    setSavedRecordId(null);
    setSavedPrescriptionId(null);
    setSessionNotice(null);
    setPrintDocument(null);
    setRecord(null);
    setExtractError(null);
    setExtractErrorCodeState(null);
    setOrders([]);
    setCheckResult(null);
    setCheckError(null);
    setChecking(false);
    setHandled({});
    setModal({ open: false, alertId: null });
    setActiveUtteranceId(null);
    setSourceLabel("");
  }, []);

  const handleLoadSample = useCallback(
    (dialogue) => {
      if (!dialogue) return;
      setTranscribeError(null);
      replaceAudioUrl(null);
      resetForNewPatient();
      setSourceLabel(`Hội thoại mẫu: ${dialogue.title}`);
      setUtterances(dialogue.utterances);
      setSelectedTemplateId(dialogue.suggested_template_id);
      setExtractAttempt((count) => count + 1);
    },
    [replaceAudioUrl, resetForNewPatient]
  );

  const handleTranscribeAudio = useCallback(
    async (blob, filename) => {
      setTranscribing(true);
      setTranscribeError(null);
      try {
        const list = await transcribeAudio(blob, filename);
        resetForNewPatient();
        setUtterances(Array.isArray(list) ? list : []);
        setSourceLabel(`Âm thanh xử lý cục bộ • ${filename}`);
        try {
          replaceAudioUrl(URL.createObjectURL(blob));
        } catch {
          replaceAudioUrl(null);
        }
        setExtractAttempt((count) => count + 1);
      } catch (error) {
        setTranscribeError(extractErrorMessage(error));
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

  const changeSpeaker = (id, speaker) => setUtterances((items) =>
    items.map((item) => item.utterance_id === id ? { ...item, speaker } : item));

  const selectedTemplateIdRef = useRef(selectedTemplateId);
  selectedTemplateIdRef.current = selectedTemplateId;

  const handleTemplateChange = useCallback((templateId) => {
    if (!templateId || selectedTemplateIdRef.current === templateId) return;
    setSelectedTemplateId(templateId);
    setRecord(null);
    setExtractError(null);
    setExtractErrorCodeState(null);
  }, []);

  const handleRetryExtract = useCallback(() => setExtractAttempt((count) => count + 1), []);

  const handleCreateManualRecord = useCallback(() => {
    setExtractError(null);
    setExtractErrorCodeState(null);
    setRecord(createEmptyRecord(selectedTemplate || templates[0], sessionPatient));
  }, [selectedTemplate, templates, sessionPatient]);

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
    const seq = extractSeq.current;
    const drain = async () => {
      if (work.running) return;
      work.running = true;
      while (work.pending) {
        const job = work.pending;
        work.pending = null;
        setExtracting(true);
        setExtractError(null);
        setExtractErrorCodeState(null);
        try {
          const result = await extractMedicalRecord(job.template, job.utterances);
          if (job.seq === extractSeq.current) setRecord(result);
        } catch (error) {
          if (job.seq === extractSeq.current) {
            const errCode = extractErrorCode(error);
            setExtractError(extractErrorMessage(error));
            setExtractErrorCodeState(errCode);
            void refreshLlmStatus();
          }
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

  const handleSaveRecord = useCallback(async () => {
    const templateId = selectedTemplateId || record?.template_id || templates[0]?.template_id;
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
    setSavingRecord(true);
    setSessionNotice(null);
    try {
      const id = uid("rec");
      await createRecord({
        id,
        patient_id: sessionPatient.id,
        template_id: templateId,
        status: "Nháp",
        data: record,
      });
      setSavedRecordId(id);
      setWorkspaceError(null);
      setSessionNotice({
        type: "success",
        text: `Đã lưu bệnh án ${id} cho bệnh nhân ${sessionPatient.name}.`,
        actionLabel: "Xem mục Bệnh án",
        actionRoute: "records",
      });
      listRecords().then((list) => setRecords(list || [])).catch(() => {});
    } catch (error) {
      const message = extractErrorMessage(error);
      setWorkspaceError(message);
      setSessionNotice({ type: "error", text: `Lưu bệnh án thất bại: ${message}` });
    } finally {
      setSavingRecord(false);
    }
  }, [record, selectedTemplateId, templates, sessionPatient, savingRecord]);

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
      setSavedPrescriptionId(id);
      setWorkspaceError(null);
      setSessionNotice({
        type: "success",
        text: `Đã lưu đơn thuốc ${id} cho bệnh nhân ${sessionPatient.name}.`,
        actionLabel: "Xem mục Đơn thuốc",
        actionRoute: "prescriptions",
      });
      listPrescriptions().then((list) => setPrescriptions(list || [])).catch(() => {});
    } catch (error) {
      const message = extractErrorMessage(error);
      setWorkspaceError(message);
      setSessionNotice({ type: "error", text: `Lưu đơn thuốc thất bại: ${message}` });
    } finally {
      setSavingPrescription(false);
    }
  }, [payloadOrders, checkResult, handled, sessionPatient, savedRecordId, savingPrescription]);

  const handleDemoLogin = useCallback(async (event) => {
    event?.preventDefault();
    setLoginError(null);
    try {
      const normalizedDoctorId = (loginDoctorId || "BS_001").trim() || "BS_001";
      const response = await demoLogin({ doctor_id: normalizedDoctorId });
      const nextSessionId = uid("ses");
      setAuthToken(response?.token || "");
      setDoctorId(normalizedDoctorId);
      setSessionId(nextSessionId);
      try {
        sessionStorage.setItem("clinguard.demoAuth", "1");
        sessionStorage.setItem("clinguard.sessionId", nextSessionId);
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
    void demoLogout().catch(() => {});
    clearAuthToken();
    try {
      sessionStorage.removeItem("clinguard.demoAuth");
      sessionStorage.removeItem("clinguard.sessionId");
      localStorage.removeItem("clinguard.doctorId");
    } catch {
      /* ignore */
    }
    resetForNewPatient();
    setSessionPatient(null);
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
    setSettingsOpen(false);
    setLlmFeedback(null);
    setRoute("dashboard");
    setLoginError(null);
    setLoginDoctorId("BS_001");
    setDoctorId("BS_001");
    setSessionId(uid("ses"));
    setAuthenticated(false);
  }, [resetForNewPatient, replaceAudioUrl]);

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

  const attachSessionPatient = useCallback(async (patientId) => {
    if (!patientId) return;
    try {
      const patient = await getPatient(patientId);
      setSessionPatient(patient);
      setWorkspaceError(null);
      setSessionNotice({
        type: "success",
        text: `Đã gắn bệnh nhân ${patient.name} (${patient.id}) vào phiên khám hiện tại.`,
      });
      listPatients().then((list) => setPatients(list || [])).catch(() => {});
    } catch (error) {
      const message = extractErrorMessage(error);
      setWorkspaceError(message);
      setSessionNotice({ type: "error", text: message });
    }
  }, []);

  const startPatientSession = useCallback(async (patientId) => {
    try {
      const patient = await getPatient(patientId);
      setSessionPatient(patient);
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
  }, [resetForNewPatient, replaceAudioUrl]);

  const startNewSession = () => {
    setSessionPatient(null);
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
        <section className="figma-login-left">
          <div className="figma-brand login-brand"><BrandMark/><div><strong>ClinGuard AI</strong><span>Trợ lý lâm sàng</span></div></div>
          <div className="figma-login-hero">
            <h1>Lắng nghe – Chuẩn hóa – <span>Bảo vệ.</span></h1>
            <p>Hệ thống trợ lý ghi bệnh án và kiểm soát an toàn kê đơn vận hành nội bộ.</p>
            <div className="figma-workflow">
              <div><i><WorkspaceIcon name="session"/></i><section><b>1. Ghi nhận hội thoại cục bộ</b><span>PhoWhisper nội bộ</span></section></div>
              <div><i><WorkspaceIcon name="records"/></i><section><b>2. Chuẩn hóa bệnh án</b><span>29 mẫu Bộ Y tế</span></section></div>
              <div><i><WorkspaceIcon name="audit"/></i><section><b>3. Lá chắn an toàn</b><span>Rà soát xác định 3 cấp</span></section></div>
            </div>
          </div>
        </section>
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
  const activeTemplateId = selectedTemplateId || record?.template_id || templates[0]?.template_id;
  const canSaveRecord = Boolean(record && activeTemplateId && sessionPatient && !savingRecord);
  const canSavePrescription = Boolean(payloadOrders.length > 0 && sessionPatient && !savingPrescription);

  const quickPatientPicker = (
    <div className="quick-patient-controls">
      <select
        className="select"
        aria-label="Chọn nhanh bệnh nhân"
        value=""
        onChange={(event) => attachSessionPatient(event.target.value)}
      >
        <option value="" disabled>Chọn bệnh nhân…</option>
        {patients.map((patient) => (
          <option key={patient.id} value={patient.id}>{patient.name} · {patient.id}</option>
        ))}
      </select>
      <button type="button" className="btn btn-secondary btn-sm" onClick={() => setCreatingPatient(true)}>
        + Bệnh nhân mới
      </button>
    </div>
  );

  const llmBadgeText =
    llmStatus.state === "connected"
      ? "Colab LLM: Đang kết nối"
      : llmStatus.state === "disconnected"
        ? "Colab LLM: Mất kết nối"
        : "Colab LLM: Đang kiểm tra…";
  const llmBadgeTone =
    llmStatus.state === "connected"
      ? "is-connected"
      : llmStatus.state === "disconnected"
        ? "is-disconnected"
        : "is-checking";

  const sessionView = (
    <section className="workspace-session">
      <div className="patient-context">
        <div className="patient-identity">
          <span className="patient-avatar">{sessionPatient?.name?.split(" ").slice(-2).map((part) => part[0]).join("").toUpperCase() || "PK"}</span>
          <div><strong>{sessionPatient?.name || "Phiên khám mới"}</strong><p>{sessionPatient?.id || "Chưa chọn bệnh nhân"}{sessionPatient?.sex ? ` · ${sessionPatient.sex}` : ""}</p></div>
        </div>
        {sessionPatient?.allergies?.length > 0 && <span className="workspace-badge danger">Dị ứng · {sessionPatient.allergies.join(", ")}</span>}
        <div className="llm-status-group">
          <button
            type="button"
            className={`llm-status-badge ${llmBadgeTone}`}
            onClick={handleOpenLlmSettings}
            title={llmStatus.message || "Mở cài đặt link Colab LLM"}
          >
            <span className="llm-status-dot" aria-hidden="true" />
            <span>{llmBadgeText}</span>
            {llmStatus.state === "connected" && llmStatus.latencyMs != null && (
              <small>{llmStatus.latencyMs}ms</small>
            )}
          </button>
          <button
            type="button"
            className="llm-refresh-btn"
            onClick={() => void refreshLlmStatus()}
            disabled={llmChecking}
            aria-label="Làm mới trạng thái Colab LLM"
            title="Kiểm tra lại kết nối Colab LLM"
          >
            ↻
          </button>
        </div>
        {!sessionPatient && <div className="workspace-header-actions"><select className="select" aria-label="Chọn bệnh nhân" value="" onChange={(event) => attachSessionPatient(event.target.value)}>
          <option value="" disabled>Chọn bệnh nhân</option>{patients.map((patient) => <option key={patient.id} value={patient.id}>{patient.name} · {patient.id}</option>)}
        </select><button type="button" className="figma-primary" onClick={() => setCreatingPatient(true)}><WorkspaceIcon name="plus"/> Bệnh nhân mới</button></div>}
      </div>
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
          onClick={() => setSessionStep(index + 1)}><span>{sessionStep > index + 1 ? "✓" : index + 1}</span>{label}</button>)}
      </div>
      <div className="workspace-step-content" hidden={sessionStep !== 1}>
        <AudioPanel utterances={utterances} audioUrl={audioUrl} record={record} template={selectedTemplate}
          transcribing={transcribing} transcribeError={transcribeError} sourceLabel={sourceLabel}
          activeUtteranceId={activeUtteranceId} onSelectUtterance={handleSelectUtterance}
          onLoadSample={handleLoadSample} onTranscribeAudio={handleTranscribeAudio}
          onStartLive={beginLiveTranscript} onSpeakerChange={changeSpeaker} />
      </div>
      <div className="workspace-step-content" hidden={sessionStep !== 2}>
        <TemplateSelector templates={templates} value={selectedTemplateId || ""} onChange={handleTemplateChange} />
        <MedicalRecordForm record={record} template={selectedTemplate} extracting={extracting} extractError={extractError}
          extractErrorCode={extractErrorCodeState} hasUtterances={utterances.length > 0} onRetry={handleRetryExtract}
          onOpenLlmSettings={handleOpenLlmSettings} onCreateManualRecord={handleCreateManualRecord}
          onChange={setRecord} onFocusUtterance={(id) => { handleSelectUtterance(id); setSessionStep(1); }}
          activeUtteranceId={activeUtteranceId} />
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
                {extracting
                  ? "Đang trích xuất bệnh án từ hội thoại…"
                  : "Chưa có nội dung bệnh án — trích xuất từ Bước 1 hoặc"}
              </span>
              {!extracting && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleCreateManualRecord}
                >
                  Tạo bệnh án nhập tay
                </button>
              )}
            </div>
          ) : savedRecordId ? (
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
          ) : savedPrescriptionId ? (
            <span className="action-saved-badge" role="status">✓ Đã lưu: {savedPrescriptionId}</span>
          ) : null}
        </div>
      </div>
      <div className="workspace-step-footer">
        <button className="btn btn-secondary" type="button" onClick={() => sessionStep > 1 ? setSessionStep(sessionStep - 1) : setRoute("dashboard")}>{sessionStep > 1 ? "← Bước trước" : "← Tổng quan"}</button>
        {sessionStep < 3 ? <button className="figma-primary" type="button" onClick={() => setSessionStep(sessionStep + 1)}>Tiếp tục →</button>
          : <button className="btn btn-secondary" type="button" onClick={() => setRoute("dashboard")}>Về tổng quan</button>}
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

  return (
    <div className="figma-app">
      <aside className="figma-sidebar">
        <div className="figma-brand">
          <BrandMark/>
          <div><strong>ClinGuard AI</strong><span>Trợ lý lâm sàng</span></div>
        </div>
        <nav>
          {nav.map(([key, label]) => (
            <button type="button" key={key} className={route === key || (route === "patient-detail" && key === "patients") ? "active" : ""} onClick={() => setRoute(key)}>
              <WorkspaceIcon name={key} />{label}
            </button>
          ))}
        </nav>
        <div className="figma-doctor">
          <details
            ref={settingsDetailsRef}
            open={settingsOpen}
            onToggle={(event) => setSettingsOpen(event.currentTarget.open)}
          >
            <summary>
              <span className="doctor-caption">
                <span className="patient-avatar">BS</span>
                <span><strong>Bác sĩ</strong><small>{doctorId}</small></span>
              </span>
              <WorkspaceIcon name="settings"/>
            </summary>
            <div className="doctor-settings-panel">
              <label className="doctor-id-field">
                <span>Mã bác sĩ</span>
                <input aria-label="Mã bác sĩ" value={doctorId} onChange={(event) => setDoctorId(event.target.value)} />
              </label>

              <form className="llm-settings-box" onSubmit={handleApplyLlmUrl}>
                <div className="llm-settings-head">
                  <span className={`llm-status-badge llm-status-badge-compact ${llmBadgeTone}`}>
                    <span className="llm-status-dot" aria-hidden="true" />
                    <span>{llmBadgeText}</span>
                  </span>
                  <button
                    type="button"
                    className="llm-refresh-btn"
                    onClick={() => void refreshLlmStatus({ showFeedback: true })}
                    disabled={llmChecking || llmSaving}
                    aria-label="Làm mới kết nối Colab LLM"
                    title="Kiểm tra lại trạng thái hiện tại"
                  >
                    ↻
                  </button>
                </div>

                <label className="llm-url-field">
                  <span>Link Colab LLM (/v1)</span>
                  <input
                    ref={llmInputRef}
                    type="text"
                    inputMode="url"
                    spellCheck={false}
                    aria-label="Link Colab LLM"
                    placeholder="https://...trycloudflare.com/v1"
                    value={llmUrlInput}
                    onChange={(event) => setLlmUrlInput(event.target.value)}
                    disabled={llmSaving}
                  />
                </label>

                <div className="llm-settings-actions">
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    onClick={handleTestLlmUrl}
                    disabled={llmChecking || llmSaving}
                  >
                    {llmChecking ? "Đang kiểm tra…" : "Kiểm tra"}
                  </button>
                  <button
                    type="submit"
                    className="figma-primary btn-xs"
                    disabled={llmSaving || llmChecking}
                  >
                    {llmSaving ? "Đang áp dụng…" : "Áp dụng"}
                  </button>
                  {llmStatus.source === "runtime" && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-xs"
                      onClick={handleResetLlmUrl}
                      disabled={llmSaving || llmChecking}
                      title="Khôi phục link LLM_BASE_URL mặc định từ .env"
                    >
                      Mặc định
                    </button>
                  )}
                </div>

                {llmFeedback && (
                  <div
                    className={`llm-feedback is-${llmFeedback.type}`}
                    role={llmFeedback.type === "error" ? "alert" : "status"}
                  >
                    {llmFeedback.text}
                  </div>
                )}
              </form>
            </div>
          </details>
          <button type="button" className="figma-logout-btn" onClick={handleLogout}>
            <WorkspaceIcon name="logout" size={17}/>
            <span>Đăng xuất</span>
          </button>
        </div>
      </aside>
      <main className="figma-main">
        {(health.state === "offline" || (health.state !== "offline" && templatesError)) && (
          <div className="app-banner banner-danger" role="alert">
            {health.state === "offline" ? `Không kết nối backend nội bộ tại ${API_BASE_URL}.` : templatesError}
          </div>
        )}
        {route === "session" ? sessionView : dataView}
      </main>
      <ClinicalDetail detail={detail} patients={patients} records={records} prescriptions={prescriptions}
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
