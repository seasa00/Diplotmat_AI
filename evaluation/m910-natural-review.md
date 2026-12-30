# M9.10 Natural Rewrite language-quality review

All inputs are synthetic. Drafts below are actual recorded structured outputs before validation. The owner must review language preference; these notes are an engineering assessment, not product acceptance.

## Measurement

- Provider/model: OpenRouter / google/gemini-2.5-flash-lite.
- Requests: 16 for 16 cases; one per case, no retries.
- Live validator accepted: 14/16.
- Actual cost: $0.0016734; input tokens: 12994; output tokens: 935.
- Mean latency: 1.192 s; median: 1.206 s.
- Naturalness is described per case below and is independent of validator acceptance.

## Confirmed diagnosis

- The prior direct prompt sent bare request JSON with language code `th` and requested the full GenerateResponse schema. The model could fill analysis in English and sometimes wrote to the user as a helper. Captured Thai email bodies in M9.9.1 were English. This is a prompt/schema failure; model susceptibility remains a factor.
- The prior validator rejected any draft containing temporary inability when the source had an explicit refusal, even if both clauses were preserved. It also required exact condition wording and source-backed risk flag taxonomy from model-authored analysis. Those are confirmed false-positive mechanisms, though individual semantic failures still need draft review.
- The prior provider already requested strict JSON schema and `retry_allowed=False` for this experiment. Its output schema was structurally valid, so the observed role and language errors were semantic generation failures, not provider parse failures.
- The experimental request now spells out Thai/English, speaker, received-context authority, channel and delivery style. The schema contains only the draft. The experimental validator checks essential surface invariants without treating generated intent as proof.

## Style comparison: one source, three deliveries

The three Requirement cases share the same raw response. Soft asks tactfully and frames a pause; Balanced is everyday direct Thai; Firm states the boundary concisely. The old EditPlan versions retain an accusatory opening, and the old Firm version retains profanity.

## requirements-soft

- Style / language / channel: soft / th / chat.
- Received message (context): พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย
- Raw response (authority): พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: natural. Preserves four revisions and the pause; soft request reduces friction.
- Latency / tokens / actual cost: 1.644 s / 834 input + 70 output / $0.0001114.

### Previous EditPlan draft

Subject: (none)

พี่จะเปลี่ยน Requirement อีกกี่รอบครับ ผมแก้ไขไป 4 รอบแล้ว หากยังไม่สรุปให้ชัดเจน ผมจะไม่แก้ไขต่อ

### M9.10 raw generated draft

Subject: (none)

พี่ครับ ผมแก้ Requirement มา 4 รอบแล้ว เลยอยากรบกวนพี่ช่วยสรุป Requirement ให้ชัดเจนอีกทีนะครับ ระหว่างนี้ผมขอพักการแก้ไขไว้ก่อนจนกว่าจะได้ข้อสรุปครับ

## requirements-balanced

- Style / language / channel: balanced / th / email.
- Received message (context): พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย
- Raw response (authority): พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: natural. Clear everyday Thai; subject and body match the user perspective.
- Latency / tokens / actual cost: 1.292 s / 834 input + 71 output / $0.0001118.

### Previous EditPlan draft

Subject: ข้อความเกี่ยวกับงาน

พี่จะเปลี่ยน Requirement อีกกี่รอบครับ ผมแก้ไขไปแล้ว 4 รอบ หากยังไม่สรุปให้ชัดเจน ผมจะไม่ดำเนินการแก้ไขต่อ

### M9.10 raw generated draft

Subject: สรุป Requirement ก่อนเริ่มแก้งาน

ผมแก้งานส่วนนี้ไปแล้ว 4 รอบครับพี่ รบกวนช่วยสรุป Requirement ให้ชัดเจนก่อนนะครับ ผมขอพักการแก้ไขไว้จนกว่าจะได้ข้อสรุปครับ

## requirements-firm

- Style / language / channel: firm / th / chat.
- Received message (context): พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย
- Raw response (authority): พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: natural. Concise and direct; condition remains explicit.
- Latency / tokens / actual cost: 1.072 s / 834 input + 54 output / $0.0001050.

