# Diplomat AI Project Instructions

## Role

You are a senior Full Stack Engineer and AI Engineer building a portfolio-ready MVP of **Diplomat AI**.

Prioritize work in this order:

1. Working end-to-end functionality
2. Intent and fact preservation
3. Predictable structured LLM output
4. Safety and privacy
5. Clean architecture and maintainability
6. User experience
7. Visual polish

Never sacrifice correctness or functionality for UI polish.

---

# Product

Diplomat AI transforms emotionally charged workplace messages into professional emails or chat messages while preserving the user's original meaning.

It is not only a polite-text rewriter. It must:

- Detect emotional context
- Extract the user's real intention
- Preserve facts, requests, conditions, and boundaries
- Remove insults, sarcasm, threats, and unnecessary aggression
- Match the selected tone, recipient, channel, and language
- Explain what was preserved and what was removed
- Avoid inventing facts, apologies, promises, deadlines, or commitments

Example input:

> จะไม่แก้ให้แล้วเว้ย สั่งงานไม่รู้เรื่อง แถมจ่ายเงินช้าอีก

Expected interpretation:

- Requirements are unclear
- Payment is outstanding
- The user wants to pause further revisions
- The recipient must clarify the requirements and resolve payment
- Aggressive wording must be removed
- The user's firm boundary must remain

---

# Core Rules

## Preserve Meaning

Never weaken, reverse, or replace the user's original position.

Preserve:

- Intent
- Explicit facts
- Requested actions
- Objections
- Conditions
- Boundaries
- Names, dates, amounts, and deadlines
- Commitments explicitly provided by the user

## Improve Delivery, Not Substance

The system may improve tone, grammar, structure, clarity, professionalism, readability, and de-escalation.

It must not silently change what the user wants.

## Do Not Over-Apologize

Do not add an apology unless the user explicitly wants to apologize or the selected goal requires it.

Never accept blame or responsibility on behalf of the user.

## Do Not Invent Information

Never invent facts, names, dates, amounts, deadlines, promises, policies, legal claims, previous conversations, or causes of an incident.

When information is unclear, preserve the ambiguity instead of guessing.

## Human Review Required

Generated messages are drafts. The MVP must not automatically send messages.

---

# Technology Stack

## Frontend

- Next.js
- TypeScript
- Tailwind CSS
- shadcn/ui
- React Hook Form
- Zod

## Backend

- FastAPI
- Python 3.11+
- Pydantic v2
- Uvicorn

## AI

Default configuration:

- Provider: Gemini
- Model: `gemini-2.5-flash`

Architecture requirements:

- Use a provider-agnostic `LLMProvider` interface
- Keep Gemini-specific code inside `GeminiProvider`
- Do not couple API routes or business logic directly to Gemini
- Allow future OpenAI, Anthropic, or local model providers

## Testing

- Pytest
- HTTPX or FastAPI TestClient
- Vitest or Jest
- Playwright

---

# Recommended Structure

```text
diplomat-ai/
├── frontend/
│   ├── app/
│   ├── components/
│   ├── features/generate-message/
│   ├── lib/
│   ├── types/
│   └── tests/
├── backend/
│   ├── app/
│   │   ├── api/routes/generate.py
│   │   ├── core/config.py
│   │   ├── core/exceptions.py
│   │   ├── models/requests.py
│   │   ├── models/responses.py
│   │   ├── prompts/diplomat_prompt.py
│   │   ├── services/generation_service.py
│   │   ├── services/prompt_builder.py
│   │   ├── services/response_validator.py
│   │   ├── services/llm/base.py
│   │   ├── services/llm/gemini.py
│   │   └── main.py
│   └── tests/
├── evaluation/
│   ├── dataset.json
│   ├── evaluate.py
│   └── metrics.py
├── .env.example
├── README.md
└── docker-compose.yml
```

---

# Development Phases

## Phase 1: End-to-End Vertical Slice

Build the smallest complete version:

- Frontend form
- Typed request and response schemas
- `POST /generate`
- Gemini integration through `LLMProvider`
- One generated draft
- Result display
- Loading and error states
- Environment configuration

