"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { Field, Select, TextArea, TextInput } from "@/components/form-controls";
import { GenerateApiError, generateMessage, scenarios, type GenerateResponse } from "@/lib/generate-api";
import { GenerationResult } from "./result";
import { generateSchema, type GenerateFormValues } from "./schema";

const labels: Record<string, string> = { email: "Email", chat: "Chat", soft: "Soft", balanced: "Balanced", firm: "Firm", client: "Client", manager: "Manager", coworker: "Coworker", employee: "Employee", instructor: "Instructor", vendor: "Vendor", other: "Other", th: "Thai", en: "English", general: "General", unclear_requirements: "Unclear requirements", decline_extra_work: "Decline extra work", late_payment: "Late payment", deadline_conflict: "Deadline conflict", repeated_revisions: "Repeated revisions", complaint_response: "Complaint response", escalation: "Escalation" };

const points = (value: string) => value.split("\n").map(item => item.trim()).filter(Boolean);

export function GenerateMessage() {
  const [result, setResult] = useState<GenerateResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const { register, handleSubmit, control, setError, clearErrors, formState: { errors, isSubmitting } } = useForm<GenerateFormValues>({
    resolver: zodResolver(generateSchema),
    defaultValues: { received_message: "", raw_response: "", scenario: "general", must_include: "", must_not_say: "", channel: "email", tone: "balanced", goal: "", recipient: "client", language: "en" },
  });
  const rawResponse = useWatch({ control, name: "raw_response", defaultValue: "" });
  const channel = useWatch({ control, name: "channel", defaultValue: "email" });
  const messageLength = rawResponse.length;
  const canSubmit = rawResponse.trim().length > 0;

  const onSubmit = handleSubmit(async (values) => {
    setApiError(null);
    clearErrors("must_include");
    setCopied(false);
    try { setResult(await generateMessage({ ...values, received_message: values.received_message || undefined, must_include: points(values.must_include), must_not_say: points(values.must_not_say) })); }
    catch (error) {
      if (error instanceof GenerateApiError && error.field === "must_include") {
        setError("must_include", { type: "server", message: error.message });
        return;
      }
      setApiError(error instanceof Error ? error.message : "We couldn’t generate your draft. Please try again.");
    }
  });

  const copyDraft = async () => {
    if (!result) return;
    const draft = channel === "email" && result.draft.subject
      ? `Subject: ${result.draft.subject}\n\n${result.draft.body}`
      : result.draft.body;
    try { await navigator.clipboard.writeText(draft); setCopied(true); window.setTimeout(() => setCopied(false), 2000); }
    catch { setApiError("Copy failed. Please select and copy the draft manually."); }
  };

  return (
    <div className="workspace">
      <form className="form-card" onSubmit={onSubmit} noValidate aria-busy={isSubmitting}>
        <div className="form-heading"><p className="eyebrow">Draft workspace</p><h2>Say it clearly, keep it yours.</h2><p className="form-intro">Write the message you mean. We’ll make the delivery more diplomatic without changing your position.</p></div>
        <div className="primary-fields">
          <Field id="received_message" label="Message received" error={errors.received_message?.message} hint="Optional context from the other person; it is not treated as confirmed facts.">
            <TextArea id="received_message" rows={3} placeholder="Paste the message you are responding to…" aria-invalid={!!errors.received_message} aria-describedby="received_message-hint" {...register("received_message")} />
          </Field>
          <Field id="raw_response" label="What you want to say" required error={errors.raw_response?.message} hint={<span className={messageLength > 5000 ? "count-over" : ""}>This is the authoritative message whose meaning and boundaries will be preserved. {messageLength.toLocaleString()} / 5,000</span>}>
            <TextArea id="raw_response" rows={7} placeholder="Write your honest response…" aria-invalid={!!errors.raw_response} aria-describedby="raw_response-hint" {...register("raw_response")} />
          </Field>
          <div className="choice-grid">
            <Field id="channel" label="Channel" error={errors.channel?.message} hint="Choose the format you need."><Select id="channel" aria-describedby="channel-hint" {...register("channel")}>{["email", "chat"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
            <Field id="tone" label="Delivery style" error={errors.tone?.message} hint="Changes how gently the message is expressed, not what it means."><Select id="tone" aria-describedby="tone-hint" {...register("tone")}>{["soft", "balanced", "firm"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
          </div>
        </div>
        <details className="refinements" open={advancedOpen} onToggle={(event) => setAdvancedOpen(event.currentTarget.open)}>
          <summary><span>Advanced options</span><small>Precise controls when you need them</small></summary>
          <div className="refinements-body">
            <div className="advanced-grid">
              <Field id="scenario" label="Scenario" error={errors.scenario?.message}><Select id="scenario" aria-describedby="scenario-hint" {...register("scenario")}>{scenarios.map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
              <Field id="recipient" label="Recipient" error={errors.recipient?.message}><Select id="recipient" aria-describedby="recipient-hint" {...register("recipient")}>{["client", "manager", "coworker", "employee", "instructor", "vendor", "other"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
              <Field id="language" label="Language" error={errors.language?.message}><Select id="language" aria-describedby="language-hint" {...register("language")}>{["en", "th"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
            </div>
            <Field id="goal" label="Desired outcome" error={errors.goal?.message} hint="Optional: what should the recipient understand or do?">
              <TextInput id="goal" placeholder="e.g. Clarify the requirements and payment status" aria-invalid={!!errors.goal} aria-describedby="goal-hint" {...register("goal")} />
            </Field>
            <div className="guidance-callout" role="note"><strong>Keep it grounded in your words.</strong><span>Each point to preserve must already appear in your raw response. Add one point per line.</span></div>
            <div className="advanced-grid refinement-grid">
              <Field id="must_include" label="Must include" error={errors.must_include?.message} hint="Specific points to retain"><TextArea id="must_include" rows={3} placeholder="Confirm the payment status" aria-invalid={!!errors.must_include} aria-describedby="must_include-hint" {...register("must_include")} /></Field>
              <Field id="must_not_say" label="Must not say" error={errors.must_not_say?.message} hint="Statements to leave out"><TextArea id="must_not_say" rows={3} placeholder="I accept responsibility" aria-invalid={!!errors.must_not_say} aria-describedby="must_not_say-hint" {...register("must_not_say")} /></Field>
            </div>
          </div>
        </details>
        {apiError && <div className="error-banner" role="alert"><strong>Something went wrong</strong><span>{apiError}</span></div>}
        <button className="primary-button" type="submit" disabled={isSubmitting || !canSubmit} aria-describedby="submit-status">{isSubmitting ? "Making it diplomatic…" : "Make it diplomatic"}</button>
        <p className="submit-note" id="submit-status" aria-live="polite">{isSubmitting ? "Making your draft diplomatic. This may take a moment." : canSubmit ? "Your draft is never sent automatically." : "Add what you want to say to continue."}</p>
      </form>
      {result ? <GenerationResult result={result} channel={channel} copied={copied} onCopy={copyDraft} /> : <aside className="empty-card" aria-live="polite"><div className="preview-top"><div className="empty-icon" aria-hidden="true">✦</div><p className="eyebrow">Draft preview</p><h2>{isSubmitting ? "Creating your draft…" : "A considered reply, ready to review."}</h2><p>{isSubmitting ? "Reviewing your instructions and preparing a professional draft." : "Your draft will appear here with a clear record of what was preserved and softened."}</p></div><div className="preview-sheet" aria-hidden="true"><span></span><span></span><span></span><i></i><span></span><span></span></div><div className="preview-promises"><div><b>Intent-led</b><span>Your position stays yours</span></div><div><b>Fact-aware</b><span>No details are invented</span></div><div><b>Human review</b><span>Nothing is sent for you</span></div></div></aside>}
    </div>
  );
}
