"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { Field, Select, TextArea, TextInput } from "@/components/form-controls";
import { generateMessage, type GenerateResponse } from "@/lib/generate-api";
import { GenerationResult } from "./result";
import { generateSchema, type GenerateFormValues } from "./schema";

const labels: Record<string, string> = { email: "Email", chat: "Chat", diplomatic: "Diplomatic", professional: "Professional", firm: "Firm", final_warning: "Final warning", client: "Client", manager: "Manager", coworker: "Coworker", employee: "Employee", instructor: "Instructor", vendor: "Vendor", other: "Other", th: "Thai", en: "English" };

export function GenerateMessage() {
  const [result, setResult] = useState<GenerateResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const { register, handleSubmit, control, formState: { errors, isSubmitting } } = useForm<GenerateFormValues>({
    resolver: zodResolver(generateSchema),
    defaultValues: { message: "", channel: "email", tone: "professional", goal: "", recipient: "client", language: "en" },
  });
  const messageLength = useWatch({ control, name: "message" }).length;

  const onSubmit = handleSubmit(async (values) => {
    setApiError(null);
    setCopied(false);
    try { setResult(await generateMessage(values)); }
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
        <Field id="message" label="Raw message" error={errors.message?.message} hint={<span className={messageLength > 5000 ? "count-over" : ""}>{messageLength.toLocaleString()} / 5,000</span>}>
          <TextArea id="message" aria-label="Raw message" rows={8} placeholder="Paste the message you want to rewrite…" aria-invalid={!!errors.message} {...register("message")} />
        </Field>
        <div className="form-grid">
          <Field id="channel" label="Channel" error={errors.channel?.message}><Select id="channel" aria-label="Channel" {...register("channel")}>{["email", "chat"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
          <Field id="tone" label="Tone" error={errors.tone?.message}><Select id="tone" aria-label="Tone" {...register("tone")}>{["diplomatic", "professional", "firm", "final_warning"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
          <Field id="recipient" label="Recipient" error={errors.recipient?.message}><Select id="recipient" aria-label="Recipient" {...register("recipient")}>{["client", "manager", "coworker", "employee", "instructor", "vendor", "other"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
          <Field id="language" label="Language" error={errors.language?.message}><Select id="language" aria-label="Language" {...register("language")}>{["en", "th"].map(v => <option key={v} value={v}>{labels[v]}</option>)}</Select></Field>
        </div>
        <Field id="goal" label="Desired outcome" error={errors.goal?.message} hint="What should the recipient understand or do?">
          <TextInput id="goal" aria-label="Desired outcome" placeholder="e.g. Clarify the requirements and payment status" aria-invalid={!!errors.goal} {...register("goal")} />
        </Field>
        {apiError && <div className="error-banner" role="alert"><strong>Something went wrong</strong><span>{apiError}</span></div>}
        <button className="primary-button" type="submit" disabled={isSubmitting}>{isSubmitting ? "Generating…" : "Generate draft"}</button>
      </form>
      {result ? <GenerationResult result={result} copied={copied} onCopy={copyDraft} /> : <aside className="empty-card"><div className="empty-icon">✦</div><h2>Your draft will appear here</h2><p>Complete the form to see a professional draft and a transparent summary of what changed.</p></aside>}
    </div>
  );
}
