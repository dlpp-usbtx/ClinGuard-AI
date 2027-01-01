import BrandMark from "./BrandMark.jsx";
import WorkspaceIcon from "./WorkspaceIcon.jsx";

const waveformHeights = [7, 12, 6, 18, 9, 20, 28, 13, 5, 24, 36, 21, 12, 30, 15, 7, 18, 11, 6, 14, 9, 5, 8];

export default function LoginBrandPanel() {
  return (
    <section className="figma-login-left" aria-labelledby="login-headline">
      <div className="login-intro">
        <div className="figma-brand login-brand">
          <BrandMark />
          <div><strong>ClinGuard AI</strong><span>Trợ lý lâm sàng</span></div>
        </div>

        <div className="login-hero">
          <h1 id="login-headline">Ghi chép thông minh,<br />Kê đơn an toàn.</h1>
          <p>Tập trung vào người bệnh, giảm thời gian ghi chép.</p>
        </div>
      </div>

      <ol className="login-workflow" aria-label="Quy trình hỗ trợ lâm sàng">
        <li className="login-workflow-card">
          <div className="login-workflow-heading"><WorkspaceIcon name="session" size={27} /><strong>Hội thoại</strong></div>
          <div className="login-waveform" aria-hidden="true">
            {waveformHeights.map((height, index) => <span key={index} style={{ height }} />)}
          </div>
          <span className="login-workflow-arrow" aria-hidden="true"><WorkspaceIcon name="arrowRight" size={22} /></span>
        </li>
        <li className="login-workflow-card">
          <div className="login-workflow-heading"><WorkspaceIcon name="records" size={27} /><strong>Bệnh án AI</strong></div>
          <div className="login-record-lines" aria-hidden="true"><span /><span /><span /></div>
          <span className="login-workflow-arrow" aria-hidden="true"><WorkspaceIcon name="arrowRight" size={22} /></span>
        </li>
        <li className="login-workflow-card">
          <div className="login-workflow-heading"><WorkspaceIcon name="shield" size={27} /><strong>Lá chắn an toàn</strong></div>
          <div className="login-safety-checks" aria-hidden="true">
            <div><WorkspaceIcon name="checkCircle" size={14} /><span /></div>
            <div><WorkspaceIcon name="checkCircle" size={14} /><span /></div>
          </div>
        </li>
      </ol>
      <p className="login-accountability">Bác sĩ luôn xác minh trước khi lưu bệnh án và kê đơn.</p>
    </section>
  );
}