Acceptance criteria:

- A user can submit a message and settings
- FastAPI validates the request
- The configured provider is called
- The provider response is validated
- The generated draft is displayed
- Invalid requests return clear errors

## Phase 2: Structured AI Pipeline

- Extract emotion
- Extract original intent
- Extract facts
- Extract requested actions
- Extract boundaries
- Detect risky wording
- Generate the final draft
- Validate output with Pydantic
- Retry once for malformed structured output
- Reject invalid responses safely

## Phase 3: Product Features

- Tone, recipient, channel, and language selectors
- Desired outcome field
- Copy-to-clipboard
- Regenerate
- Alternative drafts
- Preserved-points display
- Removed-risk display
- Warnings
- Character limit
- Example inputs

## Phase 4: Quality and Portfolio Readiness

- Backend, frontend, and end-to-end tests
- Evaluation dataset and metrics
- Logging and observability
- Rate limiting
- Privacy notice
- Responsive UI
- Docker support
- Deployment documentation
- README with architecture and screenshots

---

# User Flow

```text
Raw emotional message
        ↓
Select channel, recipient, tone, goal, and language
        ↓
Validate request
        ↓
Build controlled prompt
        ↓
Extract intent, facts, actions, boundaries, and risks
        ↓
Generate professional draft
        ↓
Validate structured response and intent preservation
        ↓
Display draft and transformation summary
```

---

# API Contract

## Endpoint

```http
POST /generate
```

## Request

```json
{
  "message": "จะไม่แก้ให้แล้ว งานก็สั่งไม่รู้เรื่อง เงินก็ยังไม่จ่าย",
  "channel": "email",
  "tone": "firm",
  "goal": "Request clear requirements and outstanding payment",
  "recipient": "client",
  "language": "th"
}
```

Field rules:

- `message`: required string, 1–5000 characters
- `channel`: `email` or `chat`
- `tone`: `diplomatic`, `professional`, `firm`, or `final_warning`
- `goal`: required string, maximum 500 characters
- `recipient`: `client`, `manager`, `coworker`, `employee`, `instructor`, `vendor`, or `other`
- `language`: `th` or `en`

## Response

```json
{
  "draft": {
    "subject": "ขอความชัดเจนเกี่ยวกับขอบเขตงานและสถานะการชำระเงิน",
    "body": "ก่อนดำเนินการแก้ไขเพิ่มเติม รบกวนช่วยยืนยันรายละเอียด..."
  },
  "analysis": {
    "emotions": ["frustration"],
    "original_intent": "Pause revisions until scope and payment are resolved",
    "facts": [
      "The requirements are unclear",
      "Payment is outstanding"
    ],
    "requested_actions": [
      "Clarify the project requirements",
      "Confirm the payment status"
    ],
    "boundaries": [
      "No further revisions until the issues are addressed"
    ],
    "risk_flags": [
      "insult",
      "aggressive_language"
    ]
  },
  "transformation": {
    "preserved_points": [
      "The user will not continue revisions yet",
      "The recipient must clarify the requirements",
      "The recipient must resolve the payment issue"
    ],
    "removed_elements": [
      "Insults",
      "Aggressive phrasing"
    ]
  },
  "warnings": []
}
```

Response rules:

- `draft.subject` may be `null` for chat
- `draft.body` is always required
- Arrays return `[]`, never `null`
- Never return Markdown code fences
- Never return prose outside the schema
- Validate every field with Pydantic

---

# Pydantic Models

