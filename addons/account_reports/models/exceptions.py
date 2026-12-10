# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64


class AccountReportFileDownloadException(Exception):
    """Raised when exporting an accounting report triggers actionable UI errors."""

    def __init__(self, errors, content=b"", filename=""):
        super().__init__("Accounting report download blocked by actionable errors.")
        self.errors = errors or {}
        self.content = content or b""
        self.filename = filename or ""

    def to_payload(self) -> dict:
        encoded = ""
        if self.content:
            raw = self.content.encode("utf-8") if isinstance(self.content, str) else self.content
            encoded = base64.b64encode(raw).decode("ascii")
        has_danger = any(
            isinstance(item, dict) and item.get("level") == "danger"
            for item in self.errors.values()
        )
        return {
            "actionable_errors": self.errors,
            "file_content": encoded,
            "file_name": self.filename,
            "has_danger_actionable_errors": has_danger,
        }
