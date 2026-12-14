export const channels = ["email", "chat"] as const;
export const tones = ["soft", "balanced", "firm"] as const;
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

function publicErrorMessage(status: number): string {
  if (status === 429) return "มีคนใช้งานพร้อมกันเยอะ ลองอีกครั้งในอีกสักครู่นะ";
  if (status === 422) return "ตรวจสอบข้อความและการตั้งค่า แล้วลองอีกครั้งนะ";
  if (status >= 500) return "วันนี้แม้แต่ AI ก็รับมือกับงานไม่ไหว ลองอีกครั้งนะ";
  return "ส่งคำขอไม่สำเร็จ ตรวจสอบข้อมูลแล้วลองอีกครั้งนะ";
}

export class GenerateApiError extends Error {
  constructor(message: string, readonly field?: "must_include") {
    super(message);
  }
}

type ErrorPayload = {
  detail?: { code?: string; missing_items?: unknown };
};

export async function generateMessage(input: GenerateRequest, signal?: AbortSignal): Promise<GenerateResponse> {
  const response = await fetch("/api/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
    signal,
  });

  if (!response.ok) {
    const payload = await response.json().catch(() => null) as ErrorPayload | null;
    if (
      response.status === 422
      && payload?.detail?.code === "MUST_INCLUDE_NOT_IN_RAW_RESPONSE"
      && Array.isArray(payload.detail.missing_items)
      && payload.detail.missing_items.every((item) => typeof item === "string")
    ) {
      throw new GenerateApiError(
        `These required points must appear in what you want to say: ${payload.detail.missing_items.join(", ")}.`,
        "must_include",
      );
    }
    throw new GenerateApiError(publicErrorMessage(response.status));
  }

  return (await response.json()) as GenerateResponse;
}
