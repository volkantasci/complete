# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_ai_mcp: JSON-RPC dispatcher unit tests and HTTP endpoint tests.

HTTP tests hit the real /mcp/1 route through HttpCase (no live MCP client is
installed; the requests are the exact JSON-RPC messages a client sends).
"""

from __future__ import annotations

import json

from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteAiMcpService(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.params = cls.env["ir.config_parameter"].sudo()
        cls.params.set_str("complete_ai_mcp.enabled", "1")
        cls.params.set_str("complete_ai_mcp.rate_limit", "60")
        cls.params.set_str("complete_ai_mcp.allowed_origins", "")
        cls.partner_entry = cls.env["complete.ai.mcp.model"].create(
            {
                "model_name": "res.partner",
                "allow_read": True,
                "allow_create": True,
                "allow_update": True,
                "field_names": "name, email, phone, company_id, is_company",
                "max_read_limit": 5,
            }
        )
        cls.admin_token = cls.env["complete.ai.mcp.token"].create(
            {
                "name": "Test Admin Key",
                "user_id": cls.env.ref("base.user_admin").id,
                "allow_write": True,
            }
        )
        cls.mcp = cls.env["complete.ai.mcp"]

    def _call(self, method, params=None, token=None, request_id=1):
        return self.mcp.handle_request(
            {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}},
            token or self.admin_token,
        )

    def test_01_initialize(self):
        response = self._call(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "t", "version": "1"},
            },
        )
        result = response["result"]
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        self.assertIn("tools", result["capabilities"])
        self.assertEqual(result["serverInfo"]["name"], "complete-ai-mcp")
        # Unknown client version negotiates the server's latest version.
        response = self._call("initialize", {"protocolVersion": "1999-01-01"}, request_id=2)
        self.assertEqual(response["result"]["protocolVersion"], "2025-06-18")
        # Notification is accepted silently.
        self.assertFalse(
            self.mcp.handle_request(
                {"jsonrpc": "2.0", "method": "notifications/initialized"}, self.admin_token
            )
        )
        self.assertEqual(self._call("ping")["result"], {})

    def test_02_tools_list_schema(self):
        result = self._call("tools/list")["result"]
        names = {tool["name"] for tool in result["tools"]}
        self.assertEqual(
            names,
            {"search_res_partner", "read_res_partner", "create_res_partner", "update_res_partner"},
        )
        search = next(tool for tool in result["tools"] if tool["name"] == "search_res_partner")
        self.assertEqual(search["inputSchema"]["type"], "object")
        self.assertIn("domain", search["inputSchema"]["properties"])
        self.assertEqual(search["inputSchema"]["additionalProperties"], False)
        self.assertTrue(search["annotations"]["readOnlyHint"])
        read = next(tool for tool in result["tools"] if tool["name"] == "read_res_partner")
        self.assertEqual(read["inputSchema"]["required"], ["id"])
        update = next(tool for tool in result["tools"] if tool["name"] == "update_res_partner")
        self.assertEqual(update["inputSchema"]["required"], ["id", "values"])
        self.assertFalse(update["annotations"]["readOnlyHint"])

    def test_03_search_read_and_domain_validation(self):
        partner = self.env["res.partner"].create(
            {"name": "MCP Search Partner", "email": "mcp@example.com"}
        )
        result = self._call(
            "tools/call",
            {
                "name": "search_res_partner",
                "arguments": {
                    "domain": [["name", "=", "MCP Search Partner"]],
                    "fields": ["name", "email"],
                },
            },
        )
        payload = result["result"]["structuredContent"]
        self.assertEqual(payload["model"], "res.partner")
        self.assertGreaterEqual(payload["count"], 1)
        record = next(item for item in payload["records"] if item["id"] == partner.id)
        self.assertEqual(record["name"], "MCP Search Partner")
        self.assertEqual(record["email"], "mcp@example.com")
        self.assertNotIn("comment", record)
        # read by id
        read = self._call(
            "tools/call", {"name": "read_res_partner", "arguments": {"id": partner.id}}
        )
        self.assertEqual(
            read["result"]["structuredContent"]["record"]["name"], "MCP Search Partner"
        )
        self.assertEqual(read["result"]["content"][0]["type"], "text")
        json.loads(read["result"]["content"][0]["text"])  # text content is valid JSON
        # Fields outside the allow-list are rejected.
        rejected = self._call(
            "tools/call", {"name": "search_res_partner", "arguments": {"fields": ["comment"]}}
        )
        self.assertTrue(rejected["result"]["isError"])
        self.assertIn("not allowed", rejected["result"]["structuredContent"]["error"])
        # Domain on a non-allow-listed field is rejected.
        rejected = self._call(
            "tools/call",
            {"name": "search_res_partner", "arguments": {"domain": [["comment", "ilike", "x"]]}},
        )
        self.assertTrue(rejected["result"]["isError"])
        # Bad operator / dict condition is rejected.
        rejected = self._call(
            "tools/call",
            {"name": "search_res_partner", "arguments": {"domain": [["name", "~~", "x"]]}},
        )
        self.assertTrue(rejected["result"]["isError"])
        # Search limit is capped by max_read_limit.
        result = self._call(
            "tools/call",
            {"name": "search_res_partner", "arguments": {"limit": 500, "fields": ["name"]}},
        )
        self.assertLessEqual(result["result"]["structuredContent"]["count"], 5)
        # order field must be allow-listed.
        rejected = self._call(
            "tools/call", {"name": "search_res_partner", "arguments": {"order": "comment desc"}}
        )
        self.assertTrue(rejected["result"]["isError"])

    def test_04_create_and_update(self):
        created = self._call(
            "tools/call",
            {
                "name": "create_res_partner",
                "arguments": {
                    "values": {"name": "MCP Created Partner", "email": "created@example.com"}
                },
            },
        )
        payload = created["result"]["structuredContent"]
        self.assertIn("id", payload)
        partner = self.env["res.partner"].browse(payload["id"])
        self.assertEqual(partner.name, "MCP Created Partner")
        self.assertEqual(partner.email, "created@example.com")
        # Disallowed field on create is rejected.
        rejected = self._call(
            "tools/call",
            {
                "name": "create_res_partner",
                "arguments": {"values": {"name": "X", "comment": "nope"}},
            },
        )
        self.assertTrue(rejected["result"]["isError"])
        # Update allowed field.
        updated = self._call(
            "tools/call",
            {
                "name": "update_res_partner",
                "arguments": {"id": partner.id, "values": {"phone": "+90 555 000 00 00"}},
            },
        )
        self.assertEqual(
            updated["result"]["structuredContent"]["record"]["phone"]
            if "record" in updated["result"]["structuredContent"]
            else partner.phone,
            "+90 555 000 00 00",
        )
        self.assertEqual(partner.phone, "+90 555 000 00 00")
        # Update on a disallowed field is rejected.
        rejected = self._call(
            "tools/call",
            {
                "name": "update_res_partner",
                "arguments": {"id": partner.id, "values": {"comment": "nope"}},
            },
        )
        self.assertTrue(rejected["result"]["isError"])

    def test_05_unknown_tool_and_disallowed_model(self):
        response = self._call("tools/call", {"name": "search_res_users", "arguments": {}})
        self.assertEqual(response["error"]["code"], -32602)
        self.assertIn("Unknown tool", response["error"]["message"])
        # Tool exists only when the model is in the allow-list.
        # Add res.company with write disabled: create tool is not exposed.
        company_entry = self.env["complete.ai.mcp.model"].create(
            {
                "model_name": "res.company",
                "allow_read": True,
                "allow_create": False,
                "allow_update": False,
                "field_names": "name",
            }
        )
        try:
            names = {tool["name"] for tool in self._call("tools/list")["result"]["tools"]}
            self.assertIn("search_res_company", names)
            self.assertNotIn("create_res_company", names)
            response = self._call(
                "tools/call", {"name": "create_res_company", "arguments": {"values": {"name": "X"}}}
            )
            self.assertIn("error", response)
        finally:
            company_entry.unlink()

    def test_06_token_write_flag_and_company_scope(self):
        readonly_token = self.env["complete.ai.mcp.token"].create(
            {
                "name": "Read Only",
                "user_id": self.env.ref("base.user_admin").id,
                "allow_write": False,
            }
        )
        response = self._call(
            "tools/call", {"name": "search_res_partner", "arguments": {}}, token=readonly_token
        )
        self.assertNotIn("error", response)
        response = self._call(
            "tools/call",
            {"name": "create_res_partner", "arguments": {"values": {"name": "Nope"}}},
            token=readonly_token,
        )
        # Write tools are not exposed to a read-only key: the call is a protocol error
        # (unknown tool) or, if it reaches dispatch, an isError tool result.
        self.assertTrue("error" in response or response["result"].get("isError"))
        if "error" in response:
            self.assertEqual(response["error"]["code"], -32602)
            self.assertIn("not permitted", response["error"]["message"])
        else:
            self.assertIn("not permitted", response["result"]["structuredContent"]["error"])
        # Per-token allow-list restricts tools.
        other_entry = self.env["complete.ai.mcp.model"].create(
            {"model_name": "res.country", "allow_read": True, "field_names": "name, code"}
        )
        scoped_token = self.env["complete.ai.mcp.token"].create(
            {
                "name": "Country Scope",
                "user_id": self.env.ref("base.user_admin").id,
                "allowed_model_ids": [(6, 0, other_entry.ids)],
            }
        )
        names = {
            tool["name"] for tool in self._call("tools/list", token=scoped_token)["result"]["tools"]
        }
        self.assertEqual(names, {"search_res_country", "read_res_country"})
        response = self._call(
            "tools/call", {"name": "search_res_partner", "arguments": {}}, token=scoped_token
        )
        self.assertIn("error", response)
        other_entry.unlink()

    def test_07_rate_limit(self):
        # Lower the limit to 2/min for this token.
        token = self.env["complete.ai.mcp.token"].create(
            {"name": "Rate Limited", "user_id": self.env.ref("base.user_admin").id, "rate_limit": 2}
        )
        for idx in range(2):
            response = self._call(
                "tools/call",
                {"name": "search_res_partner", "arguments": {"limit": 1, "fields": ["name"]}},
                token=token,
                request_id=10 + idx,
            )
            self.assertIn("result", response)
        response = self._call(
            "tools/call",
            {"name": "search_res_partner", "arguments": {"limit": 1, "fields": ["name"]}},
            token=token,
            request_id=20,
        )
        self.assertTrue(response["result"]["isError"])
        self.assertIn("Rate limit", response["result"]["structuredContent"]["error"])

    def test_08_invalid_jsonrpc_and_log(self):
        response = self.env["complete.ai.mcp"].handle_request("not an object", self.admin_token)
        self.assertEqual(response["error"]["code"], -32600)
        response = self.mcp.handle_request(
            {"jsonrpc": "1.0", "id": 5, "method": "ping"}, self.admin_token
        )
        self.assertEqual(response["error"]["code"], -32600)
        response = self._call("unknown/method")
        self.assertEqual(response["error"]["code"], -32601)
        logs = self.env["complete.ai.mcp.log"].search([("status", "=", "error")])
        self.assertTrue(logs)

    def test_09_log_rows_written(self):
        before = self.env["complete.ai.mcp.log"].search_count([("method", "=", "tools/call")])
        self._call(
            "tools/call",
            {"name": "search_res_partner", "arguments": {"fields": ["name"], "limit": 1}},
        )
        after = self.env["complete.ai.mcp.log"].search_count([("method", "=", "tools/call")])
        self.assertEqual(after, before + 1)
        log = self.env["complete.ai.mcp.log"].search(
            [("method", "=", "tools/call"), ("tool_name", "=", "search_res_partner")], limit=1
        )
        self.assertEqual(log.status, "success")
        self.assertEqual(log.model_name, "res.partner")
        self.assertEqual(log.token_id, self.admin_token)
        self.admin_token.invalidate_recordset()
        self.assertGreaterEqual(self.admin_token.request_count, 1)
        self.assertTrue(self.admin_token.last_used)

    def test_10_disabled_server(self):
        self.params.set_str("complete_ai_mcp.enabled", "0")
        self.assertFalse(self.mcp.is_enabled())
        self.params.set_str("complete_ai_mcp.enabled", "1")
        self.assertTrue(self.mcp.is_enabled())

    def test_11_origin_and_origins(self):
        self.params.set_str(
            "complete_ai_mcp.allowed_origins", "https://agent.example, https://cli.example"
        )
        self.assertEqual(
            self.mcp.get_allowed_origins(), {"https://agent.example", "https://cli.example"}
        )
        self.params.set_str("complete_ai_mcp.allowed_origins", "")


@tagged("post_install", "-at_install")
class TestCompleteAiMcpHttp(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.params = cls.env["ir.config_parameter"].sudo()
        cls.params.set_str("complete_ai_mcp.enabled", "1")
        cls.params.set_str("complete_ai_mcp.rate_limit", "60")
        cls.params.set_str("complete_ai_mcp.allowed_origins", "")
        cls.partner_entry = cls.env["complete.ai.mcp.model"].create(
            {
                "model_name": "res.partner",
                "allow_read": True,
                "allow_create": True,
                "allow_update": True,
                "field_names": "name, email",
                "max_read_limit": 5,
            }
        )
        cls.token = cls.env["complete.ai.mcp.token"].create(
            {
                "name": "HTTP Test Key",
                "user_id": cls.env.ref("base.user_admin").id,
                "allow_write": True,
            }
        )
        cls.token_key = "mcp_http_test_key_0123456789"
        cls.token.write(
            {
                "token_digest": cls.token._hash_key(cls.token_key),
                "token_hint": cls.token_key[:8] + "..." + cls.token_key[-4:],
            }
        )
        cls.partner = cls.env["res.partner"].create(
            {"name": "MCP HTTP Partner", "email": "http@example.com"}
        )

    def _post(self, payload, key=None, headers=None, raw=None):
        hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
        if key is not None:
            hdrs["Authorization"] = "Bearer " + key
        if headers:
            hdrs.update(headers)
        body = raw if raw is not None else json.dumps(payload)
        return self.url_open("/mcp/1", data=body, headers=hdrs, allow_redirects=False)

    def _rpc(self, method, params=None, key=None, request_id=1, headers=None):
        return self._post(
            {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}},
            key=key,
            headers=headers,
        )

    def test_01_unauthorized_and_disabled(self):
        response = self._rpc("initialize", {"protocolVersion": "2025-06-18"}, key=None)
        self.assertEqual(response.status_code, 401)
        self.assertIn("Unauthorized", response.json()["error"]["message"])
        response = self._rpc("initialize", {"protocolVersion": "2025-06-18"}, key="mcp_wrong_key")
        self.assertEqual(response.status_code, 401)
        # X-API-Key header also works.
        response = self.url_open(
            "/mcp/1",
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18"},
                }
            ),
            headers={"Content-Type": "application/json", "X-API-Key": self.token_key},
        )
        self.assertEqual(response.status_code, 200)
        # Disabled server returns 403 even with a valid key.
        self.params.set_str("complete_ai_mcp.enabled", "0")
        try:
            response = self._rpc(
                "initialize", {"protocolVersion": "2025-06-18"}, key=self.token_key
            )
            self.assertEqual(response.status_code, 403)
        finally:
            self.params.set_str("complete_ai_mcp.enabled", "1")

    def test_02_origin_check(self):
        response = self._rpc(
            "initialize",
            {"protocolVersion": "2025-06-18"},
            key=self.token_key,
            headers={"Origin": "https://evil.example"},
        )
        self.assertEqual(response.status_code, 403)
        self.params.set_str("complete_ai_mcp.allowed_origins", "https://agent.example")
        try:
            response = self._rpc(
                "initialize",
                {"protocolVersion": "2025-06-18"},
                key=self.token_key,
                headers={"Origin": "https://agent.example"},
            )
            self.assertEqual(response.status_code, 200)
        finally:
            self.params.set_str("complete_ai_mcp.allowed_origins", "")

    def test_03_http_initialize_tools_list_tools_call(self):
        init = self._rpc(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "http-test", "version": "1"},
            },
            key=self.token_key,
        )
        self.assertEqual(init.status_code, 200)
        body = init.json()
        self.assertEqual(body["jsonrpc"], "2.0")
        self.assertEqual(body["id"], 1)
        self.assertEqual(body["result"]["serverInfo"]["name"], "complete-ai-mcp")
        # initialized notification: 202 with empty body.
        notif = self._post(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}, key=self.token_key
        )
        self.assertEqual(notif.status_code, 202)
        self.assertEqual(notif.text, "")
        # tools/list
        listed = self._rpc(
            "tools/list", {}, key=self.token_key, headers={"MCP-Protocol-Version": "2025-06-18"}
        ).json()
        names = {tool["name"] for tool in listed["result"]["tools"]}
        self.assertIn("search_res_partner", names)
        self.assertIn("read_res_partner", names)
        # tools/call search
        called = self._rpc(
            "tools/call",
            {
                "name": "search_res_partner",
                "arguments": {
                    "domain": [["name", "=", "MCP HTTP Partner"]],
                    "fields": ["name", "email"],
                },
            },
            key=self.token_key,
        ).json()
        payload = called["result"]["structuredContent"]
        self.assertTrue(
            any(
                rec["id"] == self.partner.id and rec["email"] == "http@example.com"
                for rec in payload["records"]
            )
        )
        # tools/call create
        created = self._rpc(
            "tools/call",
            {
                "name": "create_res_partner",
                "arguments": {"values": {"name": "MCP HTTP Created", "email": "c@example.com"}},
            },
            key=self.token_key,
        ).json()
        partner_id = created["result"]["structuredContent"]["id"]
        self.assertEqual(self.env["res.partner"].browse(partner_id).name, "MCP HTTP Created")
        # tools/call update
        updated = self._rpc(
            "tools/call",
            {
                "name": "update_res_partner",
                "arguments": {"id": partner_id, "values": {"email": "u@example.com"}},
            },
            key=self.token_key,
        ).json()
        self.assertEqual(self.env["res.partner"].browse(partner_id).email, "u@example.com")
        self.assertNotIn("error", updated)
        # disallowed model rejected
        blocked = self._rpc(
            "tools/call", {"name": "search_res_users", "arguments": {}}, key=self.token_key
        ).json()
        self.assertEqual(blocked["error"]["code"], -32602)
        # GET/DELETE answer 405 (no server-initiated stream).
        self.assertEqual(
            self.url_open("/mcp/1", headers={"Accept": "text/event-stream"}).status_code, 405
        )
        self.assertEqual(self.url_open("/mcp/1", method="DELETE").status_code, 405)

    def test_04_http_invalid_json_and_log_audit(self):
        response = self._post(None, key=self.token_key, raw="{not json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Parse error", response.json()["error"]["message"])
        # A missing key produces a denied audit row in this test transaction.
        denied_response = self._post({"jsonrpc": "2.0", "id": 1, "method": "ping"}, key=None)
        self.assertEqual(denied_response.status_code, 401)
        # Log rows exist for the HTTP calls: denied for unauth, success for tool call.
        self._rpc(
            "tools/call",
            {"name": "search_res_partner", "arguments": {"fields": ["name"], "limit": 1}},
            key=self.token_key,
        )
        logs = self.env["complete.ai.mcp.log"].search(
            [("method", "=", "tools/call"), ("tool_name", "=", "search_res_partner")]
        )
        self.assertTrue(logs)
        self.assertTrue(all(log.status == "success" for log in logs))
        denied = self.env["complete.ai.mcp.log"].search([("status", "=", "denied")])
        self.assertTrue(denied)
