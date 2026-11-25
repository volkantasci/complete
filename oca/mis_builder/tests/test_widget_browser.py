# Copyright 2026 Complete contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo.tests import HttpCase, tagged

# Opens the preview of a report instance (the mis_report_widget field widget),
# checks the KPI table and the action icons, toggles the wide display and adds
# an annotation through the annotation dialog.
WIDGET_JS = """
const wait = async (selector) => {
    for (let i = 0; i < 150; i++) {
        const el = document.querySelector(selector);
        if (el) {
            return el;
        }
        await new Promise((resolve) => setTimeout(resolve, 100));
    }
    throw new Error("Element not found: " + selector);
};
(async () => {
    const cell = await wait(".oe_mis_builder_content tbody td.mis_builder_amount");
    if (!cell.textContent.includes("42")) {
        throw new Error("Unexpected KPI cell: " + cell.textContent);
    }
    for (const icon of ["refresh", "print", "download", "fullscreen"]) {
        await wait(`.oe_mis_builder_content .oi[data-icon='${icon}']`);
    }
    document.querySelector("#icon_resize").closest("button").click();
    await wait("#icon_resize[data-icon='fullscreen_exit']");
    (await wait(".oe_mis_builder_content a.js_tag")).click();
    const textarea = await wait(".modal textarea");
    textarea.value = "widget note";
    textarea.dispatchEvent(new Event("input", {bubbles: true}));
    [...document.querySelectorAll(".modal button")]
        .find((b) => b.textContent.trim() === "Confirm")
        .click();
    const note = await wait(".oe_mis_builder_footnote_table tr");
    if (!note.textContent.includes("widget note")) {
        throw new Error("Annotation not shown: " + note.textContent);
    }
    console.log("test successful");
})().catch((e) => console.error("mis widget: " + (e.message || e)));
"""


@tagged("post_install", "-at_install")
class TestMisReportWidgetBrowser(HttpCase):
    def test_widget_preview(self):
        admin = self.env.ref("base.user_admin")
        admin.group_ids += self.env.ref("mis_builder.group_edit_annotation")
        report = self.env["mis.report"].create({"name": "widget report"})
        self.env["mis.report.kpi"].create(
            {
                "report_id": report.id,
                "name": "k1",
                "description": "kpi 1",
                "expression": "42",
            }
        )
        instance = self.env["mis.report.instance"].create(
            {
                "name": "widget instance",
                "report_id": report.id,
                "period_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "p1",
                            "mode": "fix",
                            "manual_date_from": "2026-01-01",
                            "manual_date_to": "2026-12-31",
                        },
                    )
                ],
            }
        )
        # first without the filter box (search bar), then with it
        for show_filters in (False, True):
            with self.subTest(show_filters=show_filters):
                instance.widget_show_filters = show_filters
                self._open_preview(instance)

    def _open_preview(self, instance):
        self.env["mis.report.instance.annotation"].search([]).unlink()
        values = instance.preview()
        action = self.env["ir.actions.act_window"].create(
            {
                "name": "widget preview",
                "res_model": values["res_model"],
                "res_id": values["res_id"],
                "view_mode": "form",
                "view_id": values["view_id"],
            }
        )
        self.browser_js(
            f"/odoo/action-{action.id}",
            WIDGET_JS,
            ready="!!document.querySelector('.oe_mis_builder_content')",
            login="admin",
        )
