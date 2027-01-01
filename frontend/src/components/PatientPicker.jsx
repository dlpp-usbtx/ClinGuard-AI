import { useEffect, useRef, useState } from "react";
import { extractErrorMessage, getAppointmentForSelection, listAppointments } from "../api/client.js";

const timeZone = "Asia/Ho_Chi_Minh";
const clinicDate = new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" });
const clinicTime = new Intl.DateTimeFormat("vi-VN", { timeZone, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const dateLabel = new Intl.DateTimeFormat("vi-VN", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" });

function todayAtClinic() {
  const parts = Object.fromEntries(clinicDate.formatToParts(new Date()).map(({ type, value }) => [type, value]));
  return [parts.year, parts.month, parts.day].join("-");
}

export function formatAppointmentTime(value) {
  return `${dateLabel.format(new Date(value))} · ${clinicTime.format(new Date(value))}`;
}

function appointmentStatus(appointment) {
  if (appointment.status === "cancelled") return { label: "Đã hủy", color: "review", reason: "Lịch đã hủy không thể tiến hành khám." };
  if (!appointment.patient_id) return { label: "Cần đối chiếu", color: "review", reason: "Mã lịch hẹn chưa được liên kết với hồ sơ ClinGuard AI." };
  if (appointment.status !== "checked_in") return { label: "Chưa đến", color: "wait", reason: "Chỉ có thể tiến hành sau khi bệnh nhân được tiếp nhận." };
  return { label: "Đã tiếp nhận", color: "ready" };
}

const plain = (value) => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().replace(/đ/g, "d").trim();

export default function PatientPicker({ patients, patientsLoading, patientsError, onSelect, onClose }) {
  const [source, setSource] = useState("schedule");
  const [day, setDay] = useState(todayAtClinic);
  const [hour, setHour] = useState("");
  const [query, setQuery] = useState("");
  const [result, setResult] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [pickedId, setPickedId] = useState(null);
  const [selecting, setSelecting] = useState(false);
  const [selectionError, setSelectionError] = useState(null);
  const heading = useRef(null);
  const pendingSelection = useRef(null);
  const schedule = source === "schedule";

  useEffect(() => {
    heading.current?.focus();
    return () => pendingSelection.current?.abort();
  }, []);

  useEffect(() => {
    if (!schedule || !day) return;
    const controller = new AbortController();
    listAppointments(day, controller.signal).then((items) => {
      if (!controller.signal.aborted) setResult({ day, attempt, items });
    }).catch((error) => {
      if (!controller.signal.aborted) setResult({ day, attempt, error: extractErrorMessage(error) });
    });
    return () => controller.abort();
  }, [schedule, day, attempt]);

  const currentResult = result?.day === day && result?.attempt === attempt ? result : null;
  const appointments = currentResult?.items || [];
  const hours = [...new Set(appointments.map((entry) => clinicTime.format(new Date(entry.scheduled_at)).slice(0, 2)))].sort();
  const search = plain(query);
  const entries = schedule ? appointments : patients;
  const visible = entries.filter((entry) => {
    if (schedule && hour && !clinicTime.format(new Date(entry.scheduled_at)).startsWith(hour + ":")) return false;
    const searchable = schedule
      ? [entry.patient_display_name, entry.patient_name, entry.patient_code, entry.patient_id, entry.queue_number]
      : [entry.name, entry.id];
    return plain(searchable.filter(Boolean).join(" ")).includes(search);
  });
  const picked = visible.find((entry) => entry.id === pickedId);
  const status = picked && schedule ? appointmentStatus(picked) : null;
  const loading = schedule ? Boolean(day && !currentResult) : patientsLoading;
  const error = schedule ? currentResult?.error : patientsError;

  function changeSource(next) {
    if (source === next) return;
    setSource(next);
    if (next === "schedule") setAttempt((count) => count + 1);
    setQuery("");
    setPickedId(null);
    setSelectionError(null);
  }

  async function proceed(event) {
    event.preventDefault();
    if (!picked || status?.reason || pendingSelection.current) return;
    const controller = new AbortController();
    pendingSelection.current = controller;
    setSelecting(true);
    setSelectionError(null);
    try {
      if (schedule) {
        const latest = await getAppointmentForSelection(picked.id, controller.signal);
        if (["patient_id", "patient_code", "scheduled_at", "queue_number"].some((key) => latest[key] !== picked[key])) {
          setPickedId(null);
          setAttempt((count) => count + 1);
          setSelectionError("Lịch hẹn vừa thay đổi. Hãy kiểm tra lại bệnh nhân, giờ hẹn và số thứ tự.");
          return;
        }
        await onSelect(latest.patient_id, latest, controller.signal);
      } else {
        await onSelect(picked.id, null, controller.signal);
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        if (schedule && [404, 409].includes(failure.response?.status)) {
          setPickedId(null);
          setAttempt((count) => count + 1);
        }
        setSelectionError(extractErrorMessage(failure));
      }
    } finally {
      pendingSelection.current = null;
      if (!controller.signal.aborted) setSelecting(false);
    }
  }

  function changeDay(event) {
    setDay(event.target.value);
    setHour("");
    setPickedId(null);
    setSelectionError(null);
  }

  return (
    <section id="session-patient-picker" className="session-patient-picker" aria-labelledby="patient-picker-heading">
      <header className="patient-picker-header">
        <div>
          <h2 id="patient-picker-heading" ref={heading} tabIndex={-1}>Chọn bệnh nhân</h2>
          <p>{!schedule ? "Danh bạ ClinGuard AI" : appointments.length && appointments.every((entry) => entry.source === "demo")
            ? "Hệ thống đặt khám · Dữ liệu mẫu" : "Lịch hẹn từ hệ thống đặt khám"}</p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" disabled={selecting} onClick={onClose}>Đóng</button>
      </header>
      <div className="patient-picker-sources" role="group" aria-label="Nguồn bệnh nhân">
        <button type="button" aria-pressed={schedule} disabled={selecting} onClick={() => changeSource("schedule")}>Lịch đặt trước</button>
        <button type="button" aria-pressed={!schedule} disabled={selecting} onClick={() => changeSource("directory")}>Danh bạ bệnh nhân</button>
      </div>
      <form onSubmit={proceed}>
        <div className={`patient-picker-filters${schedule ? "" : " directory"}`}>
          {schedule && <>
            <label>Ngày khám<input type="date" className="input" value={day} disabled={selecting} onChange={changeDay} /></label>
            <label>Khung giờ<select className="select" value={hour} disabled={selecting} onChange={(event) => {
              setHour(event.target.value); setPickedId(null); setSelectionError(null);
            }}>
              <option value="">Tất cả khung giờ</option>
              {hours.map((start) => <option key={start} value={start}>{start}:00–{String(Number(start) + 1).padStart(2, "0")}:00</option>)}
            </select></label>
          </>}
          <label>Tìm bệnh nhân<input type="search" className="input" value={query} disabled={selecting}
            placeholder={schedule ? "Tên, mã bệnh nhân hoặc STT" : "Tên hoặc mã bệnh nhân"}
            onKeyDown={(event) => { if (event.key === "Enter") event.preventDefault(); }}
            onChange={(event) => { setQuery(event.target.value); setSelectionError(null); }} /></label>
        </div>

        {loading && <p className="patient-picker-message" role="status">{schedule ? "Đang tải lịch hẹn…" : "Đang tải danh bạ…"}</p>}
        {error && <div className="patient-picker-message" role="alert">
          <span>{schedule ? "Không tải được lịch hẹn." : "Không tải được danh bạ bệnh nhân."} {error}</span>
          {schedule && <button type="button" className="btn btn-secondary btn-sm" onClick={() => setAttempt((count) => count + 1)}>Tải lại</button>}
        </div>}
        {!loading && !error && !visible.length && <p className="patient-picker-message" role="status">
          {query ? "Không tìm thấy bệnh nhân phù hợp." : schedule
            ? day ? "Không có lịch hẹn trong ngày và khung giờ đã chọn." : "Chọn ngày khám để xem lịch hẹn."
            : "Chưa có bệnh nhân trong danh bạ."}
        </p>}
        {!loading && !error && visible.length > 0 && <fieldset className={`patient-picker-list${schedule ? "" : " directory"}`}>
          <legend className="patient-picker-sr">Chọn một bệnh nhân</legend>
          <div className="patient-picker-row patient-picker-columns" aria-hidden="true">
            <span />{schedule && <><span>STT</span><span>Giờ hẹn</span></>}<span>Bệnh nhân</span><span>Trạng thái</span>
          </div>
          {visible.map((entry) => {
            const rowStatus = schedule ? appointmentStatus(entry) : { label: "Hồ sơ có sẵn", color: "ready" };
            return <label className="patient-picker-row patient-picker-choice" key={entry.id}>
              <input type="radio" name="session-patient" checked={entry.id === pickedId} disabled={selecting}
                onChange={() => { setPickedId(entry.id); setSelectionError(null); }} />
              {schedule && <>
                <strong className="patient-picker-ticket">{entry.queue_number || "—"}</strong>
                <time dateTime={entry.scheduled_at}>{clinicTime.format(new Date(entry.scheduled_at))}</time>
              </>}
              <span className="patient-picker-name">
                <strong>{schedule ? entry.patient_display_name : entry.name}</strong>
                <small>{schedule ? entry.patient_code : entry.id}</small>
                {schedule && entry.patient_id && entry.patient_id !== entry.patient_code && <small>Hồ sơ ClinGuard AI: {entry.patient_id}</small>}
              </span>
              <span className={`patient-picker-status ${rowStatus.color}`}>{rowStatus.label}</span>
            </label>;
          })}
        </fieldset>}

        {selectionError && <p className="patient-picker-error" role="alert">{selectionError}</p>}
        <footer className="patient-picker-selection">
          <div aria-live="polite">
            <strong>{picked ? `${schedule ? picked.patient_display_name : picked.name} · ${schedule ? picked.patient_code : picked.id}` : "Chọn một bệnh nhân để tiếp tục"}</strong>
            {picked && <p>{status?.reason || (schedule
              ? `${formatAppointmentTime(picked.scheduled_at)} · STT ${picked.queue_number || "chưa cấp"}`
              : "Hồ sơ từ danh bạ ClinGuard AI")}</p>}
          </div>
          <button type="submit" className="figma-primary" disabled={!picked || Boolean(status?.reason) || loading || Boolean(error) || selecting}>
            {selecting ? "Đang mở phiên khám…" : "Tiến hành phiên khám"}
          </button>
        </footer>
      </form>
    </section>
  );
}
