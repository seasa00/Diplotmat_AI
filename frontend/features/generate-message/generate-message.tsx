"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { Field, Select, TextArea, TextInput } from "@/components/form-controls";
import { generateMessage, scenarios, type GenerateResponse } from "@/lib/generate-api";
import { GenerationResult } from "./result";
import { generateSchema, type GenerateFormValues } from "./schema";

const labels: Record<string, string> = { email: "Email", chat: "Chat", diplomatic: "Diplomatic", professional: "Professional", firm: "Firm", final_warning: "Final warning", client: "Client", manager: "Manager", coworker: "Coworker", employee: "Employee", instructor: "Instructor", vendor: "Vendor", other: "Other", th: "Thai", en: "English", general: "General", unclear_requirements: "Unclear requirements", decline_extra_work: "Decline extra work", late_payment: "Late payment", deadline_conflict: "Deadline conflict", repeated_revisions: "Repeated revisions", complaint_response: "Complaint response", escalation: "Escalation" };

const points = (value: string) => value.split("\n").map(item => item.trim()).filter(Boolean);

export function GenerateMessage() {
  const [result, setResult] = useState<GenerateResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const { register, handleSubmit, control, formState: { errors, isSubmitting } } = useForm<GenerateFormValues>({
    resolver: zodResolver(generateSchema),
    defaultValues: { received_message: "", raw_response: "", scenario: "general", must_include: "", must_not_say: "", channel: "email", tone: "professional", goal: "", recipient: "client", language: "en" },
  });
  const messageLength = useWatch({ control, name: "raw_response" }).length;

  const onSubmit = handleSubmit(async (values) => {
    setApiError(null);
    setCopied(false);
    try { setResult(await generateMessage({ ...values, received_message: values.received_message || undefined, must_include: points(values.must_include), must_not_say: points(values.must_not_say) })); }
    catch (error) { setApiError(error instanceof Error ? error.message : "We couldn’t generate your draft. Please try again."); }
  });

  const copyDraft = async () => {
    if (!result) return;
    const draft = result.draft.subject ? `Subject: ${result.draft.subject}\n\n${result.draft.body}` : result.draft.body;
    try { await navigator.clipboard.writeText(draft); setCopied(true); window.setTimeout(() => setCopied(false), 2000); }
    catch { setApiError("Copy failed. Please select and copy the draft manually."); }
  };

  return (
    <div className="workspace">
      <form className="form-card" onSubmit={onSubmit} noValidate>
        <div><p className="eyebrow">Message details</p><h2>Create a professional draft</h2></div>
        <Field id="received_message" label="Message you received (optional)" error={errors.received_message?.message} hint="External context; not treated as your confirmed facts">
          <TextArea id="received_message" aria-label="Message you received" rows={4} placeholder="Paste the message you are responding to…" aria-invalid={!!errors.received_message} {...register("received_message")} />
        </Field>
        <Field id="raw_response" label="What you want to say" error={errors.raw_response?.message} hint={<span className={messageLength > 5000 ? "count-over" : ""}>{messageLength.toLocaleString()} / 5,000</span>}>
          <TextArea id="raw_response" aria-label="What you want to say" rows={8} placeholder="Write your honest response…" aria-invalid={!!errors.raw_response} {...register("raw_response")} />
        </Field>
        <div className="form-grid">
          <Field id="scenario" label="Scenario" error={errors.scenario?.message}><Select id="scenario" aria-label="Scenario" {...register("scenario")}>{scenarios.map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
          <Field id="channel" label="Channel" error={errors.channel?.message}><Select id="channel" aria-label="Channel" {...register("channel")}>{["email", "chat"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
          <Field id="tone" label="Tone" error={errors.tone?.message}><Select id="tone" aria-label="Tone" {...register("tone")}>{["diplomatic", "professional", "firm", "final_warning"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
          <Field id="recipient" label="Recipient" error={errors.recipient?.message}><Select id="recipient" aria-label="Recipient" {...register("recipient")}>{["client", "manager", "coworker", "employee", "instructor", "vendor", "other"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
          <Field id="language" label="Language" error={errors.language?.message}><Select id="language" aria-label="Language" {...register("language")}>{["en", "th"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
        </div>
        <Field id="goal" label="Desired outcome" error={errors.goal?.message} hint="What should the recipient understand or do?">
          <TextInput id="goal" aria-label="Desired outcome" placeholder="e.g. Clarify the requirements and payment status" aria-invalid={!!errors.goal} {...register("goal")} />
        </Field>
        <div className="form-grid">
          <Field id="must_include" label="Must include" error={errors.must_include?.message} hint="One required point per line"><TextArea id="must_include" aria-label="Must include" rows={4} placeholder="Confirm the payment status" {...register("must_include")} /></Field>
          <Field id="must_not_say" label="Must not say" error={errors.must_not_say?.message} hint="One forbidden statement per line"><TextArea id="must_not_say" aria-label="Must not say" rows={4} placeholder="I accept responsibility" {...register("must_not_say")} /></Field>
        </div>
        {apiError && <div className="error-banner" role="alert"><strong>Something went wrong</strong><span>{apiError}</span></div>}
        <button className="primary-button" type="submit" disabled={isSubmitting}>{isSubmitting ? "Generating…" : "Generate draft"}</button>
      </form>
      {result ? <GenerationResult result={result} copied={copied} onCopy={copyDraft} /> : <aside className="empty-card"><div className="empty-icon">✦</div><h2>Your draft will appear here</h2><p>Complete the form to see a professional draft and a transparent summary of what changed.</p></aside>}
    </div>
  );
}
