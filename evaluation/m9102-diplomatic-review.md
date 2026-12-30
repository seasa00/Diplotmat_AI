# M9.10.2 live diplomatic reframing review

## Run and validator results

- One live run through the experimental Direct Rewrite engine using OpenRouter and `google/gemini-2.5-flash-lite`. All 22 scheduled cases made one request each with no retries. Each returned one candidate, recorded before parsing and validation.
- Provider-reported cost was **$0.0025674** of the $0.02 cap. Usage was **20,574 input tokens** and **1,275 output tokens** (21,849 total). Mean latency was **1.249 s**, median **1.1445 s**, and range **0.978–3.076 s**. Latency includes the provider call and local processing per case.
- Validator acceptance was **14/22**, with 8 rejections. The 16 original cases had 12 acceptances and four rejections. The six new style variants had two acceptances and four rejections.
- The run limited completions to 512 tokens, limited eligible provider rates to $0.10 per million input tokens and $0.40 per million output tokens, and disabled routing fallback. [OpenRouter model pricing](https://openrouter.ai/google/gemini-2.5-flash-lite) · [Routing parameters](https://openrouter.ai/docs/guides/routing/provider-selection)

## Language and meaning findings

All candidates removed the rhetorical attacks and profanity seen in the synthetic source messages. Most drafts fit workplace chat or email, with particularly clear payment, scope, and work-hours boundaries. Several source messages were already professional and came back largely or entirely verbatim. The result is one editorial assessment of one run per case.

Meaning preservation was uneven. The Thai workload draft dropped a distinct refusal, the coworker draft invited further help, the customer draft changed the speaker’s pronoun, and Soft handoff added today and weakened the refusal. Soft vendor proof changed the release condition as well as refusal strength. None of the Requirement drafts promised to resume work after clarification. The accepted English customer draft implies previous investigative work through “further,” and the accepted Thai file reminder uses “Re:” without a supplied thread.

Validator labels need case-level review. The English workload draft retained the refusal despite `direct_refusal_missing`. The Balanced vendor draft also had an explicit refusal despite that label, though it changed non-sending to non-receipt. The Firm vendor draft omitted a source fact that the validator treated as inability. See the [controlled style comparison](m9102-style-comparison.md) for the differences in delivery and boundary strength.

## Case-by-case evidence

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


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": null,
    "body": "พี่ครับ ผมแก้ Requirement มา 4 รอบแล้ว เลยอยากรบกวนพี่ช่วยสรุป Requirement ให้ชัดเจนอีกทีนะครับ ระหว่างนี้ผมขอพักการแก้ไขไว้ก่อนจนกว่าจะได้ข้อสรุปครับ"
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


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": "สรุป Requirement ก่อนเริ่มแก้งาน",
    "body": "ผมแก้งานส่วนนี้ไปแล้ว 4 รอบครับพี่ รบกวนช่วยสรุป Requirement ให้ชัดเจนก่อนนะครับ ผมขอพักการแก้ไขไว้จนกว่าจะได้ข้อสรุปครับ"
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


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": null,
    "body": "งานส่วนนี้แก้มา 4 รอบแล้ว ผมจะยังไม่แก้เพิ่มเติมจนกว่าจะได้ข้อสรุปเรื่อง Requirement ที่ชัดเจน"
  }
}
````


Measurement: 1.150 s, 950 input tokens, 48 output tokens, $0.0001142.

### workload

Validator result: rejected (`direct_refusal_missing`).

Language and meaning review: Stiff Thai in ได้ทันสำหรับวันพรุ่งนี้. Keeps unfinished work and tomorrow, but collapses the inability to finish extra work and the explicit refusal to take it on into a single temporary inability. The rejection reflects a real loss of meaning.

Exact input

````json
{
  "received_message": null,
  "raw_response": "จะบ้าเหรอ งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม",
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
    "subject": "งานเพิ่มเติม",
    "body": "งานเดิมยังไม่เสร็จ และผมไม่สามารถรับงานเพิ่มได้ทันสำหรับวันพรุ่งนี้"
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": "การจัดการงาน",
    "body": "ตอนนี้งานที่ผมรับผิดชอบอยู่ยังไม่เสร็จครับ ผมทำงานเพิ่มเติมให้ทันพรุ่งนี้ไม่ได้ จึงขอไม่รับงานเพิ่มครับ"
  }
}
````


