export const channels = ["email", "chat"] as const;
export const tones = ["diplomatic", "professional", "firm", "final_warning"] as const;
export const recipients = ["client", "manager", "coworker", "employee", "instructor", "vendor", "other"] as const;
export const languages = ["th", "en"] as const;
export const scenarios = ["general", "unclear_requirements", "decline_extra_work", "late_payment", "deadline_conflict", "repeated_revisions", "complaint_response", "escalation"] as const;

export type GenerateRequest = {
  received_message?: string;
  raw_response: string;
  scenario: (typeof scenarios)[number];
  must_include: string[];
  must_not_say: string[];
  channel: (typeof channels)[number];
  tone: (typeof tones)[number];
  goal: string;
  recipient: (typeof recipients)[number];
  language: (typeof languages)[number];
};

export type GenerateResponse = {
  draft: { subject: string | null; body: string };
  analysis: {
    emotions: string[];
    original_intent: string;
    facts: string[];
    requested_actions: string[];
    boundaries: string[];
    risk_flags: string[];
  };
  transformation: { preserved_points: string[]; removed_elements: string[] };
  warnings: string[];
  ready_to_send: {
    has_clear_action: boolean;
    boundaries_preserved: boolean;
    must_include_satisfied: boolean;
    must_not_say_satisfied: boolean;
    unsupported_facts_detected: boolean;
    unsupported_commitments_detected: boolean;
  };
};

type ErrorBody = { detail?: { message?: string } | string };

export async function generateMessage(input: GenerateRequest, signal?: AbortSignal): Promise<GenerateResponse> {
  const response = await fetch("/api/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
    signal,
  });

  if (!response.ok) {
    let body: ErrorBody | undefined;
    try { body = (await response.json()) as ErrorBody; } catch { /* non-JSON upstream error */ }
    const detail = body?.detail;
    const message = typeof detail === "string" ? detail : detail?.message;
    throw new Error(message ?? "We couldn’t generate your draft. Please try again.");
  }

  return (await response.json()) as GenerateResponse;
}
