import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GenerateMessage } from "./generate-message";

const response = {
  draft: { subject: "Payment and requirements", body: "Please clarify the requirements and confirm payment before further revisions." },
  analysis: {
    emotions: ["frustration"], original_intent: "Pause revisions until the issues are resolved",
    facts: ["Requirements are unclear", "Payment is outstanding"], requested_actions: ["Clarify requirements"],
    boundaries: ["No further revisions yet"], risk_flags: ["aggressive_language"],
  },
  transformation: { preserved_points: ["Revisions are paused"], removed_elements: ["Insults"] },
  warnings: ["Review financial details"],
};

async function completeRequiredFields(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Raw message"), "I will not revise this again until you clarify the work and pay.");
  await user.type(screen.getByLabelText("Desired outcome"), "Request clear requirements and payment");
}

describe("GenerateMessage", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows client-side validation without making an API request", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    render(<GenerateMessage />);
    await userEvent.click(screen.getByRole("button", { name: "Generate draft" }));
    expect(await screen.findByText("Enter the message you want to rewrite.")).toBeInTheDocument();
    expect(screen.getByText("Describe what you want the message to achieve.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("disables submission, prevents duplicates, and renders the complete response", async () => {
    let resolveFetch!: (value: Response) => void;
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(() => new Promise(resolve => { resolveFetch = resolve; }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await completeRequiredFields(user);
    await user.click(screen.getByRole("button", { name: "Generate draft" }));
    expect(screen.getByRole("button", { name: "Generating…" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Generating…" }));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    resolveFetch(new Response(JSON.stringify(response), { status: 200, headers: { "Content-Type": "application/json" } }));
    expect(await screen.findByText("Payment and requirements")).toBeInTheDocument();
    for (const text of ["frustration", "Pause revisions until the issues are resolved", "Requirements are unclear", "Clarify requirements", "No further revisions yet", "aggressive_language", "Revisions are paused", "Insults", "Review financial details"]) {
      expect(screen.getByText(text)).toBeInTheDocument();
    }
  });

  it("keeps input and shows a safe API error", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ detail: { code: "LLM_PROVIDER_ERROR", message: "The message could not be generated. Please try again." } }), { status: 502 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await completeRequiredFields(user);
    await user.click(screen.getByRole("button", { name: "Generate draft" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The message could not be generated. Please try again.");
    expect(screen.getByLabelText("Raw message")).toHaveValue("I will not revise this again until you clarify the work and pay.");
  });

  it("copies the subject and body", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(response), { status: 200 }));
    const writeText = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    render(<GenerateMessage />);
    await completeRequiredFields(user);
    await user.click(screen.getByRole("button", { name: "Generate draft" }));
    await user.click(await screen.findByRole("button", { name: "Copy draft" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`Subject: ${response.draft.subject}\n\n${response.draft.body}`));
    expect(screen.getByRole("button", { name: "Copied" })).toBeInTheDocument();
  });
});
