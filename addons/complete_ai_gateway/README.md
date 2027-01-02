# Complete AI Gateway

Connect Odoo 20 Community to a self-hosted `odoo-ai-gateway` instance without
Odoo IAP credits or proprietary Enterprise modules.

## Features

- **General Settings configuration** with live **Test Connection** against
  `/healthz` and `/capabilities`.
- **Synchronous & asynchronous LLM completions** (`/api/odoo_ai/1/get_completions_sync`
  and `/api/odoo_ai/1/get_completions`) with HMAC-SHA256 webhook callback verification
  at `/complete_ai/completion_result_ready`.
- **OLG chat client** (`/api/olg/1/chat`) and **embeddings client**
  (`/api/odoo_ai/1/get_embeddings`).
- **Document OCR client** (`/api/extract/<doc_type>/2/{parse,get_result,validate}`)
  used by `complete_ocr` and its accounting, expense, and recruitment bridges.
- **Speech-to-text client** (`/api/odoo_ai/1/get_transcription`, implemented by
  `complete.ai.gateway.transcribe(audio_b64, mimetype=..., language=...)`) used by
  `complete_ai_transcription`; audio is sent to the gateway only (never to a
  provider directly).
- **Prompt Template Library** (`complete.ai.prompt`) and **AI Assistant** wizard
  with chatter context extraction and one-click note/message posting.
- **Audit log** (`complete.ai.log`) recording latency, target record, and errors
  per company.
