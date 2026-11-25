# Copyright 2026 Complete contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestMisReportWidgetBrowser(HttpCase):
    """Opens the preview of a report instance (the mis_report_widget field
    widget), checks the KPI table and the action icons, toggles the wide display
    and adds an annotation through the cell menu and the annotation dialog
    (tour mis_builder_widget_preview)."""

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
                annotation = self.env["mis.report.instance.annotation"].search(
                    [("period_id.report_instance_id", "=", instance.id)]
                )
                self.assertEqual(annotation.note, "widget note")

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
        self.start_tour(
            f"/odoo/action-{action.id}",
            "mis_builder_widget_preview",
            login="admin",
        )