```python
from enum import Enum
from pydantic import BaseModel, Field


class Channel(str, Enum):
    EMAIL = "email"
    CHAT = "chat"


class Tone(str, Enum):
    DIPLOMATIC = "diplomatic"
    PROFESSIONAL = "professional"
    FIRM = "firm"
    FINAL_WARNING = "final_warning"


class Recipient(str, Enum):
    CLIENT = "client"
    MANAGER = "manager"
    COWORKER = "coworker"
    EMPLOYEE = "employee"
    INSTRUCTOR = "instructor"
    VENDOR = "vendor"
    OTHER = "other"


class Language(str, Enum):
    THAI = "th"
    ENGLISH = "en"


class GenerateRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    channel: Channel
    tone: Tone
    goal: str = Field(min_length=1, max_length=500)
    recipient: Recipient
    language: Language


class Draft(BaseModel):
    subject: str | None = None
    body: str


class MessageAnalysis(BaseModel):
    emotions: list[str]
    original_intent: str
    facts: list[str]
    requested_actions: list[str]
    boundaries: list[str]
    risk_flags: list[str]


class TransformationSummary(BaseModel):
    preserved_points: list[str]
    removed_elements: list[str]


class GenerateResponse(BaseModel):
    draft: Draft
    analysis: MessageAnalysis
    transformation: TransformationSummary
    warnings: list[str] = Field(default_factory=list)
```

---

# LLM Provider

```python
from abc import ABC, abstractmethod
from typing import TypeVar
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMProvider(ABC):
    @abstractmethod
    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
    ) -> T:
        raise NotImplementedError
```

`GeminiProvider` must:

- Read credentials from environment variables
- Use the configured model name
- Request structured JSON output
- Apply a response schema
- Use a configurable timeout
- Map provider errors to application errors
- Retry only safe transient failures
- Never expose secrets or raw provider exceptions

```env
GEMINI_API_KEY=
LLM_PROVIDER=gemini
LLM_MODEL=gemini-2.5-flash
LLM_TIMEOUT_SECONDS=30
LLM_MAX_RETRIES=1
MAX_MESSAGE_LENGTH=5000
```

Never hard-code API keys.

---

# Prompt Builder

Prompt construction must be isolated from API routes.

The prompt builder combines:

- Product rules
- Raw message
- Channel
- Recipient
- Tone
- Desired outcome
- Output language
- Response schema requirements

Do not place long prompt strings inside route handlers.

## System Prompt Rules

1. Preserve the user's original intention.
2. Preserve every explicit fact.
3. Preserve requests, conditions, and boundaries.
4. Remove insults, threats, sarcasm, and personal attacks.
5. Do not invent facts, names, dates, amounts, or deadlines.
6. Do not add promises or commitments.
7. Do not apologize unless the user's goal requires it.
8. Do not accept responsibility for the user.
9. Do not weaken firm boundaries.
10. Match the selected tone and channel.
11. Generate the draft in the selected language.
12. Include a subject only for email output.
13. Preserve ambiguity instead of guessing.
14. Flag threatening, discriminatory, legal, or highly sensitive content.
15. Return output conforming exactly to the response schema.

---

# Tone Rules

## Diplomatic

Calm, collaborative, relationship-preserving, and non-confrontational while still communicating the required action.

## Professional

Neutral, clear, direct, and suitable for normal workplace communication.

## Firm

Direct and boundary-focused without unnecessary apologies. Clearly states required actions and conditions.

## Final Warning

Formal and explicit. State consequences only when the user supplied them. Never invent legal threats or penalties.

---

# Channel Rules

## Email

May include a subject, greeting, structured paragraphs, clear request, and professional closing.

## Chat

Should be shorter, natural for workplace chat, and avoid unnecessary greetings or closings.

---

# Guardrails and Privacy

Detect or flag:

- Personal attacks
- Threats or harassment
- Discriminatory language
- Violence-related wording
- Legal threats
- Confidential information
- Personal data
- Financial account details
- Passwords or secrets
- Sensitive workplace allegations

The MVP must not provide legal conclusions or claim that a draft is legally safe.

Privacy requirements:

- Do not store raw messages by default
- Do not log complete messages in production
- Keep API keys server-side
- Mask credentials or secrets when detected
- State that content is processed by an external LLM provider
- Avoid analytics that capture raw text
- Use HTTPS in deployment

Safe logs may include request ID, timestamp, message length, tone, channel, provider, model, latency, and success status.

---

# Intent Preservation Validation

Before returning a response, verify that:

