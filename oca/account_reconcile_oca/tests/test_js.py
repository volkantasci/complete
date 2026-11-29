# Copyright 2025 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import odoo
from odoo.tools import mute_logger

from odoo.addons.web.tests.test_js import WebSuite


@odoo.tests.tagged("post_install", "-at_install")
class TestAccountReconcileOCAJS(WebSuite):
    """Test Account Reconcile OCA JS code

    Upstream (19.0) limited the shared unit test suite to the
    ``@account_reconcile_oca`` tests through ``get_hoot_filters``. In 20.0
    WebSuite is a CrossModule test: the test selector gives every test method
    the list of selected modules (all installed modules when no module is
    named) and ``test_unit_desktop(modules)`` builds the Hoot filter from that
    list; ``get_hoot_filters`` is no longer called. The suite is still run for
    this module's tests only, and only when this module is selected.
    """

    @mute_logger(
        "odoo.addons.account_reconcile_oca.tests.test_js.TestAccountReconcileOCAJS.test_automation_oca"
    )
    def test_automation_oca(self, modules):
        if "account_reconcile_oca" in modules:
            self.test_unit_desktop(["account_reconcile_oca"])
