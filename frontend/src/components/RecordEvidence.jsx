export default function RecordEvidence({ entity, onFocus, active }) {
  if (!entity) return null;
  const quote = String(entity.quote || "").trim();
  const verified = entity.verified === true;

  if (!quote) {
    return (
      <div className="evidence evidence-manual">
        <span className="evidence-icon" aria-hidden="true">✎</span>
        <span className="evidence-text">
          <span className="evidence-label">Bác sĩ nhập thủ công — không có trích dẫn hội thoại</span>
        </span>
      </div>
    );
  }

  const className = `evidence ${verified ? "evidence-verified" : "evidence-unverified"}${
    active ? " evidence-active" : ""
  }`;
  const content = (
    <>
      <span className="evidence-icon" aria-hidden="true">{verified ? "✓" : "⚠"}</span>
      <span className="evidence-text">
        <span className="evidence-label">
          {verified ? `Đã đối chiếu hội thoại · ${entity.utterance_id}` : "Chưa đối chiếu được trích dẫn"}
        </span>
        <q className="evidence-quote">{entity.quote}</q>
      </span>
    </>
  );

  if (entity.utterance_id && onFocus) {
    return (
      <button type="button" className={className} onClick={() => onFocus(entity.utterance_id)}>
        {content}
      </button>
    );
  }
  return <div className={className}>{content}</div>;
}
