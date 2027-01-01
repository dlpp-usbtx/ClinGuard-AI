import { useEffect, useRef } from "react";

export default function VisitCompletionDialog({
  patient,
  recordSaved,
  prescriptionSaved,
  hasPrescriptionDraft,
  hasIncompleteOrders,
  onClose,
  onReturnToSave,
  onComplete,
}) {
  const dialogRef = useRef(null);
  const primaryRef = useRef(null);
  const stayRef = useRef(null);
  const missingPrescription = hasPrescriptionDraft && !prescriptionSaved;
  const missing = [...(!recordSaved ? ["bệnh án"] : []), ...(missingPrescription ? ["đơn thuốc"] : [])];
  const needsSaving = missing.length > 0;
  const title = needsSaving ? `Cần lưu ${missing.join(" và ")}` : "Hoàn tất phiên khám?";
  let message = "Phiên khám sẽ kết thúc và bạn sẽ trở về Tổng quan.";
  if (needsSaving) {
    message = `Quay lại lưu ${missing.join(" và ")} trước khi hoàn tất phiên khám.`;
    if (hasIncompleteOrders) message += " Hãy bổ sung hoặc xóa các dòng thuốc chưa đủ thông tin.";
  }

  useEffect(() => {
    const dialog = dialogRef.current;
    dialog.showModal();
    (stayRef.current || primaryRef.current)?.focus();
    return () => dialog.close();
  }, []);

  return (
    <dialog className="visit-completion-dialog" ref={dialogRef} aria-labelledby="visit-completion-title"
      aria-describedby="visit-completion-description" onCancel={(event) => { event.preventDefault(); onClose(); }}
      onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div className="visit-completion-body">
        <header className="visit-completion-header">
          <span className={`visit-completion-icon${needsSaving ? " warning" : ""}`} aria-hidden="true">{needsSaving ? "!" : "✓"}</span>
          <div>
            <h2 id="visit-completion-title">{title}</h2>
            <p id="visit-completion-description">{message}</p>
          </div>
          <button type="button" className="visit-completion-close" aria-label="Đóng thông báo" onClick={onClose}>×</button>
        </header>

        <div className="visit-completion-patient">
          <strong>{patient?.name || "Chưa chọn bệnh nhân"}</strong>
          {patient && <small>{patient.id}</small>}
        </div>

        <dl className="visit-completion-statuses">
          <div>
            <dt>Bệnh án</dt>
            <dd><span className={`workspace-badge${recordSaved ? "" : " warning"}`}>{recordSaved ? "Đã lưu" : "Chưa lưu"}</span></dd>
          </div>
          <div>
            <dt>Đơn thuốc</dt>
            <dd>
              {missingPrescription ? <span className="workspace-badge warning">Chưa lưu</span> :
                prescriptionSaved ? <span className="workspace-badge">Đã lưu</span> :
                  <span className="visit-completion-neutral">Không kê đơn</span>}
            </dd>
          </div>
        </dl>

        <footer className="visit-completion-actions">
          {!needsSaving && <button ref={stayRef} type="button" className="btn btn-secondary" onClick={onClose}>Ở lại phiên khám</button>}
          <button ref={primaryRef} type="button" className="figma-primary"
            onClick={needsSaving ? () => onReturnToSave(recordSaved ? 3 : 2) : onComplete}>
            {needsSaving ? `Quay lại lưu ${recordSaved ? "đơn thuốc" : "bệnh án"}` : "Hoàn tất và về tổng quan"}
          </button>
        </footer>
      </div>
    </dialog>
  );
}
