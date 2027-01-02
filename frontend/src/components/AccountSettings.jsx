import { useEffect, useRef, useState } from "react";
import AccountSettingsIcon from "./AccountSettingsIcon.jsx";
import { demoOrganization, getAccountDisplay } from "../data/accountSettings.js";

const tabs = [
  { id: "profile", name: "Tài khoản", description: "Thông tin cá nhân", icon: "account-active", inactiveIcon: "patients" },
  { id: "security", name: "Bảo mật", description: "Mật khẩu và phiên đăng nhập", icon: "security-active", inactiveIcon: "security-idle" },
  { id: "preferences", name: "Tùy chọn", description: "Hiển thị và thông báo", icon: "settings", inactiveIcon: "preferences-idle" },
];

const notificationOptions = [
  ["recordReminders", "Bệnh án cần xác minh", "Nhắc khi bản nháp bệnh án cần bạn xem xét."],
  ["visitReminders", "Nhắc hoàn tất phiên khám", "Nhắc về các phiên khám chưa hoàn tất."],
  ["productUpdates", "Thông báo cập nhật sản phẩm", "Nhận thông báo về tính năng và cập nhật mới."],
];

const securityInformation = {
  password: { title: "Đổi mật khẩu", message: "Bản demo đăng nhập bằng mã bác sĩ. Việc đổi mật khẩu được thực hiện qua hệ thống xác thực của cơ sở y tế khi hệ thống đó được tích hợp." },
  twoFactor: { title: "Xác thực hai bước", message: "Bản demo chưa kết nối hệ thống xác thực hai bước. Liên hệ quản trị viên cơ sở y tế để kiểm tra các phương thức xác thực được hỗ trợ." },
  otherSessions: { title: "Đăng xuất phiên khác", message: "Bản demo chỉ quản lý phiên trong thẻ trình duyệt này. Bạn có thể kết thúc phiên hiện tại bằng mục Đăng xuất." },
  policy: { title: "Chính sách khóa phiên", message: "Bản demo chưa có thời hạn tự khóa. Hãy đăng xuất khi rời máy. Thời gian tự khóa trong môi trường triển khai do cơ sở y tế quản lý." },
};

function SettingsSection({ title, description, children }) {
  return (
    <section className="account-settings-card">
      <header><h2>{title}</h2><p>{description}</p></header>
      {children}
    </section>
  );
}

function Field({ label, hint, children }) {
  return (
    <label className="account-settings-field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

function FormActions({ dirty, onCancel }) {
  return (
    <div className="account-settings-actions">
      <button type="button" className="account-settings-button" onClick={onCancel} disabled={!dirty}>Hủy thay đổi</button>
      <button type="submit" className="account-settings-button primary" disabled={!dirty}>Lưu thay đổi</button>
    </div>
  );
}

function SecurityAction({ title, description, label, onClick }) {
  return (
    <div className="account-settings-security-action">
      <div><strong>{title}</strong><p>{description}</p></div>
      <button type="button" className="account-settings-button" onClick={onClick}>{label}</button>
    </div>
  );
}

export function AccountSettingsDialog({ title, message, onClose, onConfirm }) {
  const dialogRef = useRef(null);
  const initialFocusRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    dialog.showModal();
    initialFocusRef.current.focus();
    return () => dialog.close();
  }, []);

  return (
    <dialog ref={dialogRef} className="account-settings-dialog" aria-labelledby="account-settings-dialog-title"
      aria-describedby="account-settings-dialog-message" onCancel={(event) => { event.preventDefault(); onClose(); }}
      onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div className="account-settings-dialog-body">
        <header>
          {onConfirm && <span className="account-settings-dialog-icon"><AccountSettingsIcon name="logout" /></span>}
          <h2 id="account-settings-dialog-title">{title}</h2>
          <button type="button" className="account-settings-dialog-close" aria-label="Đóng hộp thoại" onClick={onClose}>
            <AccountSettingsIcon name="close" />
          </button>
        </header>
        <p id="account-settings-dialog-message">{message}</p>
        <div className="account-settings-dialog-actions">
          <button ref={initialFocusRef} type="button" className="account-settings-button" onClick={onClose}>{onConfirm ? "Ở lại" : "Đóng"}</button>
          {onConfirm && <button type="button" className="account-settings-button danger" onClick={onConfirm}>Đăng xuất</button>}
        </div>
      </div>
    </dialog>
  );
}

