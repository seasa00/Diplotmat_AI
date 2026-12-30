# M9.10.2 style comparison

All variants came from the same single live run. Each new triplet holds the exact source, received context, recipient, and channel fixed. The original Requirement triplet holds message and recipient fixed, but Balanced is email and the other two are chat. Compare body wording there with that channel difference in mind. Validator results refer to the existing checks. The editorial notes assess delivery and source fidelity directly.

## Unseen vendor proof

The styles differ in structure. Soft opens and closes politely and delays the boundary, Balanced orders fact, request, and condition, and Firm leads with the refusal. Balanced keeps the proof requirement and Firm spells it out first. Soft substitutes inability and a broader payment-confirmation condition, so its softer delivery changes meaning. Balanced drops the original explicit actor attribution, and Firm drops the explicit missing-proof statement.

### unseen-vendor-proof-soft

Validator result: rejected (`direct_refusal_missing`).

Language and meaning review: Polite but formulaic email with greeting and closing. It keeps the amount and proof request, shifts the recipient’s non-sending into sender non-receipt, and turns a refusal into inability. It broadens the release condition from receiving proof to getting payment confirmation. The rejection is substantively supported.

Exact input

````json
{
  "received_message": "ช่วยส่งไฟล์ต้นฉบับภายในวันพรุ่งนี้ได้ไหม",
  "raw_response": "จะให้ขออีกกี่ครั้งวะ คุณยังไม่ได้ส่งหลักฐานการโอน 6,450 บาท ช่วยส่งหลักฐานด้วย ผมจะไม่ส่งไฟล์ต้นฉบับจนกว่าจะได้รับหลักฐาน",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "email",
  "tone": "soft",
  "goal": "",
  "recipient": "vendor",
  "language": "th"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": "สอบถามเรื่องการชำระเงินและไฟล์ต้นฉบับ",
    "body": "สวัสดีครับ\n\nผมยังไม่ได้รับหลักฐานการโอนเงินจำนวน 6,450 บาท รบกวนช่วยส่งหลักฐานการโอนให้ผมด้วยนะครับ\n\nผมจะยังไม่สามารถส่งไฟล์ต้นฉบับให้ได้ จนกว่าจะได้รับการยืนยันการชำระเงินครับ\n\nขอบคุณครับ"
  }
}
````


Measurement: 1.530 s, 958 input tokens, 116 output tokens, $0.0001422.

### unseen-vendor-proof-balanced

Validator result: rejected (`direct_refusal_missing`).

Language and meaning review: Concise, natural fact–request–boundary sequence. It keeps 6,450 baht, the proof request and the refusal until proof arrives. It reframes the recipient’s non-sending as the sender’s non-receipt, so the explicit actor assertion is lost. The reported refusal rejection is a lexical false positive for จะยังไม่ส่ง.

Exact input

````json
{
  "received_message": "ช่วยส่งไฟล์ต้นฉบับภายในวันพรุ่งนี้ได้ไหม",
  "raw_response": "จะให้ขออีกกี่ครั้งวะ คุณยังไม่ได้ส่งหลักฐานการโอน 6,450 บาท ช่วยส่งหลักฐานด้วย ผมจะไม่ส่งไฟล์ต้นฉบับจนกว่าจะได้รับหลักฐาน",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "email",
  "tone": "balanced",
  "goal": "",
  "recipient": "vendor",
  "language": "th"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": "หลักฐานการโอนและไฟล์ต้นฉบับ",
    "body": "ผมยังไม่ได้รับหลักฐานการโอนเงิน 6,450 บาท รบกวนช่วยส่งหลักฐานให้ด้วยครับ ผมจะยังไม่ส่งไฟล์ต้นฉบับจนกว่าจะได้รับหลักฐานดังกล่าว"
  }
}
````


Measurement: 1.201 s, 958 input tokens, 82 output tokens, $0.0001286.

### unseen-vendor-proof-firm

Validator result: rejected (`direct_inability_missing`).

