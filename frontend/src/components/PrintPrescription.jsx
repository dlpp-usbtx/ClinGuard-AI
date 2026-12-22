import { createPortal } from "react-dom";

export default function PrintPrescription({ document }) {
  if (!document) return null;
  const { patient, record, orders, doctor } = document;
  const data = record?.data || record || {};
  const value = (field) => field?.value || "—";
  return createPortal(<article className="print-prescription">
    <header><p>ClinGuard AI · Hồ sơ lâm sàng</p><h1>ĐƠN THUỐC</h1><p>{new Date().toLocaleDateString("vi-VN")}</p></header>
    <section><h2>Thông tin bệnh nhân</h2><p>Họ tên · {patient?.name || "—"}</p><p>Mã · {patient?.id || "—"}　 Ngày sinh · {patient?.dob || "—"}　 Giới tính · {patient?.sex || "—"}</p>
      <p>Dị ứng · {(patient?.allergies || []).join(", ") || "Chưa ghi nhận"}</p></section>
    <section><h2>Bệnh án</h2><p>Mã · {record?.id || "—"}　 Mẫu · {record?.template_id || data.template_id || "—"}</p>
      <p>Lý do vào viện · {value(data.chief_complaint)}</p><p>Bệnh sử · {value(data.history_of_present_illness)}</p>
      <p>Tiền sử · {(data.past_medical_history || []).map((v) => v.value).join("; ") || "—"}</p>
      <p>Dị ứng ghi nhận · {(data.allergies || []).map((v) => v.value).join("; ") || "—"}</p>
      <p>Khám lâm sàng · {(data.clinical_examination || []).map((v) => v.value).join("; ") || "—"}</p>
      <p>Chẩn đoán · {(data.suggested_icd10 || []).join(", ") || "—"}</p></section>
    <section><h2>Thuốc</h2><table><thead><tr><th>Thuốc</th><th>Hoạt chất</th><th>Liều/ngày</th><th>Lần/ngày</th></tr></thead>
      <tbody>{(orders || []).map((o, i) => <tr key={i}><td>{o.brand_name}</td><td>{o.generic_name}</td><td>{o.dose_mg_per_day} mg</td><td>{o.frequency_per_day}</td></tr>)}</tbody></table></section>
    <footer>Bác sĩ · {doctor || "—"}<p>Ký và ghi rõ họ tên</p></footer>
  </article>, documentBody());
}

function documentBody() { return window.document.body; }
