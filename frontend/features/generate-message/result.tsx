import type { GenerateResponse } from "@/lib/generate-api";

function ListSection({ title, items, empty = "None identified" }: { title: string; items: string[]; empty?: string }) {
  return <section><h3>{title}</h3>{items.length ? <ul>{items.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul> : <p className="muted">{empty}</p>}</section>;
}

export function GenerationResult({ result, channel, copied, onCopy }: { result: GenerateResponse; channel: "email" | "chat"; copied: boolean; onCopy: () => void }) {
  const readiness = [
    ["Clear action", result.ready_to_send.has_clear_action],
    ["Boundaries preserved", result.ready_to_send.boundaries_preserved],
    ["Required points included", result.ready_to_send.must_include_satisfied],
    ["Forbidden statements excluded", result.ready_to_send.must_not_say_satisfied],
    ["No unsupported facts", !result.ready_to_send.unsupported_facts_detected],
    ["No unsupported commitments", !result.ready_to_send.unsupported_commitments_detected],
  ] as const;
  const readyToSend = readiness.every(([, passed]) => passed);
  const preservationIndicators = [
    ["Meaning preserved", result.transformation.preserved_points.length > 0],
    ["Boundaries preserved", result.ready_to_send.boundaries_preserved],
    ["Aggressive wording reduced", result.transformation.removed_elements.length > 0 || result.analysis.risk_flags.length === 0],
  ] as const;
  return (
    <article className="result-card" aria-labelledby="draft-title">
      <div className="result-heading"><div><p className="eyebrow">Draft ready for review</p><h2 id="draft-title">Review before using</h2><p className={readyToSend ? "result-status" : "result-status result-needs-review"} role="status"><span aria-hidden="true">{readyToSend ? "✓" : "!"}</span> {readyToSend ? "Ready to send" : "Needs review"}</p></div><div className="copy-actions"><button className="secondary-button" type="button" onClick={onCopy} aria-describedby="copy-feedback">{copied ? "Copied" : "Copy draft"}</button><span className="copy-feedback" id="copy-feedback" aria-live="polite">{copied ? "Draft copied to clipboard." : ""}</span></div></div>
      <section className="draft-box" aria-label="Generated message draft">
        {channel === "email" && result.draft.subject && <div className="subject"><span>Subject</span><strong>{result.draft.subject}</strong></div>}
        <p>{result.draft.body}</p>
      </section>
      <section className="preservation-indicators" aria-label="Preservation indicators"><h3>What we kept on track</h3><ul>{preservationIndicators.map(([label, passed]) => <li className={passed ? "check-pass" : "check-review"} key={label}><span aria-hidden="true">{passed ? "✓" : "!"}</span>{label}</li>)}</ul></section>
      {!readyToSend && <section className="readiness" aria-label="Items to review"><h3>Items to review</h3><ul>{readiness.filter(([, passed]) => !passed).map(([label]) => <li className="check-review" key={label}><span aria-hidden="true">!</span><span>{label}</span></li>)}</ul></section>}
      {result.warnings.length > 0 && <section className="warnings-block" aria-labelledby="warnings-title"><h3 id="warnings-title">Warnings</h3><ul>{result.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}</ul></section>}
      <section className="transformation-block" aria-labelledby="transformation-title"><div><p className="eyebrow">Transformation summary</p><h3 id="transformation-title">What stayed and what changed</h3></div><div className="transformation-grid"><ListSection title="Preserved points" items={result.transformation.preserved_points} /><ListSection title="Removed risky elements" items={result.transformation.removed_elements} /></div></section>
      <div className="analysis-grid">
        <ListSection title="Detected emotions" items={result.analysis.emotions} />
        <section><h3>Original intent</h3><p>{result.analysis.original_intent}</p></section>
        <ListSection title="Preserved facts" items={result.analysis.facts} />
        <ListSection title="Requested actions" items={result.analysis.requested_actions} />
        <ListSection title="Boundaries" items={result.analysis.boundaries} />
        <ListSection title="Risk flags" items={result.analysis.risk_flags} />
      </div>
    </article>
  );
}
