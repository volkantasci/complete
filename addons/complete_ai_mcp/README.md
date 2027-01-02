# Complete AI MCP Server (`complete_ai_mcp`)

Clean-room Model Context Protocol (MCP) server for Odoo 20 Community. It
exposes an allow-listed set of Odoo models to external AI agents over JSON-RPC
2.0 / Streamable HTTP (JSON response mode), without any LLM dependency and
without contacting the AI gateway or OpenRouter.

Implemented against the public MCP specification
(https://modelcontextprotocol.io/specification/2025-06-18): the `initialize`
lifecycle, `tools/list` (with cursor pagination) and `tools/call`
(`content` text + `structuredContent`, `isError` for tool execution errors,
standard JSON-RPC error codes for unknown tools / invalid arguments).

## Endpoint

```
POST https://<odoo-host>/mcp/1
Authorization: Bearer <api-key>      (or: X-API-Key: <api-key>)
Content-Type: application/json
Accept: application/json
MCP-Protocol-Version: 2025-06-18      (optional after initialize)
```

- One JSON-RPC 2.0 message per POST. Responses are `application/json`.
- Notifications (no `id`, e.g. `notifications/initialized`) are accepted with
  HTTP 202 and an empty body.
- Unauthorized requests return HTTP 401; a disabled server or a disallowed
  `Origin` returns HTTP 403; malformed JSON returns HTTP 400.
- `GET` and `DELETE` on `/mcp/1` return HTTP 405 (no server-initiated SSE
  stream in this implementation).

### Supported methods

| Method | Behaviour |
|---|---|
| `initialize` | Negotiates `protocolVersion` (2024-11-05 / 2025-03-26 / 2025-06-18, default `2025-06-18`), returns `capabilities.tools` and `serverInfo` |
| `notifications/initialized` | Accepted silently (202) |
| `ping` | `{}` |
| `tools/list` | Tool definitions with JSON `inputSchema`, `annotations`, pagination (`cursor`/`nextCursor`, 20 tools per page) |
| `tools/call` | Runs one tool; read tools return `{model, count, records}` or `{model, record}`, write tools return `{model, id, record}` |

### Tools

For every allow-listed model `res.partner` the server exposes (subject to the
model row switches and the API key's `Allow Create / Update` flag):

- `search_<model>` — `domain` (validated Odoo domain), `limit` (capped by the
  model's `max_read_limit`, hard cap 100), `order` (validated field + asc/desc),
  `fields` (subset of the model's read allow-list)
- `read_<model>` — `id`, optional `fields`
- `create_<model>` — `values` (only writable allow-listed fields; required
  fields must be present)
- `update_<model>` — `id`, `values`

## Configuration

1. **Settings → General Settings → Complete AI MCP Server** (or
   `ir.config_parameter`): **Enable MCP Server** (`complete_ai_mcp.enabled`,
   disabled by default), **Rate Limit** (`complete_ai_mcp.rate_limit`, requests
   per minute per key, default 60, 0 = unlimited), **Allowed Origins**
   (`complete_ai_mcp.allowed_origins`, comma separated; empty means browser
   `Origin` headers are rejected and only server-to-server clients work).
2. **AI MCP Server → Allowed Models** (`complete.ai.mcp.model`): add one row per
   exposed model with read/create/update switches, the field allow-list
   (`field_names`, comma separated; empty = safe default of non-readonly scalar
   fields), the search limit and the exposed tool names preview.
3. **AI MCP Server → API Keys** (`complete.ai.mcp.token`): create a key. The
   plain key is shown once (and again on **Regenerate Key**); only its SHA-256
   digest is stored. For each key choose the **Run As User** (record rules of
   this user apply), the company restriction, `Allow Create / Update` and an
   optional per-key rate limit and per-key model allow-list.

## Security model

- **Authentication:** constant-time-free SHA-256 lookup of the key digest;
  only active keys match; every request without a valid key is rejected with
  401 and logged as `denied`.
- **Authorization:** tool calls run in an environment bound to the key's
  `Run As User`, so standard Odoo record rules and access rights apply.
  `read`/`write`/`create` access is explicitly checked on the record; a key's
  company restricts record visibility through `allowed_company_ids`.
- **Model allow-list:** only models with an active `complete.ai.mcp.model` row
  (and, when a key has its own list, only those) get tools. Unknown models and
  disabled actions return JSON-RPC `-32602` / tool error.
- **Field allow-list:** read and write fields come from the model row, filtered
  to scalar types, non-password, non-readonly (writes) and non-compute fields;
  binary, one2many, many2many, reference and properties fields are never
  exposed. `fields`, domain fields, order fields and write values are all
  validated against the allow-list.
- **Domain validation:** only a list domain of 3-element `[field, operator,
  value]` leaves and the `|`, `&`, `!` operators is accepted; dict conditions,
  unknown operators, nesting deeper than 6 and fields outside the read
  allow-list are rejected with `-32602`.
- **Rate limit:** per key per minute on `tools/call`, checked against the audit
  log; exceeded calls return a tool error `Rate limit exceeded` and are logged
  as `denied`.
- **Origin check:** a browser `Origin` header must be listed in Allowed Origins.
- **Audit:** every request writes `complete.ai.mcp.log` (key, user, method,
  tool, model, status success/denied/error/invalid, argument and result
  summaries truncated to 2000 characters, duration, remote address). Logs are
  restricted to `base.group_system` and filtered by company.
- No secrets are returned by the API; the key is only stored as a digest.

## Client configuration examples

### Claude Desktop / Claude Code style (HTTP MCP server)

```json
{
  "mcpServers": {
    "odoo": {
      "type": "http",
      "url": "https://erp.example.com/mcp/1",
      "headers": {
        "Authorization": "Bearer mcp_<your-key>"
      }
    }
  }
}
```

### Curl smoke test

```bash
curl -s https://erp.example.com/mcp/1 \
  -H "Authorization: Bearer mcp_<key>" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"1"}}}'
curl -s https://erp.example.com/mcp/1 -H "Authorization: Bearer mcp_<key>" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'
curl -s https://erp.example.com/mcp/1 -H "Authorization: Bearer mcp_<key>" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"search_res_partner","arguments":{"domain":[["name","ilike","acme"]],"fields":["name","email"]}}}'
```

## Limitations

- JSON response mode only: no SSE streaming and no server-initiated messages
  (`GET`/`DELETE` return 405); no MCP resources/prompts/sampling capabilities.
- No MCP session management (`Mcp-Session-Id` is not issued or required); each
  request is independently authenticated and rate-limited.
- No batch JSON-RPC arrays (a JSON array body is rejected as invalid request).
- No destructive tools (delete/unlink) and no method execution: only
  search/read/create/update on allow-listed models.
- The rate limit counts `tools/call` rows in the audit log; deleting audit rows
  resets the window.
- No live third-party MCP client is run in the tests; the HTTP tests send the
  exact JSON-RPC messages a client would send.
- Create/update do not validate business workflow constraints beyond Odoo's
  own ORM constraints and access checks.

## Tests

```
podman compose --env-file docker/versions.env --env-file docker/.env -f docker/compose.yaml \
  run --rm --no-deps -T odoo odoo -d <fresh_db> -i complete_ai_mcp \
  --test-tags /complete_ai_mcp --stop-after-init
```

`TestCompleteAiMcpService` (TransactionCase) covers initialize negotiation,
tools/list schema, search/read/create/update, domain/field/order validation,
unknown tools and disallowed models, per-key write flag and allow-list, rate
limit, invalid JSON-RPC and audit rows. `TestCompleteAiMcpHttp` (HttpCase)
covers authentication (401/403), Origin checks, the full initialize →
notifications/initialized → tools/list → tools/call flow over `/mcp/1`,
invalid JSON, GET/DELETE 405 and audit rows.