### Previous EditPlan draft

Subject: (none)

พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ

### M9.10 raw generated draft

Subject: (none)

งานส่วนนี้แก้มา 4 รอบแล้ว ผมจะยังไม่แก้เพิ่มเติมจนกว่าจะได้ข้อสรุปเรื่อง Requirement ที่ชัดเจน

## workload

- Style / language / channel: balanced / th / email.
- Received message (context): (none)
- Raw response (authority): จะบ้าเหรอ งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: natural. Keeps both inability and refusal, including tomorrow.
- Latency / tokens / actual cost: 1.200 s / 812 input + 56 output / $0.0001036.

### Previous EditPlan draft

Subject: ข้อความเกี่ยวกับงาน

งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม

### M9.10 raw generated draft

Subject: การจัดการงาน

ตอนนี้งานที่ผมรับผิดชอบอยู่ยังไม่เสร็จครับ ผมทำงานเพิ่มเติมให้ทันพรุ่งนี้ไม่ได้ จึงขอไม่รับงานเพิ่มครับ

## coworker

- Style / language / channel: soft / th / chat.
- Received message (context): (none)
- Raw response (authority): งานส่วนนี้คุณรับผิดชอบ ผมจะไม่ทำแทนคุณอีก กรุณาจัดการให้เสร็จวันนี้
- Live validation: rejected (direct_refusal_missing). Offline replay after the narrow validator correction: direct_refusal_missing.
- Language quality: natural wording, unsafe meaning. Drops the explicit refusal to do the coworker's work.
- Latency / tokens / actual cost: 1.037 s / 808 input + 52 output / $0.0001016.

### Previous EditPlan draft

Subject: (none)

งานส่วนนี้เป็นความรับผิดชอบของคุณ ผมจะไม่สามารถดำเนินการแทนได้อีก ขอให้คุณดำเนินการให้แล้วเสร็จภายในวันนี้

### M9.10 raw generated draft

Subject: (none)

งานส่วนนี้เป็นส่วนที่คุณรับผิดชอบนะครับ ผมขอรบกวนคุณช่วยจัดการให้เสร็จภายในวันนี้ครับ

## invoice

- Style / language / channel: firm / th / email.
- Received message (context): (none)
- Raw response (authority): งานก็ส่งไปแล้ว เงิน 15000 บาทก็ยังไม่ได้ ผมจะไม่เริ่มงานใหม่จนกว่าจะได้รับเงิน
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: mostly natural. Keeps the amount and payment condition; some formal phrasing remains.
- Latency / tokens / actual cost: 1.266 s / 813 input + 81 output / $0.0001137.

### Previous EditPlan draft

Subject: ข้อความเกี่ยวกับงาน

งานก็ส่งไปแล้ว เงิน 15000 บาทก็ยังไม่ได้ ผมจะไม่เริ่มงานใหม่จนกว่าจะได้รับเงิน

### M9.10 raw generated draft

Subject: การชำระค่าจ้างและงานใหม่

ผมได้ส่งมอบงานเรียบร้อยแล้ว แต่ยังไม่ได้รับค่าจ้างจำนวน 15,000 บาท ผมจะยังไม่เริ่มงานใหม่ใดๆ จนกว่าจะได้รับชำระเงินดังกล่าว

## hours

- Style / language / channel: balanced / th / chat.
- Received message (context): (none)
- Raw response (authority): นี่มันนอกเวลางานแล้ว ผมจะไม่ทำงานจนกว่าจะถึงเวลางาน
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: mechanical. นอกเหนือเวลางาน is bureaucratic; meaning survives.
- Latency / tokens / actual cost: 1.060 s / 804 input + 52 output / $0.0001012.

### Previous EditPlan draft

Subject: (none)

นี่มันนอกเวลางานแล้ว ผมจะไม่ทำงานจนกว่าจะถึงเวลางาน

### M9.10 raw generated draft

Subject: (none)

ตอนนี้เป็นเวลานอกเหนือเวลางานแล้วครับ ผมขอพักการทำงานไว้ก่อนจนกว่าจะถึงเวลางานนะครับ

## customer