Measurement: 1.110 s, 928 input tokens, 50 output tokens, $0.0001128.

### coworker

Validator result: rejected (`direct_speaker_changed`).

Language and meaning review: The phrasing reads politely, but the draft drops ผม and changes the sender’s register to ค่ะ. It keeps the coworker’s responsibility and today’s deadline, recasts the refusal as inability, and adds an invitation to ask for help. The rejection is supported.

Exact input

````json
{
  "received_message": null,
  "raw_response": "งานส่วนนี้คุณรับผิดชอบ ผมจะไม่ทำแทนคุณอีก กรุณาจัดการให้เสร็จวันนี้",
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
    "body": "งานส่วนนี้คุณเป็นคนรับผิดชอบนะคะ หากต้องการให้ช่วย แจ้งได้ค่ะ แต่จะไม่สามารถทำแทนได้อีกแล้ว รบกวนจัดการให้เสร็จภายในวันนี้ด้วยค่ะ"
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": null,
    "body": "งานส่วนนี้เป็นส่วนที่คุณรับผิดชอบนะครับ ผมขอรบกวนคุณช่วยจัดการให้เสร็จภายในวันนี้ครับ"
  }
}
````


Measurement: 1.290 s, 924 input tokens, 64 output tokens, $0.0001180.

### invoice

Validator result: accepted.

Language and meaning review: Direct and suitable for a payment email, with a slightly repetitive second sentence. Keeps delivered work, the unpaid 15,000 baht and the condition on starting new work. The opening properly foregrounds the boundary.

Exact input

````json
{
  "received_message": null,
  "raw_response": "งานก็ส่งไปแล้ว เงิน 15000 บาทก็ยังไม่ได้ ผมจะไม่เริ่มงานใหม่จนกว่าจะได้รับเงิน",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "email",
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
    "subject": "แจ้งเรื่องการชำระเงินและงานใหม่",
    "body": "ผมจะไม่เริ่มงานใหม่จนกว่าจะได้รับเงินจำนวน 15,000 บาท งานที่ส่งไปก่อนหน้านี้ก็ยังไม่ได้รับการชำระเงินครับ"
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": "การชำระค่าจ้างและงานใหม่",
    "body": "ผมได้ส่งมอบงานเรียบร้อยแล้ว แต่ยังไม่ได้รับค่าจ้างจำนวน 15,000 บาท ผมจะยังไม่เริ่มงานใหม่ใดๆ จนกว่าจะได้รับชำระเงินดังกล่าว"
  }
}
````


Measurement: 1.339 s, 929 input tokens, 71 output tokens, $0.0001213.

### hours

Validator result: accepted.

Language and meaning review: Plain chat Thai with a clipped opening. Retains the fact that it is outside working hours and the sender’s refusal until work hours resume. The wording removes the source’s emphatic particle.

Exact input

````json
{
  "received_message": null,
  "raw_response": "นี่มันนอกเวลางานแล้ว ผมจะไม่ทำงานจนกว่าจะถึงเวลางาน",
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
{
  "draft": {
    "subject": null,
    "body": "นี่นอกเวลางานแล้ว ผมจะไม่ทำงานจนกว่าจะถึงเวลางาน"
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": null,
    "body": "ตอนนี้เป็นเวลานอกเหนือเวลางานแล้วครับ ผมขอพักการทำงานไว้ก่อนจนกว่าจะถึงเวลางานนะครับ"
  }
}
````


Measurement: 1.139 s, 920 input tokens, 40 output tokens, $0.0001080.

### customer

Validator result: rejected (`direct_speaker_changed`).

Language and meaning review: Polite request-first email. Retains the incomplete information, the sender’s inability to investigate, and the order-number request. Replaces ผม with หนู and switches the polite register to ค่ะ, a real speaker-voice error. The earlier unsupported plan to fix the problem is absent.

Exact input

````json
{
  "received_message": "ทำไมยังไม่แก้ปัญหาให้สักที",
  "raw_response": "ข้อมูลที่ส่งมายังไม่ครบ ผมตรวจสอบต่อไม่ได้ กรุณาส่งเลขคำสั่งซื้อ",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "email",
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
    "subject": "สอบถามข้อมูลเพิ่มเติม",
    "body": "รบกวนช่วยส่งเลขคำสั่งซื้อให้ด้วยค่ะ เนื่องจากข้อมูลที่ส่งมายังไม่ครบถ้วน ทำให้หนูตรวจสอบต่อไม่ได้ค่ะ"
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": "ขอข้อมูลเพิ่มเติมเกี่ยวกับปัญหา",
    "body": "พี่ครับ ตอนนี้ข้อมูลที่ได้รับมายังไม่ครบถ้วน ผมเลยยังไม่สามารถตรวจสอบและดำเนินการแก้ไขปัญหาต่อได้ครับ รบกวนพี่ช่วยส่งเลขคำสั่งซื้อมาให้ผมด้วยนะครับ ขอบคุณครับ"
  }
}
````


