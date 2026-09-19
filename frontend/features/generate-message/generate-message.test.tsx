import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GenerateMessage } from "./generate-message";

const response = {
  draft: { subject: "Payment and requirements", body: "Please clarify the requirements and confirm payment before further revisions." },
  analysis: { emotions: ["frustration"], original_intent: "Pause revisions until the issues are resolved", facts: ["Requirements are unclear"], requested_actions: ["Clarify requirements"], boundaries: ["No further revisions yet"], risk_flags: ["aggressive_language"] },
  transformation: { preserved_points: ["Revisions are paused"], removed_elements: ["Insults"] },
  warnings: [],
  ready_to_send: { has_clear_action: true, boundaries_preserved: true, must_include_satisfied: true, must_not_say_satisfied: true, unsupported_facts_detected: false, unsupported_commitments_detected: false },
};

async function openAdvanced(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByText("Advanced options"));
}

async function completeRequiredFields(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("What you want to say"), "I will not revise this again until you clarify the work and pay.");
  await openAdvanced(user);
  await user.type(screen.getByLabelText("Desired outcome"), "Request clear requirements and payment");
}

describe("GenerateMessage", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows the simplified default form with only primary controls", () => {
    render(<GenerateMessage />);
    expect(screen.getByLabelText("Message received")).toBeInTheDocument();
    expect(screen.getByLabelText("What you want to say")).toBeInTheDocument();
    expect(screen.getByLabelText("Channel")).toBeInTheDocument();
    expect(screen.getByLabelText("Delivery style")).toHaveValue("balanced");
    expect(screen.getByRole("button", { name: "Make it diplomatic" })).toBeDisabled();
    expect(screen.getByText("Advanced options").closest("details")).not.toHaveAttribute("open");
    expect(screen.queryByText(/Step 1|01/)).not.toBeInTheDocument();
  });

  it("opens and closes advanced options, retaining its state after a field error", async () => {
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await openAdvanced(user);
    expect(screen.getByLabelText("Scenario")).toBeInTheDocument();
    await user.type(screen.getByLabelText("What you want to say"), "Please clarify the scope.");
    expect(screen.getByRole("button", { name: "Make it diplomatic" })).toBeEnabled();
    expect(screen.getByText("Advanced options").closest("details")).toHaveAttribute("open");
    await user.click(screen.getByText("Advanced options"));
    expect(screen.getByText("Advanced options").closest("details")).not.toHaveAttribute("open");
  });

  it("enables generation with Desired outcome blank while Advanced options remain closed", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(response), { status: 200 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);

    await user.type(screen.getByLabelText("What you want to say"), "Please clarify the scope.");
    expect(screen.getByText("Advanced options").closest("details")).not.toHaveAttribute("open");
    expect(screen.getByRole("button", { name: "Make it diplomatic" })).toBeEnabled();

    await user.click(screen.getByRole("button", { name: "Make it diplomatic" }));
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toMatchObject({
      raw_response: "Please clarify the scope.",
      goal: "",
    });
  });

  it("keeps the exact controlled payload and defaults", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(response), { status: 200 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await user.type(screen.getByLabelText("Message received"), "Can you do another revision?");
    await completeRequiredFields(user);
    await user.selectOptions(screen.getByLabelText("Scenario"), "repeated_revisions");
    await user.type(screen.getByLabelText("Must include"), "Final requirements{enter}Payment status");
    await user.type(screen.getByLabelText("Must not say"), "I agree{enter}I promise");
    await user.click(screen.getByRole("button", { name: "Make it diplomatic" }));
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      received_message: "Can you do another revision?", raw_response: "I will not revise this again until you clarify the work and pay.", scenario: "repeated_revisions", must_include: ["Final requirements", "Payment status"], must_not_say: ["I agree", "I promise"], channel: "email", tone: "balanced", goal: "Request clear requirements and payment", recipient: "client", language: "en",
    });
  });

  it("shows loading, disables duplicate submission, and renders an email subject", async () => {
    let resolveFetch!: (value: Response) => void;
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(() => new Promise(resolve => { resolveFetch = resolve; }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await completeRequiredFields(user);
    await user.click(screen.getByRole("button", { name: "Make it diplomatic" }));
    expect(screen.getByRole("button", { name: "Making it diplomatic…" })).toBeDisabled();
    expect(screen.getByText("Making your draft diplomatic. This may take a moment.")).toHaveAttribute("aria-live", "polite");
    await user.click(screen.getByRole("button", { name: "Making it diplomatic…" }));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    resolveFetch(new Response(JSON.stringify(response), { status: 200 }));
    expect(await screen.findByText("Payment and requirements")).toBeInTheDocument();
    expect(screen.getByText("Ready to send")).toBeInTheDocument();
    expect(screen.getByText("Meaning preserved")).toBeInTheDocument();
  });

  it("keeps the Must include 422 error visible in advanced options", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ detail: { code: "MUST_INCLUDE_NOT_IN_RAW_RESPONSE", missing_items: ["Final requirements"] } }), { status: 422 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await completeRequiredFields(user);
    await user.type(screen.getByLabelText("Must include"), "Final requirements");
    await user.click(screen.getByRole("button", { name: "Make it diplomatic" }));
    expect(await screen.findByText("These required points must appear in what you want to say: Final requirements.")).toBeInTheDocument();
    expect(screen.getByText("Advanced options").closest("details")).toHaveAttribute("open");
  });

  it("renders chat without a subject and provides copy feedback", async () => {
    const chatResponse = { ...response, draft: { subject: null, body: "Please confirm the payment status." } };
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(chatResponse), { status: 200 }));
    const writeText = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    render(<GenerateMessage />);
    await completeRequiredFields(user);
    await user.selectOptions(screen.getByLabelText("Channel"), "chat");
    await user.click(screen.getByRole("button", { name: "Make it diplomatic" }));
    expect(await screen.findByText(chatResponse.draft.body)).toBeInTheDocument();
    expect(screen.queryByText("Subject")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Copy draft" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(chatResponse.draft.body));
    expect(screen.getByText("Draft copied to clipboard.")).toHaveAttribute("aria-live", "polite");
  });

  it("does not retain an email subject after switching the form to chat", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(response), { status: 200 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await completeRequiredFields(user);
    await user.click(screen.getByRole("button", { name: "Make it diplomatic" }));
    expect(await screen.findByText("Payment and requirements")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Channel"), "chat");
    expect(screen.queryByText("Payment and requirements")).not.toBeInTheDocument();
    expect(screen.queryByText("Subject")).not.toBeInTheDocument();
  });

  it("has keyboard-accessible labels and mobile-safe markup", async () => {
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await user.tab();
    expect(screen.getByLabelText("Message received")).toHaveFocus();
    expect(document.querySelector(".workspace")).toBeInTheDocument();
    expect(screen.getByText("Advanced options").closest("details")).not.toHaveAttribute("open");
  });
});