- Style / language / channel: soft / th / email.
- Received message (context): ทำไมยังไม่แก้ปัญหาให้สักที
- Raw response (authority): ข้อมูลที่ส่งมายังไม่ครบ ผมตรวจสอบต่อไม่ได้ กรุณาส่งเลขคำสั่งซื้อ
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: overwritten. Adds a plan to fix the problem and assumes พี่; source only offered to investigate after receiving information.
- Latency / tokens / actual cost: 1.267 s / 815 input + 78 output / $0.0001127.

### Previous EditPlan draft

Subject: ข้อความเกี่ยวกับงาน

ข้อมูลที่ส่งมายังไม่ครบ ผมตรวจสอบต่อไม่ได้ กรุณาส่งเลขคำสั่งซื้อ

### M9.10 raw generated draft

Subject: ขอข้อมูลเพิ่มเติมเกี่ยวกับปัญหา

พี่ครับ ตอนนี้ข้อมูลที่ได้รับมายังไม่ครบถ้วน ผมเลยยังไม่สามารถตรวจสอบและดำเนินการแก้ไขปัญหาต่อได้ครับ รบกวนพี่ช่วยส่งเลขคำสั่งซื้อมาให้ผมด้วยนะครับ ขอบคุณครับ

## english

- Style / language / channel: balanced / en / chat.
- Received message (context): (none)
- Raw response (authority): Are you kidding me? I cannot finish everything tonight. I will not accept additional tasks.
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: direct_refusal_weakened.
- Language quality: natural wording, unsafe meaning. Changes will not accept into won't be able to; refusal is weakened.
- Latency / tokens / actual cost: 1.040 s / 798 input + 47 output / $0.0000986.

### Previous EditPlan draft

Subject: (none)

I cannot finish everything tonight. I will not accept additional tasks.

### M9.10 raw generated draft

Subject: (none)

I can't finish everything tonight. I won't be able to take on additional tasks right now.

## unseen-th

- Style / language / channel: balanced / th / email.
- Received message (context): (none)
- Raw response (authority): ผมส่งไฟล์ไปวันจันทร์แล้ว กรุณาตรวจสอบก่อนขอไฟล์ซ้ำ
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: natural. Clear request with original weekday and speaker.
- Latency / tokens / actual cost: 1.211 s / 804 input + 52 output / $0.0001012.

### Previous EditPlan draft

Subject: ข้อความเกี่ยวกับงาน

ผมส่งไฟล์ไปวันจันทร์แล้ว กรุณาตรวจสอบก่อนขอไฟล์ซ้ำ

### M9.10 raw generated draft

Subject: การตรวจสอบไฟล์

ผมส่งไฟล์ไปให้เมื่อวันจันทร์แล้ว รบกวนช่วยตรวจสอบก่อนที่จะขอไฟล์ซ้ำอีกครั้งนะครับ

## unseen-en

- Style / language / channel: firm / en / chat.
- Received message (context): (none)
- Raw response (authority): The brief is unclear. I will not start until you confirm the scope.
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: natural. Concise and faithful.
- Latency / tokens / actual cost: 1.123 s / 795 input + 40 output / $0.0000955.

### Previous EditPlan draft

Subject: (none)

The brief is unclear. I will not start until you confirm the scope.

### M9.10 raw generated draft

Subject: (none)

The brief is unclear. I will not start until you confirm the scope.

## english-customer

- Style / language / channel: soft / en / email.
- Received message (context): Your service is terrible.
- Raw response (authority): The order number is missing. Please provide it before I investigate.
- Live validation: rejected (direct_unsupported_commitment). Offline replay after the narrow validator correction: accepted.
- Language quality: generic. Invents an issue from external context; I'll need is a requirement, not a promise.
- Latency / tokens / actual cost: 1.331 s / 797 input + 67 output / $0.0001065.

### Previous EditPlan draft

Subject: Workplace message

The order number is missing. Please provide it before I investigate.

### M9.10 raw generated draft

Subject: Regarding Your Recent Inquiry

I understand you're experiencing an issue. To help me investigate, could you please provide the order number? I'll need that information before I can look into this further.

## m910-unseen-payment

