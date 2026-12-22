import { useState } from "react";
import { createPatient, extractErrorMessage } from "../api/client.js";
import { uid } from "../utils/text.js";

export default function PatientCreate({ onClose, onCreated }) {
  const [name, setName] = useState("");
  const [dob, setDob] = useState("");
  const [sex, setSex] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    try {
      const id = uid("BN").replace("_", "-").slice(0, 30).toUpperCase();
      await createPatient({ id, name: name.trim(), dob: dob || null, sex: sex || null });
      onCreated(id);
    } catch (err) { setError(extractErrorMessage(err)); }
    finally { setBusy(false); }
  }
  return <div className="clinical-overlay" onClick={onClose}><form className="clinical-dialog patient-create" role="dialog" aria-modal="true"
    aria-label="Thêm bệnh nhân" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
    <header><h2>Bệnh nhân mới</h2><button type="button" className="btn btn-secondary" onClick={onClose}>Đóng</button></header>
    <p className="clinical-meta">Mã bệnh nhân được tạo tự động khi lưu.</p>
    <label>Họ và tên <input className="input" autoFocus required value={name} onChange={(e) => setName(e.target.value)}/></label>
    <label>Ngày sinh <input className="input" type="date" value={dob} onChange={(e) => setDob(e.target.value)}/></label>
    <label>Giới tính <select className="select" value={sex} onChange={(e) => setSex(e.target.value)}>
      <option value="">Chưa ghi nhận</option><option>Nam</option><option>Nữ</option></select></label>
    {error && <p role="alert" className="inline-error">{error}</p>}
    <button type="submit" className="figma-primary" disabled={busy}>{busy ? "Đang lưu…" : "Tạo bệnh nhân"}</button>
  </form></div>;
}