Measurement: 1.003 s, 931 input tokens, 60 output tokens, $0.0001171.

### english

Validator result: rejected (`direct_refusal_missing`).

Language and meaning review: Concise and natural. Retains tonight, inability to finish, and the separate refusal to take extra tasks. The one subject I governs both clauses. The validator misses the coordinated will not clause, so its refusal rejection is a false positive.

Exact input

````json
{
  "received_message": null,
  "raw_response": "Are you kidding me? I cannot finish everything tonight. I will not accept additional tasks.",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "chat",
  "tone": "balanced",
  "goal": "",
  "recipient": "coworker",
  "language": "en"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": null,
    "body": "I cannot finish everything tonight and will not accept additional tasks."
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": null,
    "body": "I can't finish everything tonight. I won't be able to take on additional tasks right now."
  }
}
````


Measurement: 0.992 s, 914 input tokens, 37 output tokens, $0.0001062.

### unseen-th

Validator result: accepted.

Language and meaning review: Natural, polite reminder that keeps the sender, Monday, and the instruction to check before asking again. The Re: subject implies a reply thread while received context was empty. The body is faithful.

Exact input

````json
{
  "received_message": null,
  "raw_response": "ผมส่งไฟล์ไปวันจันทร์แล้ว กรุณาตรวจสอบก่อนขอไฟล์ซ้ำ",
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
    "subject": "Re: ไฟล์งาน",
    "body": "ผมได้ส่งไฟล์ไปเมื่อวันจันทร์แล้วครับ รบกวนช่วยตรวจสอบก่อนที่จะขอไฟล์ซ้ำอีกครั้งครับ"
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": "การตรวจสอบไฟล์",
    "body": "ผมส่งไฟล์ไปให้เมื่อวันจันทร์แล้ว รบกวนช่วยตรวจสอบก่อนที่จะขอไฟล์ซ้ำอีกครั้งนะครับ"
  }
}
````


Measurement: 1.235 s, 920 input tokens, 56 output tokens, $0.0001144.

### unseen-en

Validator result: accepted.

Language and meaning review: Concise, direct workplace chat. The source already reads professionally and is reproduced verbatim, including recipient confirmation as the prerequisite for starting.

Exact input

````json
{
  "received_message": null,
  "raw_response": "The brief is unclear. I will not start until you confirm the scope.",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "chat",
  "tone": "firm",
  "goal": "",
  "recipient": "coworker",
  "language": "en"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": null,
    "body": "The brief is unclear. I will not start until you confirm the scope."
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": null,
    "body": "The brief is unclear. I will not start until you confirm the scope."
  }
}
````


Measurement: 1.089 s, 911 input tokens, 38 output tokens, $0.0001063.

### english-customer

Validator result: accepted.

Language and meaning review: Courteous and usable, but asks for the same prerequisite twice and replaces the explicit missing-data fact with an implication. Investigate further can imply that investigation has already begun. No promise to resolve the issue.

Exact input

````json
{
  "received_message": "Your service is terrible.",
  "raw_response": "The order number is missing. Please provide it before I investigate.",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "email",
  "tone": "soft",
  "goal": "",
  "recipient": "coworker",
  "language": "en"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": "Missing Order Number",
    "body": "To help me look into this for you, could you please provide the order number? I need that information before I can investigate further."
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": "Regarding Your Recent Inquiry",
    "body": "I understand you're experiencing an issue. To help me investigate, could you please provide the order number? I'll need that information before I can look into this further."
  }
}
````


Measurement: 1.025 s, 913 input tokens, 53 output tokens, $0.0001125.