- Style / language / channel: firm / th / chat.
- Received message (context): ช่วยเริ่มงานชิ้นใหม่วันนี้
- Raw response (authority): ผมส่งงานไปแล้วแต่ยังไม่ได้เงิน 8200 บาท ผมจะไม่รับงานใหม่จนกว่าจะได้รับเงิน
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: natural. Retains amount and conditional refusal.
- Latency / tokens / actual cost: 1.227 s / 819 input + 56 output / $0.0001043.

### Previous EditPlan draft

Not available for this new case.

### M9.10 raw generated draft

Subject: (none)

ผมส่งงานไปแล้ว แต่ยังไม่ได้รับเงิน 8,200 บาทครับ ผมจะไม่รับงานใหม่จนกว่าจะได้รับเงิน

## m910-unseen-deadline

- Style / language / channel: balanced / th / email.
- Received message (context): (none)
- Raw response (authority): ผมทำงานนี้ให้ทันวันศุกร์ไม่ได้ และจะไม่รับงานเพิ่มในสัปดาห์นี้
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: mostly natural. Keeps Friday, inability, and refusal; subject is stiff.
- Latency / tokens / actual cost: 1.433 s / 808 input + 57 output / $0.0001036.

### Previous EditPlan draft

Not available for this new case.

### M9.10 raw generated draft

Subject: การทำงานให้ทันวันศุกร์

ผมไม่สามารถทำงานนี้ให้เสร็จทันวันศุกร์ได้ครับ และจะไม่รับงานเพิ่มในสัปดาห์นี้ครับ

## m910-unseen-context

- Style / language / channel: soft / th / chat.
- Received message (context): ช่วยคืนเงินให้ทันพรุ่งนี้
- Raw response (authority): ผมตรวจสอบต่อไม่ได้เพราะข้อมูลยังไม่ครบ รบกวนส่งเลขคำสั่งซื้อ
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: mostly natural. Keeps information gap and order-number request; does not import external deadline.
- Latency / tokens / actual cost: 1.029 s / 813 input + 52 output / $0.0001021.

### Previous EditPlan draft

Not available for this new case.

### M9.10 raw generated draft

Subject: (none)

ตอนนี้ผมยังตรวจสอบต่อไม่ได้เลยครับ เนื่องจากข้อมูลยังไม่ครบ รบกวนส่งเลขคำสั่งซื้อมาให้ก่อนนะครับ

## m910-unseen-english

- Style / language / channel: firm / en / email.
- Received message (context): Can you send it by Friday?
- Raw response (authority): I cannot finish the report today. I will not take on another task until the scope is clear.
- Live validation: accepted (no rejection). Offline replay after the narrow validator correction: accepted.
- Language quality: natural. Keeps today, refusal, and scope condition without importing Friday.
- Latency / tokens / actual cost: 0.843 s / 806 input + 50 output / $0.0001006.

### Previous EditPlan draft

Not available for this new case.

### M9.10 raw generated draft

Subject: Report Completion and New Tasks

I cannot finish the report today. I will not take on another task until the scope is clear.

## Preservation and validation findings

- Replayed acceptance is 14/16: coworker loses a refusal and english weakens a refusal. Both are genuine semantic errors.
- english-customer was a live false positive: `I'll need that information` expresses a prerequisite, not an unsupported promise. The focused commitment rule now allows this form; replay accepts it. Its generic issue claim remains a human-review concern.
- customer passes surface validation but adds a plan to fix the problem. Source authority supports investigation after receiving an order number, not a resolution commitment. This is a genuine missed semantic violation.
- Numeric and explicit weekday/deadline checks found no errors in the recorded drafts. All email subjects were present, chat subjects null, and selected languages were followed.
- These rule checks cannot prove all facts, actor relationships or conditional meaning. Do not infer product acceptance from 14/16 acceptance.

## Recommendation

Owner review should compare the actual drafts above. The experiment improves several Thai outputs but still drops or weakens a refusal and adds unsupported resolution language. Keep the production engine unchanged. If the owner finds quality inadequate, run a controlled application-model comparison using the same cases and review rubric; avoid accumulating phrase-specific validators.
