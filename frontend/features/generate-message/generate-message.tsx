"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { Field, Select, TextArea, TextInput } from "@/components/form-controls";
import { GenerateApiError, generateMessage, scenarios, type GenerateResponse } from "@/lib/generate-api";
import { GenerationResult } from "./result";
import { generateSchema, type GenerateFormValues } from "./schema";

const labels: Record<string, string> = { email: "อีเมล", chat: "แชต", soft: "นุ่มนวล", balanced: "พอดี", firm: "ชัดเจน", client: "ลูกค้า", manager: "หัวหน้า", coworker: "เพื่อนร่วมงาน", employee: "ลูกทีม", instructor: "ผู้สอน", vendor: "ผู้ให้บริการ", other: "อื่น ๆ", th: "ไทย", en: "อังกฤษ", general: "ทั่วไป", unclear_requirements: "โจทย์ไม่ชัดเจน", decline_extra_work: "ปฏิเสธงานเพิ่ม", late_payment: "ทวงเงินล่าช้า", deadline_conflict: "กำหนดส่งขัดแย้ง", repeated_revisions: "แก้งานหลายรอบ", complaint_response: "ตอบข้อร้องเรียน", escalation: "ยกระดับปัญหา" };
const points = (value: string) => value.split("\n").map(item => item.trim()).filter(Boolean);

const examples = [
  { label: "งานด่วนวันศุกร์", scenario: "deadline_conflict", received: "ขอไฟล์สรุปฉบับสมบูรณ์ภายในเย็นวันนี้นะ พอดีเพิ่งได้ข้อมูลมา", response: "เพิ่งส่งข้อมูลมาเมื่อกี้ แล้วจะให้ทำให้เสร็จวันนี้ได้ยังไง งานอื่นก็มีเหมือนกัน" },
  { label: "แก้งานรอบที่ 8", scenario: "repeated_revisions", received: "ขอปรับอีกนิดเดียว รอบนี้น่าจะรอบสุดท้ายแล้ว", response: "แก้มา 8 รอบแล้วนะครับ ขอรวบรวม requirement ให้ครบก่อน แล้วค่อยเริ่มรอบถัดไป" },
  { label: "งานนี้ไม่ใช่งานผม", scenario: "decline_extra_work", received: "ช่วยรับส่วนนี้ไปดูต่อด้วยได้ไหม ทีมยังไม่มีคนทำ", response: "งานนี้อยู่นอกขอบเขตที่ผมรับผิดชอบ ตอนนี้รับเพิ่มไม่ได้ครับ" },
  { label: "เปลี่ยน Requirement อีกแล้ว", scenario: "unclear_requirements", received: "เปลี่ยนแนวจากที่คุยกันนิดหน่อย ขอเริ่มทำตามรายละเอียดใหม่นี้เลย", response: "รายละเอียดเปลี่ยนจากที่ตกลงกัน ขอให้ยืนยัน requirement ฉบับล่าสุดและผลกระทบกับงานก่อนเริ่มต่อ" },
  { label: "ทักงานนอกเวลา", scenario: "general", received: "เห็นข้อความแล้วช่วยเช็กให้หน่อยได้ไหม ตอนนี้เลยก็ได้", response: "ตอนนี้อยู่นอกเวลางาน จะกลับมาตรวจให้ในเวลาทำงานถัดไปครับ" },
  { label: "ทวงเงินที่ยังไม่ได้", scenario: "late_payment", received: "เรื่อง invoice เดี๋ยวขอเช็กกับบัญชีก่อนนะ", response: "ยังไม่ได้รับชำระเงินตาม invoice รบกวนแจ้งสถานะและวันที่จะชำระให้ชัดเจนก่อนเริ่มแก้งานเพิ่ม" },
] as const;

