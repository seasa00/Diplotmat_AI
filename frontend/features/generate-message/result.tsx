import type { GenerateResponse } from "@/lib/generate-api";

function ListSection({ title, items, empty = "None identified" }: { title: string; items: string[]; empty?: string }) {
  return <section><h3>{title}</h3>{items.length ? <ul>{items.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul> : <p className="muted">{empty}</p>}</section>;
}

export function GenerationResult({ result, copied, onCopy }: { result: GenerateResponse; copied: boolean; onCopy: () => void }) {
  return (
    <article className="result-card" aria-live="polite">
      <div className="result-heading"><div><p className="eyebrow">Your draft</p><h2>Review before using</h2></div><button className="secondary-button" type="button" onClick={onCopy}>{copied ? "Copied" : "Copy draft"}</button></div>
      <div className="draft-box">
        {result.draft.subject && <div className="subject"><span>Subject</span><strong>{result.draft.subject}</strong></div>}
        <p>{result.draft.body}</p>
      </div>
      <div className="analysis-grid">
        <ListSection title="Detected emotions" items={result.analysis.emotions} />
        <section><h3>Original intent</h3><p>{result.analysis.original_intent}</p></section>
        <ListSection title="Preserved facts" items={result.analysis.facts} />
        <ListSection title="Requested actions" items={result.analysis.requested_actions} />
        <ListSection title="Boundaries" items={result.analysis.boundaries} />
        <ListSection title="Risk flags" items={result.analysis.risk_flags} />
        <ListSection title="Preserved points" items={result.transformation.preserved_points} />
        <ListSection title="Removed risky elements" items={result.transformation.removed_elements} />
        <ListSection title="Warnings" items={result.warnings} empty="No warnings" />
      </div>
    </article>
  );
}