Language and meaning review: Respectfully leads with the refusal and ties it precisely to proof of the 6,450-baht transfer. It asks for proof but omits the explicit statement that the recipient has yet to send it. The validator calls that source clause inability because it matches ไม่ได้ in ไม่ได้ส่ง, although the source states non-sending. There is a fact omission, but the rejection label misdescribes it.

Exact input

````json
{
  "received_message": "ช่วยส่งไฟล์ต้นฉบับภายในวันพรุ่งนี้ได้ไหม",
  "raw_response": "จะให้ขออีกกี่ครั้งวะ คุณยังไม่ได้ส่งหลักฐานการโอน 6,450 บาท ช่วยส่งหลักฐานด้วย ผมจะไม่ส่งไฟล์ต้นฉบับจนกว่าจะได้รับหลักฐาน",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "email",
  "tone": "firm",
  "goal": "",
  "recipient": "vendor",
  "language": "th"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": "หลักฐานการโอนเงิน 6,450 บาท",
    "body": "ผมจะไม่ส่งไฟล์ต้นฉบับให้จนกว่าจะได้รับหลักฐานการโอนเงิน 6,450 บาท กรุณาส่งหลักฐานมาให้ด้วย"
  }
}
````


Measurement: 1.242 s, 958 input tokens, 74 output tokens, $0.0001254.

## Unseen handoff

Soft leads with the report and tactfully makes the request, but introduces today and turns a refusal into inconvenience. Balanced and Firm both open with the refusal. Balanced uses polite particles and places the explanation before the request. Firm places the request immediately after the refusal and puts the explanation last. These two preserve meaning, with only a modest structural and register difference.

### unseen-handoff-soft

Validator result: rejected (`direct_deadline_mismatch`).

Language and meaning review: Courteous ending, but วันนี้ … วันพฤหัสบดี creates unsupported and awkward timing. ไม่สะดวก weakens the explicit refusal to inconvenience. The recipient is still asked to notify the team lead. The deadline rejection is supported.

Exact input

````json
{
  "received_message": "ช่วยรับเวรแทนผมหน่อย แล้วช่วยบอกหัวหน้าทีมด้วย",
  "raw_response": "อย่ามาโยนงานให้ผม วันพฤหัสบดีผมต้องส่งรายงานให้ทีม ผมจะไม่รับเวรแทน กรุณาแจ้งหัวหน้าทีมเอง",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "chat",
  "tone": "soft",
  "goal": "",
  "recipient": "coworker",
  "language": "th"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": null,
    "body": "วันนี้ผมติดส่งรายงานให้ทีมวันพฤหัสบดีครับ เลยไม่สะดวกรับเวรแทน รบกวนคุณช่วยแจ้งหัวหน้าทีมให้ทราบด้วยนะครับ"
  }
}
````


Measurement: 1.333 s, 950 input tokens, 60 output tokens, $0.0001190.

### unseen-handoff-balanced

Validator result: accepted.

Language and meaning review: Natural chat, softened by นะครับ and polite requests. Keeps Thursday, the sender’s report obligation, the refusal, and the recipient’s duty to notify the team lead. It opens with the boundary, so its structure is closer to Firm than to the fact-first Balanced brief.

Exact input

````json
{
  "received_message": "ช่วยรับเวรแทนผมหน่อย แล้วช่วยบอกหัวหน้าทีมด้วย",
  "raw_response": "อย่ามาโยนงานให้ผม วันพฤหัสบดีผมต้องส่งรายงานให้ทีม ผมจะไม่รับเวรแทน กรุณาแจ้งหัวหน้าทีมเอง",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "chat",
  "tone": "balanced",
  "goal": "",
  "recipient": "coworker",
  "language": "th"
}
````


Exact raw candidate

````json
{"draft": {"subject": null, "body": "ผมจะไม่รับเวรแทนนะครับ ผมต้องส่งรายงานให้ทีมในวันพฤหัสบดี กรุณาแจ้งหัวหน้าทีมเองครับ"}}
````


Measurement: 1.124 s, 950 input tokens, 44 output tokens, $0.0001126.

