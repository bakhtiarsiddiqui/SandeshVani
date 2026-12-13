# AI Campaign Assistant API Reference

All endpoints are mounted under `/api/v1/ai`.

## Organization workspace

Browser routes use the signed-in user and verified organization membership. Mutations need the approved browser origin and session CSRF token. Never set a provider key or service key in Vite.

| Route relative to /api/v1/ai | Behavior |
| --- | --- |
| GET /providers/status | Checks configured models for users with `campaigns:read`. Returns names, model IDs and reachability without credentials. |
| GET /jobs | Latest 25 job summaries for the current requester and organization. |
| POST /jobs | Enqueue a brief and idempotency key with `campaigns:content:update`. The brief supports campaign_name, objective, audience_profile, previous_text and regeneration_instructions. |
| GET /jobs/{id} and POST /jobs/{id}/cancel | Poll for results or cancel an unfinished request. |
| POST /translate and POST /personalize | Generate drafts using the provider chain. Review the result and check factual anchors and placeholders before saving. |
| POST /analyze-tone and POST /quality-check | Assist review with heuristics. Human approval remains required. |

### Provider configuration

Keep settings in the untracked backend environment. For Gemini set `GEMINI_API_KEY` and `GEMINI_MODEL`. For Groq set `GROQ_API_KEY` and `GROQ_MODEL`. Verify model access and pricing for the specific account before generating anything. The defaults are `gemini-3.1-flash-lite` and `openai/gpt-oss-120b` on Groq. Free quotas depend on the account. To use a local model, set `OLLAMA_ENABLED=true`, `OLLAMA_BASE_URL=http://127.0.0.1:11434` and `OLLAMA_MODEL` to an installed tag.

The server tries Gemini, Groq and then Ollama when configured. Sensitive jobs prefer local inference. The legacy AI_PROVIDER variable alone does not select the chain. Retryable provider failures get up to two retries with backoff. Restart the API and the worker after changing settings. In AI Studio choose **Check AI providers**. Reachability does not prove generation access or quota. Check **My recent AI jobs** and the process running `python -m ai.worker` if a job stays queued. Missing providers cannot produce a real draft. Retry after fixing configuration. Redaction overrides require a separate permission, confirmation, justification and audit record.

### Legacy service routes

Only the following service routes use the server-side `X-API-Key` credential configured as `AI_SERVICE_API_KEY`. Keep it out of browser clients.

## 1. Generate Campaign Drafts

`POST /api/v1/ai/campaigns/generate`

Generates drafts via configured free-tier LLM and stores them as `pending_approval`.

### Request

```http
POST /api/v1/ai/campaigns/generate HTTP/1.1
Host: localhost:8000
Content-Type: application/json
X-API-Key: your_service_api_key

{
  "channel": "sms",
  "language": "hi",
  "tone": "professional",
  "key_facts": {
    "event": "Community Health Fair",
    "date": "2026-12-15",
    "venue": "Gandhi Maidan, Patna",
    "cost": "Free",
    "contact": "1800-XXX-YYYY"
  }
}
```

### Response (202 Accepted)

```json
{
  "request_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "status": "pending_approval",
  "drafts": [
    {
      "language": "hi",
      "channel": "sms",
      "text": "सामुदायिक स्वास्थ्य मेला, 2026-12-15 को गांधी मैदान, पटना में आयोजित किया जा रहा है। प्रवेश निःशुल्क। संपर्क: 1800-XXX-YYYY",
      "char_count": 128,
      "within_limit": true,
      "provider": "groq",
      "model": "openai/gpt-oss-120b"
    }
  ],
  "validation_warnings": [],
  "message": "Drafts generated and saved. Awaiting human approval before any use."
}
```

---

## 2. Get Generation Request & Draft

`GET /api/v1/ai/campaigns/{request_id}`

### Request

```http
GET /api/v1/ai/campaigns/9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d HTTP/1.1
Host: localhost:8000
X-API-Key: your_service_api_key
```

### Response (200 OK)

```json
{
  "request_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "status": "pending_approval",
  "channel": "sms",
  "language": "hi",
  "tone": "professional",
  "key_facts": {
    "event": "Community Health Fair",
    "date": "2026-12-15",
    "venue": "Gandhi Maidan, Patna",
    "cost": "Free",
    "contact": "1800-XXX-YYYY"
  },
  "created_at": "2026-11-18T20:45:00Z",
  "draft": {
    "text": "सामुदायिक स्वास्थ्य मेला...",
    "char_count": 128,
    "within_limit": true,
    "provider": "groq",
    "model": "openai/gpt-oss-120b",
    "validation_warnings": []
  }
}
```

---

## 3. Approve or Reject Draft

`POST /api/v1/ai/campaigns/{request_id}/approve`

### Request

```http
POST /api/v1/ai/campaigns/9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d/approve HTTP/1.1
Host: localhost:8000
Content-Type: application/json
X-API-Key: your_service_api_key

{
  "action": "approve",
  "reviewer_note": "Verified fact correctness. Approved."
}
```

### Response (200 OK)

```json
{
  "request_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "action": "approve",
  "status": "approved",
  "reviewer_note": "Verified fact correctness. Approved."
}
```
