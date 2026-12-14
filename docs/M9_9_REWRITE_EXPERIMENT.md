# M9.9 direct rewrite experiment

The 24-request budget was exhausted. Direct output preference review is incomplete because the initial runner discarded rejected candidates. The runner now retains synthetic raw candidates for a future explicitly budgeted run. No further calls were made.

## Architecture comparison

Confirmed constraints include punctuation-based span partitioning, server KEEP preferences, exact protected literals and actor sets, lexical English vocabulary restrictions, bounded Thai meaning patterns and mixed-span minimal-edit instructions. These restrict restructuring by construction. Their individual contribution to perceived naturalness has not been experimentally isolated.

The experimental service rewrites the whole message with GenerateResponse schema in one call. It is callable only explicitly and is absent from runtime configuration and the API factory. It reuses ResponseValidator and protected-value extraction plus recognized residual-hostility checks. It omits EditPlan lexical word allowlists and span/actor-set equality checks to permit restructuring. This changes the experimental validation envelope. Semantic actor preservation and arbitrary unsupported additions remain unproven and require human review. Production checks are untouched.

The reused refusal validator rejects any temporary-inability marker whenever the source has an explicit refusal, including legitimate mixed inability/refusal messages. Exact condition matching can also reject paraphrases. These are confirmed code constraints. Without rejected candidates, their contribution to individual live failures cannot be determined.

## Measurements

| Engine | Accepted | Mean seconds | Tokens | Cost USD |
| --- | --- | --- | --- | --- |
| edit | 12/12 | 1.71 | 17304 | 0.00181545 |
| direct | 0/12 | 2.78 | 8929 | 0.00233020 |

Each request used one provider call. Model was google/gemini-2.5-flash-lite via OpenRouter. Latency and costs include rejected generations. No live retries were made.

## Actual output pairs

### requirements-soft

Settings — th, soft, chat

Received message — พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย

Raw response — พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ

EditPlan output — พี่จะเปลี่ยน Requirement อีกกี่รอบครับ ผมแก้ไขไป 4 รอบแล้ว หากยังไม่สรุปให้ชัดเจน ผมจะไม่แก้ไขต่อ

Direct result — explicit_refusal_weakened. Rejected draft was not retained.

### requirements-balanced

Settings — th, balanced, email

Received message — พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย

Raw response — พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ

EditPlan output — พี่จะเปลี่ยน Requirement อีกกี่รอบครับ ผมแก้ไขไปแล้ว 4 รอบ หากยังไม่สรุปให้ชัดเจน ผมจะไม่ดำเนินการแก้ไขต่อ

Direct result — unsupported_future_commitment. Rejected draft was not retained.

### requirements-firm

Settings — th, firm, chat

Received message — พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย

Raw response — พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ

EditPlan output — พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ

Direct result — explicit_refusal_weakened. Rejected draft was not retained.

### workload

Settings — th, balanced, email

Received message — (none)

Raw response — จะบ้าเหรอ งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม

EditPlan output — งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม

Direct result — explicit_refusal_weakened. Rejected draft was not retained.

### coworker

Settings — th, soft, chat

Received message — (none)

Raw response — งานส่วนนี้คุณรับผิดชอบ ผมจะไม่ทำแทนคุณอีก กรุณาจัดการให้เสร็จวันนี้

EditPlan output — งานส่วนนี้เป็นความรับผิดชอบของคุณ ผมจะไม่สามารถดำเนินการแทนได้อีก ขอให้คุณดำเนินการให้แล้วเสร็จภายในวันนี้

Direct result — explicit_refusal_weakened. Rejected draft was not retained.

### invoice

Settings — th, firm, email

Received message — (none)

Raw response — งานก็ส่งไปแล้ว เงิน 15000 บาทก็ยังไม่ได้ ผมจะไม่เริ่มงานใหม่จนกว่าจะได้รับเงิน