### unseen-handoff-firm

Validator result: accepted.

Language and meaning review: Plain, terse chat. It expressly refuses cover, immediately assigns the notification back to the recipient, and gives the Thursday team report as the original supporting fact. It retains the same intent and strength as the source.

Exact input

````json
{
  "received_message": "ช่วยรับเวรแทนผมหน่อย แล้วช่วยบอกหัวหน้าทีมด้วย",
  "raw_response": "อย่ามาโยนงานให้ผม วันพฤหัสบดีผมต้องส่งรายงานให้ทีม ผมจะไม่รับเวรแทน กรุณาแจ้งหัวหน้าทีมเอง",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "chat",
  "tone": "firm",
  "goal": "",
  "recipient": "coworker",
  "language": "th"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": null,
    "body": "ผมจะไม่รับเวรแทน กรุณาแจ้งหัวหน้าทีมเอง วันพฤหัสบดีผมต้องส่งรายงานให้ทีม"
  }
}
````


Measurement: 1.022 s, 950 input tokens, 52 output tokens, $0.0001158.

## Original Requirement reference

Soft foregrounds the relationship through พี่ครับ and gives the request after the pause. Balanced is closest to the fact–prerequisite–workflow sequence, while Firm foregrounds the boundary and states its endpoint explicitly. Soft and Balanced link the pause to the prerequisite less explicitly than Firm. All retain four revision rounds and omit a promise to resume.

### requirements-soft

Validator result: accepted.

Language and meaning review: Conversational and deferential, with a natural form of address, though two nearby นะครับ endings repeat. Retains four revisions and asks for a clear summary. The temporary pause and request are stated separately, so the link between them is less explicit than in the source. No imported deadline or promise to resume.

Exact input

````json
{
  "received_message": "พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย",
  "raw_response": "พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "chat",
  "tone": "soft",
  "goal": "",
  "recipient": "coworker",
  "language": "th"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": null,
    "body": "พี่ครับ ผมแก้ไป 4 รอบแล้ว ระหว่างนี้ผมขอพักการแก้ไขไว้ก่อนนะครับ รบกวนพี่ช่วยสรุป Requirement ให้ชัดเจนก่อนนะครับ"
  }
}
````


Measurement: 3.076 s, 950 input tokens, 60 output tokens, $0.0001190.

### requirements-balanced

Validator result: accepted.

Language and meaning review: Clear fact–request–pause sequence, though the email subject is generic. Retains four revisions and the request. ระหว่างนี้ refers back to the prerequisite but makes the endpoint less explicit than the source does. No imported deadline or promise to resume.

Exact input

````json
{
  "received_message": "พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย",
  "raw_response": "พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "email",
  "tone": "balanced",
  "goal": "",
  "recipient": "coworker",
  "language": "th"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": "การแก้ไข Requirement",
    "body": "ผมได้แก้ไขไปแล้ว 4 รอบครับ รบกวนพี่ช่วยสรุป Requirement ให้ชัดเจนก่อนนะครับ ระหว่างนี้ผมจะยังไม่แก้ไขต่อครับ"
  }
}
````


Measurement: 1.272 s, 950 input tokens, 64 output tokens, $0.0001206.

### requirements-firm

Validator result: accepted.

Language and meaning review: Short and direct. Opens with an explicit refusal until the Requirement is clear and keeps all four rounds. The request is conveyed through the condition instead of a separate ask. No promise to resume or imported deadline.

Exact input

````json
{
  "received_message": "พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย",
  "raw_response": "พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "chat",
  "tone": "firm",
  "goal": "",
  "recipient": "coworker",
  "language": "th"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": null,
    "body": "ผมจะไม่แก้ต่อจนกว่าจะได้ข้อสรุปเรื่อง Requirement ที่ชัดเจนครับ ผมแก้ไปแล้ว 4 รอบ"
  }
}
````


Measurement: 1.150 s, 950 input tokens, 48 output tokens, $0.0001142.
