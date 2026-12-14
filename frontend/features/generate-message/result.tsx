import type { GenerateResponse } from "@/lib/generate-api";

export function GenerationResult({ result, channel, copied, onCopy }: { result: GenerateResponse; channel: "email" | "chat"; copied: boolean; onCopy: () => void }) {
  return (
    <article className="result-card" aria-labelledby="draft-title" aria-live="polite">
      <div className="result-heading">
        <div><p className="result-kicker">ร่างข้อความพร้อมตรวจทาน</p><h2 id="draft-title">เวอร์ชันที่ HR อ่านได้</h2></div>
        <button className="copy-button" type="button" onClick={onCopy} aria-describedby="copy-feedback">{copied ? "คัดลอกแล้ว ✓" : "คัดลอกข้อความ"}</button>
      </div>
      <section className="draft-box" aria-label="ข้อความฉบับร่าง">
        {channel === "email" && result.draft.subject && <div className="subject"><span>เรื่อง</span><strong>{result.draft.subject}</strong></div>}
        <p>{result.draft.body}</p>
      </section>
      <p className="copy-feedback" id="copy-feedback" aria-live="polite">{copied ? "คัดลอกแล้ว อย่าลืมตรวจสอบก่อนส่ง" : "ตรวจสอบก่อนส่ง เพราะ AI ไม่ได้เข้าประชุมแทนคุณ"}</p>
      {result.warnings.length > 0 && <section className="warnings-block" aria-labelledby="warnings-title"><h3 id="warnings-title">โปรดตรวจสอบ</h3><ul>{result.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}</ul></section>}
      {(result.transformation.preserved_points.length > 0 || result.transformation.removed_elements.length > 0) && <details className="result-details">
        <summary>ดูสิ่งที่เก็บไว้และปรับออก</summary>
        <div className="transformation-grid">
          {result.transformation.preserved_points.length > 0 && <section><h3>ประเด็นที่คงไว้</h3><ul>{result.transformation.preserved_points.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul></section>}
          {result.transformation.removed_elements.length > 0 && <section><h3>ถ้อยคำที่ปรับออก</h3><ul>{result.transformation.removed_elements.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul></section>}
        </div>
      </details>}
    </article>
  );
}
