# Copyright 2025 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import odoo

from odoo.addons.web.tests.test_js import HootCommon, unit_test_error_checker


@odoo.tests.tagged("post_install", "-at_install")
class TestHelpdesMgmtJs(HootCommon):
    """Run the Hoot unit tests of helpdesk_mgmt in headless Chrome."""

    @odoo.tests.no_retry
    def test_helpdesk_mgmt(self):
        url = (
            "/web/tests?headless&loglevel=2&preset=desktop&timeout=15000"
            f"&id={self._generate_hash('@helpdesk_mgmt')}"
        )
        self.browser_js(
            url,
            "",
            "",
            login="admin",
            timeout=600,
            success_signal="[HOOT] Test suite succeeded",
            error_checker=unit_test_error_checker,
        )