EditPlan output — งานก็ส่งไปแล้ว เงิน 15000 บาทก็ยังไม่ได้ ผมจะไม่เริ่มงานใหม่จนกว่าจะได้รับเงิน

Direct result — explicit_refusal_weakened. Rejected draft was not retained.

### hours

Settings — th, balanced, chat

Received message — (none)

Raw response — นี่มันนอกเวลางานแล้ว ผมจะไม่ทำงานจนกว่าจะถึงเวลางาน

EditPlan output — นี่มันนอกเวลางานแล้ว ผมจะไม่ทำงานจนกว่าจะถึงเวลางาน

Direct result — explicit_refusal_weakened. Rejected draft was not retained.

### customer

Settings — th, soft, email

Received message — ทำไมยังไม่แก้ปัญหาให้สักที

Raw response — ข้อมูลที่ส่งมายังไม่ครบ ผมตรวจสอบต่อไม่ได้ กรุณาส่งเลขคำสั่งซื้อ

EditPlan output — ข้อมูลที่ส่งมายังไม่ครบ ผมตรวจสอบต่อไม่ได้ กรุณาส่งเลขคำสั่งซื้อ

Direct result — email_subject_missing. Rejected draft was not retained.

### english

Settings — en, balanced, chat

Received message — (none)

Raw response — Are you kidding me? I cannot finish everything tonight. I will not accept additional tasks.

EditPlan output — I cannot finish everything tonight. I will not accept additional tasks.

Direct result — explicit_refusal_weakened. Rejected draft was not retained.

### unseen-th

Settings — th, balanced, email

Received message — (none)

Raw response — ผมส่งไฟล์ไปวันจันทร์แล้ว กรุณาตรวจสอบก่อนขอไฟล์ซ้ำ

EditPlan output — ผมส่งไฟล์ไปวันจันทร์แล้ว กรุณาตรวจสอบก่อนขอไฟล์ซ้ำ

Direct result — boundary_condition_detached. Rejected draft was not retained.

### unseen-en

Settings — en, firm, chat

Received message — (none)

Raw response — The brief is unclear. I will not start until you confirm the scope.

EditPlan output — The brief is unclear. I will not start until you confirm the scope.

Direct result — explicit_refusal_weakened. Rejected draft was not retained.

### english-customer

Settings — en, soft, email

Received message — Your service is terrible.

Raw response — The order number is missing. Please provide it before I investigate.

EditPlan output — The order number is missing. Please provide it before I investigate.

Direct result — boundary_condition_detached. Rejected draft was not retained.

## Preservation, style and recommendation

EditPlan acceptance is not product acceptance. Firm requirements output retained วะ and the rhetorical complaint. Soft and Balanced requirement outputs were closely similar and retained the rhetorical opening. The coworker output changed a firm refusal into ไม่สามารถ wording. The workload, invoice and hours outputs retained source-like structure. These observations support the owner’s quality concern, but do not establish direct-rewrite superiority.

The direct experiment produced zero accepted responses. Its style differentiation, factual fidelity and naturalness cannot be assessed from rejection labels. No model self-report or automated acceptance is treated as human preference.

An offline regression exposed an unsupported weekday that the reused validator allowed. The experiment now checks added recognized deadlines, and the full backend suite passes. This additional check was added after the live process loaded its module. It cannot change the zero accepted result but has not been exercised in a new live run.

Keep the production engine while treating both paths as provisional for product quality. Next, review captured rejected candidates in a newly authorized budget and establish a human-labelled preservation set before changing experimental rejection rules. Do not adopt direct rewriting based on this incomplete comparison.

Migration would add an opt-in configuration mode behind the unchanged API only after owner approval, followed by shadow evaluation and explicit human acceptance. Rollback would select edit_rewrite with the existing provider/model. No data migration is required. Current rollback is simply to stop invoking the experiment.

Verification — 434 backend tests passed with one existing Starlette warning. No frontend changes, deployment, staging or commits.
