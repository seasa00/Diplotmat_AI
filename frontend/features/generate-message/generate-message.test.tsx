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
  await user.click(screen.getByText("ตั้งค่าเพิ่มเติม"));
}

async function enterResponse(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("สิ่งที่อยากตอบจริง ๆ"), "I will not revise this again until you clarify the work and pay.");
}

describe("GenerateMessage", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows the compact Thai form, six example chips, and collapsed advanced options", () => {
    render(<GenerateMessage />);
    expect(screen.getByRole("heading", { name: /พิมพ์อย่างที่คิด/ })).toBeInTheDocument();
    expect(screen.getByLabelText("เขาพูดอะไรมา?")).toBeInTheDocument();
    expect(screen.getByLabelText("สิ่งที่อยากตอบจริง ๆ")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "แปลเป็นภาษาองค์กร" })).toBeDisabled();
    expect(screen.getByText("ตั้งค่าเพิ่มเติม").closest("details")).not.toHaveAttribute("open");
    expect(["งานด่วนวันศุกร์", "แก้งานรอบที่ 8", "งานนี้ไม่ใช่งานผม", "เปลี่ยน Requirement อีกแล้ว", "ทักงานนอกเวลา", "ทวงเงินที่ยังไม่ได้"].map(name => screen.getByRole("button", { name }))).toHaveLength(6);
  });

  it("applies an example without generating, and confirms before replacing user input", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await user.click(screen.getByRole("button", { name: "แก้งานรอบที่ 8" }));
    expect(screen.getByLabelText("เขาพูดอะไรมา?")).toHaveValue("ขอปรับอีกนิดเดียว รอบนี้น่าจะรอบสุดท้ายแล้ว");
    expect(screen.getByLabelText("สิ่งที่อยากตอบจริง ๆ")).toHaveValue("แก้มา 8 รอบแล้วนะครับ ขอรวบรวม requirement ให้ครบก่อน แล้วค่อยเริ่มรอบถัดไป");
    expect(screen.getByLabelText("สถานการณ์")).toHaveValue("repeated_revisions");
    expect(fetchMock).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("สิ่งที่อยากตอบจริง ๆ"), " เพิ่มเติม");
    await user.click(screen.getByRole("button", { name: "ทักงานนอกเวลา" }));
    expect(screen.getByRole("group", { name: "ยืนยันการแทนที่ข้อความ" })).toBeInTheDocument();
    expect(screen.getByLabelText("สิ่งที่อยากตอบจริง ๆ")).toHaveValue("แก้มา 8 รอบแล้วนะครับ ขอรวบรวม requirement ให้ครบก่อน แล้วค่อยเริ่มรอบถัดไป เพิ่มเติม");
    await user.click(screen.getByRole("button", { name: "เขียนต่อ" }));
    expect(screen.queryByRole("group", { name: "ยืนยันการแทนที่ข้อความ" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "ทักงานนอกเวลา" }));
    await user.click(screen.getByRole("button", { name: "แทนที่ข้อความ" }));
    expect(screen.getByLabelText("สถานการณ์")).toHaveValue("general");
    expect(screen.getByLabelText("สิ่งที่อยากตอบจริง ๆ")).toHaveValue("ตอนนี้อยู่นอกเวลางาน จะกลับมาตรวจให้ในเวลาทำงานถัดไปครับ");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("preserves the API payload, delivery style values, and advanced settings", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(response), { status: 200 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await user.type(screen.getByLabelText("เขาพูดอะไรมา?"), "Can you do another revision?");
    await enterResponse(user);
    await openAdvanced(user);
    await user.selectOptions(screen.getByLabelText("สถานการณ์"), "repeated_revisions");
    await user.selectOptions(screen.getByLabelText("ผู้รับ"), "client");
    await user.selectOptions(screen.getByLabelText("ภาษา"), "en");
    await user.type(screen.getByLabelText("อยากให้เขาทำอะไรต่อ?"), "Request clear requirements and payment");
    await user.type(screen.getByLabelText("ต้องมี"), "Final requirements{enter}Payment status");
    await user.type(screen.getByLabelText("ห้ามพูดว่า"), "I agree{enter}I promise");
    await user.click(screen.getByRole("radio", { name: "แชต" }));
    await user.click(screen.getByRole("radio", { name: "ชัดเจน" }));
    await user.click(screen.getByRole("button", { name: "แปลเป็นภาษาองค์กร" }));
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      received_message: "Can you do another revision?", raw_response: "I will not revise this again until you clarify the work and pay.", scenario: "repeated_revisions", must_include: ["Final requirements", "Payment status"], must_not_say: ["I agree", "I promise"], channel: "chat", tone: "firm", goal: "Request clear requirements and payment", recipient: "client", language: "en",
    });
  });

  it("shows loading, prevents duplicate submits, and renders only user-facing email content", async () => {
    let resolveFetch!: (value: Response) => void;
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(() => new Promise(resolve => { resolveFetch = resolve; }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await enterResponse(user);
    await user.click(screen.getByRole("button", { name: "แปลเป็นภาษาองค์กร" }));
    expect(screen.getByRole("button", { name: "กำลังแปลงความหัวร้อนเป็นความมืออาชีพ..." })).toBeDisabled();
    expect(screen.getByText("กำลังจัดข้อความให้อ่านง่ายขึ้น รอสักครู่นะ")).toHaveAttribute("aria-live", "polite");
    await user.click(screen.getByRole("button", { name: "กำลังแปลงความหัวร้อนเป็นความมืออาชีพ..." }));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    resolveFetch(new Response(JSON.stringify(response), { status: 200 }));
    expect(await screen.findByText("เวอร์ชันที่ HR อ่านได้")).toBeInTheDocument();
    expect(screen.getByText("Payment and requirements")).toBeInTheDocument();
    expect(screen.queryByText("Detected emotions")).not.toBeInTheDocument();
    expect(screen.getByText("ตรวจสอบก่อนส่ง เพราะ AI ไม่ได้เข้าประชุมแทนคุณ")).toBeInTheDocument();
  });

  it("shows friendly errors and retains input after generation fails", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ detail: { code: "LLM_PROVIDER_ERROR" } }), { status: 502 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await enterResponse(user);
    await user.click(screen.getByRole("button", { name: "แปลเป็นภาษาองค์กร" }));
    expect(await screen.findByText("วันนี้แม้แต่ AI ก็รับมือกับงานไม่ไหว ลองอีกครั้งนะ")).toBeInTheDocument();
    expect(screen.getByLabelText("สิ่งที่อยากตอบจริง ๆ")).toHaveValue("I will not revise this again until you clarify the work and pay.");
  });

  it("clears a previous draft when a later request fails", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response(JSON.stringify(response), { status: 200 }))
      .mockResolvedValueOnce(new Response("{}", { status: 502 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await enterResponse(user);
    await user.click(screen.getByRole("button", { name: "แปลเป็นภาษาองค์กร" }));
    expect(await screen.findByText(response.draft.body)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "แปลเป็นภาษาองค์กร" }));
    expect(await screen.findByText("วันนี้แม้แต่ AI ก็รับมือกับงานไม่ไหว ลองอีกครั้งนะ")).toBeInTheDocument();
    expect(screen.queryByText(response.draft.body)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "คัดลอกข้อความ" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("สิ่งที่อยากตอบจริง ๆ")).toHaveValue("I will not revise this again until you clarify the work and pay.");
  });

  it("keeps must-include validation actionable inside advanced settings", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ detail: { code: "MUST_INCLUDE_NOT_IN_RAW_RESPONSE", missing_items: ["Final requirements"] } }), { status: 422 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await enterResponse(user);
    await openAdvanced(user);
    await user.type(screen.getByLabelText("ต้องมี"), "Final requirements");
    await user.click(screen.getByRole("button", { name: "แปลเป็นภาษาองค์กร" }));
    expect(await screen.findByText("These required points must appear in what you want to say: Final requirements.")).toBeInTheDocument();
    expect(screen.getByText("ตั้งค่าเพิ่มเติม").closest("details")).toHaveAttribute("open");
  });

  it("copies chat body only, hides stale email subjects after channel change, and shows safety warnings", async () => {
    const chatResponse = { ...response, draft: { subject: null, body: "Please confirm the payment status." }, warnings: ["Avoid sharing confidential account details."] };
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(chatResponse), { status: 200 }));
    const writeText = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    render(<GenerateMessage />);
    await enterResponse(user);
    await user.click(screen.getByRole("radio", { name: "แชต" }));
    await user.click(screen.getByRole("button", { name: "แปลเป็นภาษาองค์กร" }));
    expect(await screen.findByText(chatResponse.draft.body)).toBeInTheDocument();
    expect(screen.getByText("Avoid sharing confidential account details.")).toBeInTheDocument();
    expect(screen.queryByText("Payment and requirements")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "คัดลอกข้อความ" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(chatResponse.draft.body));
    expect(screen.getByText("คัดลอกแล้ว อย่าลืมตรวจสอบก่อนส่ง")).toHaveAttribute("aria-live", "polite");
  });

  it("hides a previous email subject and copies no subject after switching to chat", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(response), { status: 200 }));
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await enterResponse(user);
    await user.click(screen.getByRole("button", { name: "แปลเป็นภาษาองค์กร" }));
    expect(await screen.findByText("Payment and requirements")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "แชต" }));
    expect(screen.queryByText("Payment and requirements")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "คัดลอกข้อความ" }));
    expect(await screen.findByText("คัดลอกแล้ว อย่าลืมตรวจสอบก่อนส่ง")).toBeInTheDocument();
  });

  it("supports keyboard navigation and labels the selection groups", async () => {
    const user = userEvent.setup();
    render(<GenerateMessage />);
    await user.tab();
    expect(screen.getByRole("button", { name: "งานด่วนวันศุกร์" })).toHaveFocus();
    expect(screen.getByRole("group", { name: "จะส่งทางไหน?" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "ระดับความเกรงใจ" })).toBeInTheDocument();
    expect(document.querySelector(".composer")).toBeInTheDocument();
  });
});
