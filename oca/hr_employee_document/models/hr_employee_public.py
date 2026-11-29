# Copyright 2020 Tecnativa - Víctor Martínez
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.fields import Domain


class HrEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    document_count = fields.Integer(compute="_compute_document_count")

    def _compute_document_count(self):
        results = (
            self.env["ir.attachment"]
            .with_context(search_attachments_from_hr_employee=True)
            ._read_group(
                Domain([("res_model", "=", "hr.employee"), ("res_id", "in", self.ids)]),
                groupby=["res_id"],
                aggregates=["__count"],
            )
        )
        count_dict = {res_id: count for res_id, count in results}
        for record in self:
            record.document_count = count_dict.get(record.id, 0)

    def action_get_attachment_tree_view(self):
        return (
            self.with_context(search_attachments_from_hr_employee=True)
            .employee_id.action_get_attachment_tree_view()
        )