export function GenerateMessage() {
  const [result, setResult] = useState<GenerateResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [pendingExample, setPendingExample] = useState<(typeof examples)[number] | null>(null);
  const { register, handleSubmit, control, setValue, setError, clearErrors, formState: { errors, isSubmitting, isDirty } } = useForm<GenerateFormValues>({
    resolver: zodResolver(generateSchema),
    defaultValues: { received_message: "", raw_response: "", scenario: "general", must_include: "", must_not_say: "", channel: "email", tone: "balanced", goal: "", recipient: "client", language: "th" },
  });
  const rawResponse = useWatch({ control, name: "raw_response", defaultValue: "" });
  const receivedMessage = useWatch({ control, name: "received_message", defaultValue: "" });
  const channel = useWatch({ control, name: "channel", defaultValue: "email" });
  const messageLength = rawResponse.length;
  const canSubmit = rawResponse.trim().length > 0;

  const applyExample = (example: (typeof examples)[number]) => {
    setValue("received_message", example.received, { shouldDirty: true, shouldValidate: true });
    setValue("raw_response", example.response, { shouldDirty: true, shouldValidate: true });
    setValue("scenario", example.scenario, { shouldDirty: true });
    setPendingExample(null);
    setApiError(null);
    setResult(null);
  };

  const onSubmit = handleSubmit(async (values) => {
    setApiError(null);
    setResult(null);
    clearErrors("must_include");
    setCopied(false);
    try {
      setResult(await generateMessage({ ...values, received_message: values.received_message || undefined, must_include: points(values.must_include), must_not_say: points(values.must_not_say) }));
    } catch (error) {
      if (error instanceof GenerateApiError && error.field === "must_include") {
        setError("must_include", { type: "server", message: error.message });
        setAdvancedOpen(true);
        return;
      }
      setApiError(error instanceof Error ? error.message : "วันนี้แม้แต่ AI ก็รับมือกับงานไม่ไหว ลองอีกครั้งนะ");
    }
  });

  const copyDraft = async () => {
    if (!result) return;
    const draft = channel === "email" && result.draft.subject ? `Subject: ${result.draft.subject}\n\n${result.draft.body}` : result.draft.body;
    try { await navigator.clipboard.writeText(draft); setCopied(true); window.setTimeout(() => setCopied(false), 2500); }
    catch { setApiError("คัดลอกไม่สำเร็จ กรุณาเลือกข้อความแล้วคัดลอกด้วยตนเอง"); }
  };

  return (
    <div className="app-content">
      <section className="hero" aria-labelledby="hero-title">
        <p className="hero-kicker">เครื่องมือเอาตัวรอดในออฟฟิศ</p>
        <h1 id="hero-title">พิมพ์อย่างที่คิด<br />ส่งอย่างมืออาชีพ</h1>
        <p>เพราะบางประโยคควรอยู่ในใจ<br className="desktop-break" /> ไม่ใช่ในกรุ๊ปบริษัท</p>
      </section>

      <section className="composer" aria-label="แปลงข้อความ">
        <div className="examples-heading"><span>สถานการณ์คุ้น ๆ</span><span>ลองตัวอย่าง</span></div>
        <div className="example-chips" aria-label="ตัวอย่างข้อความ">
          {examples.map(example => <button className="example-chip" type="button" key={example.label} onClick={() => {
            if (isDirty || rawResponse.trim() || receivedMessage.trim()) setPendingExample(example);
            else applyExample(example);
          }}>{example.label}</button>)}
        </div>
        {pendingExample && <div className="example-confirm" role="group" aria-label="ยืนยันการแทนที่ข้อความ">
          <span>แทนที่ข้อความที่พิมพ์ไว้ด้วย “{pendingExample.label}” หรือไม่?</span>
          <button type="button" onClick={() => applyExample(pendingExample)}>แทนที่ข้อความ</button>
          <button type="button" onClick={() => setPendingExample(null)}>เขียนต่อ</button>
        </div>}

        <form className="message-form" onSubmit={onSubmit} noValidate aria-busy={isSubmitting}>
          <Field id="received_message" label="เขาพูดอะไรมา?" hint="ไม่บังคับ">
            <TextArea id="received_message" rows={2} placeholder="พี่ขอแก้อีกนิดเดียว ส่งภายในวันนี้นะ" aria-invalid={!!errors.received_message} aria-describedby="received_message-hint" {...register("received_message")} />
          </Field>
          <Field id="raw_response" label="สิ่งที่อยากตอบจริง ๆ" required error={errors.raw_response?.message} hint={<span className={messageLength > 5000 ? "count-over" : "field-hint"}>ไม่ต้องเกรงใจ ช่องนี้ไม่ใช่กรุ๊ปบริษัท <span className="character-count">{messageLength.toLocaleString()} / 5,000</span></span>}>
            <TextArea id="raw_response" rows={5} placeholder="แก้รอบที่ 8 แล้วนะพี่ วันนี้ทำไม่ทันแล้วครับ" aria-invalid={!!errors.raw_response} aria-describedby="raw_response-hint" {...register("raw_response")} />
          </Field>

          <div className="settings-row">
            <fieldset className="segmented-field"><legend>จะส่งทางไหน?</legend><div className="segmented-control">
              {([ ["chat", "แชต"], ["email", "อีเมล"] ] as const).map(([value, label]) => <label className="segment" key={value}><input type="radio" value={value} {...register("channel")} /><span>{label}</span></label>)}
            </div></fieldset>
            <fieldset className="segmented-field style-field"><legend>ระดับความเกรงใจ</legend><div className="segmented-control">
              {([ ["soft", "นุ่มนวล"], ["balanced", "พอดี"], ["firm", "ชัดเจน"] ] as const).map(([value, label]) => <label className="segment" key={value}><input type="radio" value={value} {...register("tone")} /><span>{label}</span></label>)}
            </div></fieldset>
          </div>

          <details className="refinements" open={advancedOpen} onToggle={(event) => setAdvancedOpen(event.currentTarget.open)}>
            <summary><span>ตั้งค่าเพิ่มเติม</span><small>ปรับรายละเอียดให้ตรงสถานการณ์</small></summary>
            <div className="refinements-body">
              <div className="advanced-grid">
                <Field id="scenario" label="สถานการณ์" error={errors.scenario?.message}><Select id="scenario" {...register("scenario")}>{scenarios.map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
                <Field id="recipient" label="ผู้รับ" error={errors.recipient?.message}><Select id="recipient" {...register("recipient")}>{["client", "manager", "coworker", "employee", "instructor", "vendor", "other"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
                <Field id="language" label="ภาษา" error={errors.language?.message}><Select id="language" {...register("language")}>{["en", "th"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
              </div>
              <Field id="goal" label="อยากให้เขาทำอะไรต่อ?" error={errors.goal?.message} hint="ไม่บังคับ"><TextInput id="goal" placeholder="เช่น ยืนยันขอบเขตงานและสถานะการชำระเงิน" aria-invalid={!!errors.goal} aria-describedby="goal-hint" {...register("goal")} /></Field>
              <div className="guidance-callout" role="note"><strong>ยึดตามสิ่งที่คุณเขียนไว้</strong><span>จุดที่ต้องคงไว้ควรอยู่ในข้อความตอบของคุณแล้ว ใส่หนึ่งข้อต่อบรรทัด</span></div>
              <div className="advanced-grid refinement-grid">
                <Field id="must_include" label="ต้องมี" error={errors.must_include?.message} hint="ประเด็นที่ต้องเก็บไว้"><TextArea id="must_include" rows={3} placeholder="ยืนยันสถานะการชำระเงิน" aria-invalid={!!errors.must_include} aria-describedby="must_include-hint" {...register("must_include")} /></Field>
                <Field id="must_not_say" label="ห้ามพูดว่า" error={errors.must_not_say?.message} hint="ข้อความที่ควรตัดออก"><TextArea id="must_not_say" rows={3} placeholder="ฉันรับผิดชอบเอง" aria-invalid={!!errors.must_not_say} aria-describedby="must_not_say-hint" {...register("must_not_say")} /></Field>
              </div>
            </div>
          </details>
          {apiError && <div className="error-banner" role="alert"><strong>ข้อความยังไม่พร้อมแปลง</strong><span>{apiError}</span></div>}
          <button className="primary-button" type="submit" disabled={isSubmitting || !canSubmit} aria-describedby="submit-status">{isSubmitting ? "กำลังแปลงความหัวร้อนเป็นความมืออาชีพ..." : "แปลเป็นภาษาองค์กร"}</button>
          <p className="submit-note" id="submit-status" aria-live="polite">{isSubmitting ? "กำลังจัดข้อความให้อ่านง่ายขึ้น รอสักครู่นะ" : canSubmit ? "ร่างนี้จะไม่ถูกส่งแทนคุณ" : "เริ่มจากพิมพ์สิ่งที่อยากตอบได้เลย"}</p>
        </form>
      </section>

      {result && <GenerationResult result={result} channel={channel} copied={copied} onCopy={copyDraft} />}
    </div>
  );
}
