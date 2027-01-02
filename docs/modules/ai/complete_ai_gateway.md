# Complete AI Gateway (`complete_ai_gateway`)

Self-hosted AI and OCR gateway integration for Odoo 20 Community, built directly against the [`odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway) FastAPI JSON-RPC service without IAP credits or proprietary Enterprise modules.

## Architecture

- **`complete.ai.gateway`** (`AbstractModel`): HTTP and JSON-RPC 2.0 client covering:
  - `GET /healthz` and `GET /capabilities` (`health_check()`)
  - `POST /api/odoo_ai/1/get_completions_sync` (`complete_sync()`)
  - `POST /api/odoo_ai/1/get_completions` (`complete_async()`)
  - `POST /api/olg/1/chat` (`olg_chat()`)
  - `POST /api/odoo_ai/1/get_embeddings` (`embed()`)
  - `POST /api/odoo_ai/1/get_transcription` (`transcribe()`)
  - `POST /api/extract/<doc_type>/2/{parse,get_result,validate}` (`ocr_parse()`, `ocr_get_result()`, `ocr_validate()`)
- **`complete.ai.request`**: Tracks asynchronous completion requests (`pending` → `done` / `error`) and verifies incoming callbacks on `POST /complete_ai/completion_result_ready` using constant-time HMAC-SHA256 verification matching `odoo-ai-gateway/app/protocol.py` (`repr(("odoo_ai-webhook", (request_uuid, llm_result, llm_error)))`). Programmatic record callbacks are restricted to methods prefixed with `_on_ai_completion_`.
- **`complete.ai.prompt`**: Reusable, translatable, multi-company prompt template library shipped with four ready-to-use templates (`summarize_thread`, `draft_reply`, `extract_actions`, `explain_accounting`).
- **`complete.ai.assistant.wizard`**: Interactive assistant dialog that gathers record metadata and up to 10 recent chatter messages, calls `/api/olg/1/chat`, and posts the response back to chatter as an internal note or reply.
- **`complete.ai.log`**: Per-company audit log storing operation, endpoint path, HTTP/RPC status, latency in milliseconds, target record reference, and error messages.

## Configuration

Open **Settings → General Settings → Complete AI Gateway** to configure:

- **AI Gateway URL** (`complete_ai_gateway.endpoint`): Base URL of your `odoo-ai-gateway` instance (for example `http://odoo-ai-gateway:8000`).
- **Request Timeout** (`complete_ai_gateway.timeout`): HTTP timeout clamped between 5 and 300 seconds (default 60).
- **Webhook Callback Base URL** (`complete_ai_gateway.webhook_base_url`): Optional internal callback base URL (falls back to `web.base.url`).
- **Webhook HMAC Secret** (`complete_ai_gateway.webhook_secret`): Auto-generated 64-character hex secret on first async request if left empty.

Click **Test Connection** to verify `/healthz` and `/capabilities` live and inspect active provider, model, OCR document types, OLG, and embeddings status.

## AI provider profile (OpenRouter + DeepSeek V4.1 Flash 1214)

The gateway defaults (owner decision 2027-01-02) to OpenRouter with `deepseek/deepseek-v4.1-flash-1214` for text and reasoning; the owner key is read from `OPENROUTER_API_KEY` / `AI_API_KEY` or a secret file (`/run/secrets/openrouter_api_key`); local runs can source `~/openrouter_env.env`. OCR remains Datalab; embeddings/transcription use OpenRouter; image generation is optional and deprioritized/disabled. See [AI Platform (EE-2)](ee2_ai_platform.md), [AI Web (EE-2)](ee2_ai_web.md), and the [EE-2 delivery records](../../delivery-history.md).

## Security & Privacy

- All gateway configuration parameters require `base.group_system`.
- Audit logs (`complete.ai.log`) are isolated by `company_id` and restricted to `base.group_system`.
- Async webhook callbacks require a valid HMAC-SHA256 signature; invalid signatures are rejected with HTTP 403 and logged.
- Only `http://` and `https://` gateway endpoints are accepted.
