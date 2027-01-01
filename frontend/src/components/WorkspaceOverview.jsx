import WorkspaceIcon from "./WorkspaceIcon.jsx";

const day = (value) => {
  const date = new Date(value);
  return value && !Number.isNaN(date.getTime()) ? date.toLocaleDateString("vi-VN") : "—";
};
const level = { CRITICAL: "Cấp 3 · Nghiêm trọng", WARNING: "Cấp 2 · Trung bình", INFO: "Cấp 1 · Thông tin" };

export default function WorkspaceOverview({
  patients, records, prescriptions, auditEntries, loading, error, onNavigate, onDetail,
  recordReminders, unfinishedVisit, onResumeVisit, updateVersion, onDismissUpdate,
}) {
  const names = new Map(patients.map((patient) => [patient.id, patient.name]));
  const today = new Date().toLocaleDateString("vi-VN");
  const recent = [...records].sort((a, b) => (Date.parse(b.created_at) || 0) - (Date.parse(a.created_at) || 0)).slice(0, 5);
  const alerts = prescriptions.flatMap((rx) => (rx.data?.safety?.alerts || []).map((alert) => ({ ...alert, rx }))).slice(0, 4);
  const pendingRecords = records.filter((r) => ["Nháp", "Cần duyệt", "Chờ xác minh"].includes(r.status)).length;
  const showRecordReminder = !loading && recordReminders && pendingRecords > 0;
  const metrics = [
    ["Phiên khám hôm nay", records.filter((r) => day(r.created_at) === today).length, "activity", "Bệnh án được lưu hôm nay"],
    ["Đơn thuốc đã kiểm tra", prescriptions.filter((r) => Array.isArray(r.data?.safety?.alerts)).length, "audit", "Có kết quả rà soát"],
    ["Cảnh báo đã ghi nhận", prescriptions.reduce((n, r) => n + (r.data?.safety?.alerts?.length || 0), 0), "audit", "Trong các đơn đã lưu"],
    ["Bệnh án chờ xác minh", pendingRecords, "records", "Cần bác sĩ xem xét"],
  ];
  return <section className="workspace-overview">
    <div className="workspace-page-header">
      <div><div className="workspace-breadcrumb">Tổng quan</div><h1>Tổng quan hoạt động khám</h1>
        <p>Hạ tầng Offline LAN nội bộ · Khoa Khám bệnh · {today}</p></div>
      <div className="workspace-header-actions">
        <button type="button" className="btn btn-secondary" onClick={() => onNavigate("audit")}><WorkspaceIcon name="audit"/> Nhật ký kiểm toán ({auditEntries.length})</button>
        <button type="button" className="figma-primary" onClick={() => onNavigate("session")}><WorkspaceIcon name="plus"/> Phiên khám mới</button>
      </div>
    </div>
    {error && <div className="app-banner banner-danger" role="alert">{error}</div>}
    {(showRecordReminder || unfinishedVisit || updateVersion) && (
      <section className="account-settings-reminders" aria-label="Thông báo công việc">
        {showRecordReminder && <div className="account-settings-notice">
          <span>Có {pendingRecords} bệnh án cần xác minh.</span>
          <button type="button" className="workspace-text-link" onClick={() => onNavigate("records")}>Xem bệnh án</button>
        </div>}
        {unfinishedVisit && <div className="account-settings-notice">
          <span>Bạn có một phiên khám chưa hoàn tất.</span>
          <button type="button" className="workspace-text-link" onClick={onResumeVisit}>Tiếp tục phiên khám</button>
        </div>}
        {updateVersion && <div className="account-settings-notice">
          <span>ClinGuard AI đã cập nhật lên phiên bản {updateVersion}.</span>
          <button type="button" className="workspace-text-link" onClick={onDismissUpdate}>Đã xem</button>
        </div>}
      </section>
    )}
    <div className="workspace-metrics">{metrics.map(([label, count, icon, caption]) =>
      <div className="workspace-metric" key={label}><div className="workspace-metric-top"><span>{label}</span>
        <span className="workspace-icon-tile"><WorkspaceIcon name={icon}/></span></div>
        <strong>{loading ? "—" : count}</strong><small>{caption}</small></div>)}</div>
    <div className="workspace-dashboard-grid">
      <div className="workspace-card"><div className="workspace-card-header"><div><h2>Phiên khám gần đây</h2><p>5 bệnh án mới nhất trong hệ thống</p></div>
        <button className="workspace-text-link" type="button" onClick={() => onNavigate("records")}>Xem tất cả →</button></div>
        <div className="workspace-table-wrap"><table><thead><tr><th>Bệnh nhân</th><th>Mẫu Bộ Y tế</th><th>Thời gian</th><th>Trạng thái</th></tr></thead>
          <tbody>{recent.map((record) => <tr key={record.id} className="clickable-row" tabIndex={0}
            onClick={() => onDetail("record", record)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onDetail("record", record); } }}>
            <td><b>{names.get(record.patient_id) || record.patient_id}</b><small>{record.patient_id}</small></td>
            <td><span className="template-pill">{record.template_id}</span></td><td>{day(record.created_at)}</td>
            <td><span className="workspace-badge">{record.status}</span></td></tr>)}</tbody></table></div>
        {!recent.length && !loading && <div className="empty-state">Chưa có bệnh án được lưu.</div>}
      </div>
      <div className="workspace-card"><div className="workspace-card-header"><div><h2><WorkspaceIcon name="audit"/> Cảnh báo an toàn gần đây</h2><p>Phân tầng 3 cấp độ</p></div></div>
        <div className="workspace-activity-list">{alerts.map((alert, index) => <button type="button" className="workspace-alert" key={alert.rx.id + index} onClick={() => onDetail("rx", alert.rx)}>
          <span className="alert-heading"><b>{alert.rule_type?.replaceAll("_", " ") || "Cảnh báo"}</b>
            <span className={`workspace-badge ${alert.severity === "CRITICAL" ? "danger" : alert.severity === "WARNING" ? "warning" : ""}`}>{level[alert.severity] || alert.severity}</span></span>
          <span>{(alert.drug_involved || []).join(", ")} · {names.get(alert.rx.patient_id) || alert.rx.patient_id}</span>
          <small>{alert.message}</small></button>)}</div>
        {!alerts.length && <div className="empty-state">Chưa có cảnh báo trong các đơn đã lưu.</div>}
      </div>
    </div>
  </section>;
}