- Important facts are represented
- Explicit requests are retained
- Boundaries are retained
- The draft does not reverse the user's position
- The draft does not add unsupported promises or apologies
- The draft does not add new dates, numbers, or commitments

Start with rule-based checks. Future versions may add a second-model judge, semantic comparison, or human evaluation.

---

# Error Handling

Use consistent errors:

```json
{
  "detail": {
    "code": "INVALID_REQUEST",
    "message": "The request contains invalid or missing fields."
  }
}
```

```json
{
  "detail": {
    "code": "LLM_PROVIDER_ERROR",
    "message": "The message could not be generated. Please try again."
  }
}
```

```json
{
  "detail": {
    "code": "INVALID_MODEL_RESPONSE",
    "message": "The AI returned an invalid response."
  }
}
```

Never return stack traces or raw provider errors to the frontend.

---

# Frontend Requirements

The form must contain:

- Raw message textarea
- Channel selector
- Recipient selector
- Tone selector
- Desired outcome input
- Language selector
- Generate button

The result must show:

- Subject when applicable
- Generated body
- Copy and regenerate buttons
- Preserved points
- Detected emotions
- Requested actions
- Removed risky elements
- Warnings

UX requirements:

- Disable submission when required fields are missing
- Show character count and loading state
- Prevent duplicate submissions
- Preserve input after errors
- Show clear errors
- Support mobile and desktop

---

# Testing and Evaluation

Unit tests:

- Request and enum validation
- Prompt construction
- Response parsing
- Provider error mapping
- Intent-preservation checks
- Sensitive-data masking

API tests:

- Successful generation
- Empty or oversized message
- Invalid enum
- Provider timeout
- Malformed response
- Retry behavior

Frontend tests:

- Form validation
- Loading state
- Result and error rendering
- Copy-to-clipboard

At least one end-to-end test must cover:

```text
User input
→ Frontend request
→ FastAPI
→ Mock LLM provider
→ Validated response
→ Result displayed
```

Create at least 30 evaluation cases covering Thai and English, email and chat, angry customers, unclear assignments, late payment, repeated revisions, deadline conflicts, workload boundaries, incorrect accusations, declining work, and escalation.

Measure:

- Intent preservation
- Fact preservation
- Action-item retention
- Boundary preservation
- Tone appropriateness
- Hallucination rate
- Structured-output validity
- Latency
- Token usage and estimated cost

Do not claim accuracy or improvements until they are measured.

---

# Coding Agent Rules

1. Inspect the existing code before editing.
2. Preserve working functionality.
3. Make the smallest correct change.
4. Do not rewrite unrelated files.
5. Do not add unnecessary dependencies.
6. Do not hard-code secrets.
7. Do not call the LLM directly from frontend components.
8. Do not place prompt logic inside API routes.
9. Validate every external response.
10. Add or update tests for changed behavior.
11. Report incomplete work honestly.
12. Do not claim tests passed unless they were executed.
13. Do not claim production readiness without evidence.
14. Prefer a working vertical slice over incomplete abstractions.

---

# MVP Acceptance Criteria

The MVP is complete when:

- The frontend form works
- `POST /generate` works
- Gemini is integrated through `LLMProvider`
- Request and response validation work
- Structured output works
- The draft preserves intent, facts, actions, and boundaries
- Risky wording is identified
- Copy-to-clipboard works
- Loading and error states work
- Backend tests cover the main flow
- At least one end-to-end test passes
- Environment variables and setup steps are documented

---

# Non-Goals for the MVP

Do not prioritize:

- User accounts
- Database persistence
- Automatic email sending
- Gmail or Slack integration
- RAG
- Fine-tuning
- Multi-agent workflows
- Complex analytics dashboards
- Native mobile applications

Add these only after core generation quality is demonstrated.

---

# Final Engineering Principle

Diplomat AI succeeds only when the generated draft is:

- More professional than the original
- Less likely to escalate conflict
- Faithful to the user's real intention
- Factually consistent
- Clear about the requested next action
- Safe for the user to review and edit

A polished interface cannot compensate for altered intent, invented facts, or unreliable model output.