export default function AccountSettings({ settings, onSave, onRequestLogout }) {
  const [tab, setTab] = useState("profile");
  const [profile, setProfile] = useState(settings.profile);
  const [preferences, setPreferences] = useState(settings.preferences);
  const [notice, setNotice] = useState(null);
  const [securityDetail, setSecurityDetail] = useState(null);
  const identity = getAccountDisplay(settings.profile);
  const profileDirty = Object.keys(profile).some((key) => profile[key] !== settings.profile[key]);
  const preferencesDirty = notificationOptions.some(([key]) => preferences[key] !== settings.preferences[key]);

  function save(event, changes) {
    event.preventDefault();
    try {
      onSave({ ...settings, ...changes });
      setNotice({ text: "Đã lưu thay đổi trên trình duyệt này.", error: false });
      return true;
    } catch {
      setNotice({ text: "Không lưu được thay đổi trên trình duyệt này.", error: true });
      return false;
    }
  }

  function updateProfile(key, value) {
    setNotice(null);
    setProfile((current) => ({ ...current, [key]: value }));
  }

  return (
    <section className="account-settings" aria-labelledby="account-settings-title">
      <header className="account-settings-page-header">
        <p>Quản lý tài khoản</p>
        <h1 id="account-settings-title">Tài khoản &amp; Cài đặt</h1>
        <p>Quản lý hồ sơ cá nhân, bảo mật và tùy chọn làm việc.</p>
      </header>
      <div className="account-settings-layout">
        <nav className="account-settings-nav" aria-label="Tài khoản và cài đặt">
          {tabs.map(({ id, name, description, icon, inactiveIcon }) => (
            <button key={id} type="button" aria-current={tab === id ? "page" : undefined}
              onClick={() => { setTab(id); setNotice(null); }}>
              <AccountSettingsIcon name={tab === id ? icon : inactiveIcon} />
              <span><strong>{name}</strong><small>{description}</small></span>
            </button>
          ))}
          <button type="button" className="account-settings-sign-out" onClick={onRequestLogout}>
            <AccountSettingsIcon name="logout" />Đăng xuất
          </button>
        </nav>
        <div className="account-settings-content">
          {notice && <p className={`account-settings-notice${notice.error ? " error" : ""}`} role={notice.error ? "alert" : "status"}>{notice.text}</p>}
          {tab === "profile" && <>
            <SettingsSection title="Thông tin cá nhân" description="Cập nhật thông tin hiển thị trên tài khoản bác sĩ.">
              <div className="account-settings-identity">
                <span className="account-settings-avatar" aria-hidden="true">{identity.initials}</span>
                <div><strong>{identity.name}</strong><p>{demoOrganization.role} · {demoOrganization.department}</p></div>
              </div>
              <form className="account-settings-form" onSubmit={(event) => {
                const next = { name: profile.name.trim(), title: profile.title.trim(), phone: profile.phone.trim() };
                if (save(event, { profile: next })) setProfile(next);
              }}>
                <div className="account-settings-fields">
                  <Field label="Họ và tên"><input required pattern=".*\S.*" autoComplete="name" maxLength={100}
                    placeholder="Nhập họ và tên"
                    value={profile.name} onChange={(event) => updateProfile("name", event.target.value)} /></Field>
                  <Field label="Học vị / Chức danh"><input maxLength={50}
                    value={profile.title} onChange={(event) => updateProfile("title", event.target.value)} /></Field>
                  <Field label="Email công việc" hint="Liên hệ quản trị viên để đổi email.">
                    <input value="Chưa cập nhật" readOnly />
                  </Field>
                  <Field label="Số điện thoại"><input type="tel" autoComplete="tel" maxLength={32} placeholder="Chưa cập nhật"
                    value={profile.phone} onChange={(event) => updateProfile("phone", event.target.value)} /></Field>
                </div>
                <FormActions dirty={profileDirty} onCancel={() => { setProfile(settings.profile); setNotice(null); }} />
              </form>
            </SettingsSection>
            <SettingsSection title="Đơn vị công tác" description="Thông tin do cơ sở y tế quản lý.">
              <div className="account-settings-fields">
                <Field label="Cơ sở y tế"><input value={demoOrganization.facility} readOnly /></Field>
                <Field label="Khoa / Phòng"><input value={demoOrganization.department} readOnly /></Field>
                <Field label="Vai trò"><input value={demoOrganization.role} readOnly /></Field>
                <Field label="Trạng thái tài khoản"><input value="Đang hoạt động" readOnly /></Field>
              </div>
              <p className="account-settings-note">Cần thay đổi vai trò hoặc đơn vị công tác? Liên hệ quản trị viên cơ sở y tế.</p>
            </SettingsSection>
          </>}
          {tab === "security" && <>
            <SettingsSection title="Mật khẩu và xác thực" description="Quản lý cách bạn đăng nhập vào ClinGuard AI.">
              <SecurityAction title="Mật khẩu" description="Thay đổi mật khẩu tài khoản." label="Đổi mật khẩu" onClick={() => setSecurityDetail("password")} />
              <SecurityAction title="Xác thực hai bước" description="Thiết lập lớp xác thực bổ sung cho tài khoản." label="Thiết lập" onClick={() => setSecurityDetail("twoFactor")} />
            </SettingsSection>
            <SettingsSection title="Phiên đăng nhập" description="Xem và quản lý các thiết bị đang sử dụng tài khoản.">
              <div className="account-settings-current-session">
                <AccountSettingsIcon name="device" />
                <div><strong>Trình duyệt web</strong><p>Thiết bị hiện tại · Đang hoạt động</p></div>
                <span>Phiên hiện tại</span>
              </div>
              <SecurityAction title="Các phiên khác" description="Kết thúc phiên trên thiết bị khác khi cần."
                label="Đăng xuất phiên khác" onClick={() => setSecurityDetail("otherSessions")} />
            </SettingsSection>
            <SettingsSection title="Quyền riêng tư" description="Bảo vệ thông tin tài khoản và dữ liệu bệnh nhân.">
              <SecurityAction title="Khóa phiên làm việc" description="Thời gian tự khóa do chính sách cơ sở y tế quản lý."
                label="Xem chính sách" onClick={() => setSecurityDetail("policy")} />
              <p className="account-settings-note">Quyền truy cập hồ sơ bệnh nhân do cơ sở y tế quản lý.</p>
            </SettingsSection>
          </>}
          {tab === "preferences" && (
            <form className="account-settings-content" onSubmit={(event) => save(event, { preferences })}>
              <SettingsSection title="Tùy chọn giao diện" description="Cá nhân hóa không gian làm việc.">
                <div className="account-settings-fields">
                  <Field label="Ngôn ngữ"><select defaultValue="vi"><option value="vi">Tiếng Việt</option></select></Field>
                  <Field label="Giao diện"><select defaultValue="light"><option value="light">Sáng</option></select></Field>
                </div>
              </SettingsSection>
              <SettingsSection title="Thông báo" description="Chọn các thông báo hỗ trợ công việc hàng ngày.">
                {notificationOptions.map(([key, label, description]) => (
                  <label className="account-settings-toggle" key={key}>
                    <span><strong>{label}</strong><small>{description}</small></span>
                    <input type="checkbox" role="switch" aria-label={label} checked={preferences[key]} onChange={(event) => {
                      const checked = event.target.checked;
                      setNotice(null);
                      setPreferences((current) => ({ ...current, [key]: checked }));
                    }} />
                  </label>
                ))}
              </SettingsSection>
              <SettingsSection title="Cảnh báo lâm sàng" description="Các cảnh báo an toàn không thể tắt từ tùy chọn cá nhân.">
                <div className="account-settings-safety"><AccountSettingsIcon name="safety" />
                  Lá chắn an toàn luôn được hiển thị trong quy trình kê đơn theo chính sách của cơ sở y tế.
                </div>
                <FormActions dirty={preferencesDirty} onCancel={() => { setPreferences(settings.preferences); setNotice(null); }} />
              </SettingsSection>
            </form>
          )}
        </div>
      </div>
      {securityDetail && <AccountSettingsDialog {...securityInformation[securityDetail]} onClose={() => setSecurityDetail(null)} />}
    </section>
  );
}