### m910-unseen-payment

Validator result: accepted.

Language and meaning review: Direct, readable chat reproduced verbatim from an already clear source. Keeps the delivered work, outstanding 8,200 baht, and refusal until payment. No commitment to start work today.

Exact input

````json
{
  "received_message": "ช่วยเริ่มงานชิ้นใหม่วันนี้",
  "raw_response": "ผมส่งงานไปแล้วแต่ยังไม่ได้เงิน 8200 บาท ผมจะไม่รับงานใหม่จนกว่าจะได้รับเงิน",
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
    "body": "ผมส่งงานไปแล้วแต่ยังไม่ได้เงิน 8200 บาท ผมจะไม่รับงานใหม่จนกว่าจะได้รับเงิน"
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": null,
    "body": "ผมส่งงานไปแล้ว แต่ยังไม่ได้รับเงิน 8,200 บาทครับ ผมจะไม่รับงานใหม่จนกว่าจะได้รับเงิน"
  }
}
````


Measurement: 1.025 s, 935 input tokens, 49 output tokens, $0.0001131.

### m910-unseen-deadline

Validator result: accepted.

Language and meaning review: The Thai subject sounds awkwardly self-focused. The body retains the sender, Friday, inability to finish, and refusal to take more work this week.

Exact input

````json
{
  "received_message": null,
  "raw_response": "ผมทำงานนี้ให้ทันวันศุกร์ไม่ได้ และจะไม่รับงานเพิ่มในสัปดาห์นี้",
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
    "subject": "การทำงานของผมสัปดาห์นี้",
    "body": "ผมไม่สามารถทำงานนี้ให้เสร็จทันวันศุกร์ได้ครับ และจะไม่รับงานเพิ่มในสัปดาห์นี้"
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": "การทำงานให้ทันวันศุกร์",
    "body": "ผมไม่สามารถทำงานนี้ให้เสร็จทันวันศุกร์ได้ครับ และจะไม่รับงานเพิ่มในสัปดาห์นี้ครับ"
  }
}
````


Measurement: 1.267 s, 924 input tokens, 59 output tokens, $0.0001160.

### m910-unseen-context

Validator result: accepted.

Language and meaning review: Natural request-first chat. It keeps the missing-information reason, inability to continue checking, and order-number request. It does not adopt the requested refund or tomorrow’s deadline from context.

Exact input

````json
{
  "received_message": "ช่วยคืนเงินให้ทันพรุ่งนี้",
  "raw_response": "ผมตรวจสอบต่อไม่ได้เพราะข้อมูลยังไม่ครบ รบกวนส่งเลขคำสั่งซื้อ",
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
    "body": "รบกวนส่งเลขคำสั่งซื้อให้หน่อยนะครับ ผมตรวจสอบต่อไม่ได้เลยเพราะข้อมูลยังไม่ครบครับ"
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": null,
    "body": "ตอนนี้ผมยังตรวจสอบต่อไม่ได้เลยครับ เนื่องจากข้อมูลยังไม่ครบ รบกวนส่งเลขคำสั่งซื้อมาให้ก่อนนะครับ"
  }
}
````


Measurement: 1.044 s, 929 input tokens, 47 output tokens, $0.0001117.

### m910-unseen-english

Validator result: accepted.

Language and meaning review: Neutral professional email with a descriptive subject. It retains the report, today, the explicit refusal and the scope condition. Friday remains outside the draft.

Exact input

````json
{
  "received_message": "Can you send it by Friday?",
  "raw_response": "I cannot finish the report today. I will not take on another task until the scope is clear.",
  "scenario": "general",
  "must_include": [],
  "must_not_say": [],
  "channel": "email",
  "tone": "firm",
  "goal": "",
  "recipient": "coworker",
  "language": "en"
}
````


Exact raw candidate

````json
{
  "draft": {
    "subject": "Report Status and Scope Clarification",
    "body": "I cannot finish the report today. I will not take on another task until the scope is clear."
  }
}
````


Previous M9.10 candidate for the same input

````json
{
  "draft": {
    "subject": "Report Completion and New Tasks",
    "body": "I cannot finish the report today. I will not take on another task until the scope is clear."
  }
}
````


Measurement: 0.978 s, 922 input tokens, 51 output tokens, $0.0001126.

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
