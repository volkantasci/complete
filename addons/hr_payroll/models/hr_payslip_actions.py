# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging

from odoo import api, fields, models  #
from odoo.exceptions import UserError  #

_logger = logging.getLogger(__name__)  #


class HrPayslipActions(models.Model):  #
    _inherit = "hr.payslip"

    def _check_officer_for_validated_payslips(self):  #
        """Refuse non-officers when the selection contains validated/paid payslips."""
        protected = self.filtered(lambda slip: slip.state in ("validated", "paid"))  #
        if protected and not self.env.user.has_group("hr_payroll.group_hr_payroll_officer"):  #
            raise UserError(
                self.env._(
                    "Validated or paid payslips can be cancelled, reset to draft or "  #
                    "marked unpaid only by Payroll Officers."  #
                )
            )
        return True

    def _get_paid_slips(self):  #
        return self.filtered(lambda slip: slip.state == "paid")  #

    def _raise_paid_slips_error(self, paid_slips, cancel=False):  #
        if not paid_slips:  #
            return
        if len(paid_slips) == 1:  #
            if cancel:  #
                raise UserError(
                    self.env._(
                        "Payslip '%(name)s' is paid and cannot be cancelled directly.",  #
                        name=paid_slips.display_name,
                    )
                )
            raise UserError(
                self.env._(
                    "Payslip '%(name)s' is paid and must be set to unpaid first.",  #
                    name=paid_slips.display_name,
                )
            )
        names = ", ".join(paid_slips.mapped("display_name"))  #
        if cancel:  #
            raise UserError(
                self.env._(
                    "Paid payslips cannot be cancelled directly. "  #
                    "Mark them unpaid first: %(names)s",  #
                    names=names,
                )
            )
        raise UserError(
            self.env._(
                "Paid payslips must be set to unpaid first: %(names)s",  #
                names=names,
            )
        )

    def action_payslip_draft(self):  #
        """Reset validated or cancelled payslips back to draft."""
        self._check_officer_for_validated_payslips()  #
        paid_slips = self._get_paid_slips()  #
        self._raise_paid_slips_error(paid_slips)  #
        for slip in self:  #
            if slip.state == "draft":  #
                continue
            if slip.state == "paid":  #
                slip._give_back_attachment_payments()  #
            if slip.state == "validated":  #
                # Cancel first so draft accounting entries are removed before reset.  #
                slip.action_payslip_cancel()  #
            slip._release_covered_leaves()  #
            slip.write({"state": "draft", "done_date": False, "paid_date": False})  #
            slip._sync_worked_days()  #
            slip.compute_sheet()  #
        return True

    def _release_covered_leaves(self):  #
        self.ensure_one()
        leaves = self.env["hr.leave"].search([  #
            ("employee_id", "=", self.employee_id.id),  #
            ("payslip_state", "!=", "normal"),  #
            ("date_from", "<=", self.date_to),  #
            ("date_to", ">=", self.date_from),  #
        ])
        leaves.write({"payslip_state": "normal"})  #
        return True

    def _check_validation_warnings(self):  #
        """R5: abort validation when an active blocking warning matches."""  #
        self.ensure_one()
        warnings = self.env["hr.payroll.warning"].sudo().search([  #
            ("active", "=", True),
            ("block_payslips", "=", True),  #
        ])
        leaves = self.env["hr.leave"].search([  #
            ("employee_id", "=", self.employee_id.id),  #
            ("state", "=", "validate"),
            ("date_from", "<=", self.date_to),  #
            ("date_to", ">=", self.date_from),  #
        ])
        problems = []
        for warning in warnings:  #
            if warning._matches_record(self):  #
                problems.append((warning, self.display_name))  #
            elif warning.model_id and warning.model_id.model == "hr.leave":  #
                for leave in leaves:  #
                    if warning._matches_record(leave):  #
                        problems.append((warning, leave.display_name))  #
                        break
        if problems:
            details = "\n".join(
                f"- {w.name} ({record}): {(w.description or '').strip()}"  #
                for w, record in problems
            )
            raise UserError(
                self.env._(
                    "Payslip '%(name)s' cannot be validated. "  #
                    "Blocking payroll warnings:\n%(details)s",  #
                    name=self.display_name,
                    details=details,
                )
            )
        return True

    def action_payslip_done(self):  #
        """Validate the payslips after the officer and warning checks."""  #
        if not self.env.user.has_group("hr_payroll.group_hr_payroll_officer"):  #
            raise UserError(
                self.env._(
                    "Only users with Payroll Officer rights can validate payslips."  #
                )
            )
        for slip in self:  #
            if slip.state != "draft":  #
                continue
            slip._check_validation_warnings()  #
            slip.write({
                "state": "validated",
                "done_date": fields.Datetime.now(),  #
                "edited": False,
            })
            slip.message_post(body=self.env._("Payslip validated."))  #
            leaves = self.env["hr.leave"].search([  #
                ("employee_id", "=", slip.employee_id.id),  #
                ("state", "=", "validate"),
                ("date_from", "<=", slip.date_to),  #
                ("date_to", ">=", slip.date_from),  #
            ])
            leaves.write({"payslip_state": "done"})  #
        return True

    def action_validate(self):
        """Entry point used by views and pay runs; delegates to done."""  #
        return self.action_payslip_done()  #

    def action_payslip_cancel(self):  #
        self._check_officer_for_validated_payslips()  #
        paid_slips = self._get_paid_slips()  #
        self._raise_paid_slips_error(paid_slips, cancel=True)  #
        for slip in self:  #
            if slip.state == "paid":  #
                slip._give_back_attachment_payments()  #
            if slip.state == "cancel":  #
                continue
            slip._release_covered_leaves()  #
            slip.write({"state": "cancel"})  #
            slip.message_post(body=self.env._("Payslip cancelled."))  #
        return True

    def _record_attachment_payments(self):  #
        """Record the adjustment payments withheld by these validated payslips."""
        for slip in self:  #
            if slip.state != "paid":  #
                continue
            Payment = self.env["hr.payslip.attachment.payment"]  #
            for attachment in slip.salary_attachment_ids:  #
                if Payment.search_count([  #
                    ("payslip_id", "=", slip.id),
                    ("attachment_id", "=", attachment.id),  #
                ]):
                    continue
                lines = slip.input_line_ids.filtered(  #
                    lambda line, att=attachment: line.salary_attachment_id == att  #
                )
                amount = sum(lines.mapped("amount"))  #
                if amount > 0 and attachment.state == "1_open":  #
                    attachment.record_payment(slip, amount)  #

    def action_payslip_paid(self):  #
        for slip in self:  #
            if slip.state != "validated":  #
                continue
            slip.write({"state": "paid", "paid_date": fields.Date.context_today(slip)})  #
            slip.message_post(body=self.env._("Payslip marked as paid."))  #
            slip._record_attachment_payments()  #
        return True

    def action_payslip_unpaid(self):  #
        self._check_officer_for_validated_payslips()  #
        for slip in self:  #
            if slip.state != "paid":  #
                continue
            slip._give_back_attachment_payments()  #
            slip.write({"state": "validated", "paid_date": False})  #
            slip.message_post(body=self.env._("Payslip marked as unpaid."))  #
        return True

    def action_payslip_payment_report(self, export_format="csv"):  #
        """Open the payment report wizard prefilled with these payslips."""  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payment Report"),  #
            "res_model": "hr.payroll.payment.report.wizard",  #
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_payslip_ids": [(6, 0, self.ids)],  #
                "default_payslip_run_id": self.payslip_run_id.id,  #
                "default_export_format": export_format,  #
                "default_effective_date": fields.Date.context_today(self),  #
            },
        }

    def refund_sheet(self):
        """Create a negated credit-note payslip mirroring this payslip."""  #
        self.ensure_one()
        refund_vals = {
            "employee_id": self.employee_id.id,  #
            "version_id": self.version_id.id,  #
            "struct_id": self.struct_id.id,  #
            "date_from": self.date_from,
            "date_to": self.date_to,
            "company_id": self.company_id.id,  #
            "currency_id": self.currency_id.id,  #
            "credit_note": True,
            "is_refund_payslip": True,
            "origin_payslip_id": self.id,
            "payslip_run_id": self.payslip_run_id.id,  #
        }
        refund = self.create(refund_vals)  #
        for line in self.line_ids:
            self.env["hr.payslip.line"].with_context(  #
                payslip_line_from_compute=True  #
            ).create({  #
                "slip_id": refund.id,
                "salary_rule_id": line.salary_rule_id.id,  #
                "version_id": line.version_id.id,  #
                "employee_id": line.employee_id.id,  #
                "sequence": line.sequence,
                "rate": line.rate,
                "quantity": line.quantity,
                "amount": -line.amount,
            })
        self.write({"is_refunded": True})  #
        return refund

    def action_correct_payslip(self):  #
        """Open the correction wizard for this payslip."""  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Correct Payslip"),  #
            "res_model": "hr.payslip.correction.wizard",  #
            "view_mode": "form",
            "target": "new",
            "context": {"default_payslip_ids": [(6, 0, self.ids)]},  #
        }

    # ------------------------------------------------------------------  #
    # Off-cycle, PDF generation and corrections  #
    # ------------------------------------------------------------------  #

    def action_send_to_off_cycle(self):  #
        """Detach the selected payslips from their pay run (off-cycle)."""
        paid_slips = self._get_paid_slips()  #
        if paid_slips:  #
            raise UserError(
                self.env._(
                    "Paid payslips cannot be sent off-cycle. Mark them unpaid first: %(names)s",  #
                    names=", ".join(paid_slips.mapped("display_name")),
                )
            )
        for slip in self:  #
            if slip.payslip_run_id:  #
                slip.write({"payslip_run_id": False})  #
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("Off-Cycle Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",  #
            "domain": [("id", "in", self.ids)],  #
        }
        if len(self) == 1:  #
            action.update({"view_mode": "form", "res_id": self.id})  #
        return action

    def action_open_duplicates(self):  #
        """Open the duplicate payslips sharing this payslip's period key."""
        self.ensure_one()
        duplicates = self._get_duplicate_payslips()  #
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Duplicate Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",  #
            "domain": [("id", "in", duplicates.ids)],  #
        }

    def _get_duplicate_payslips(self):  #
        """Duplicate key: version, structure, period start and period end only."""
        self.ensure_one()
        if not (self.version_id and self.struct_id and self.date_from and self.date_to):  #
            return self.browse()  #
        domain = [  #
            ("id", "!=", self.id),  #
            ("state", "!=", "cancel"),  #
            ("version_id", "=", self.version_id.id),  #
            ("struct_id", "=", self.struct_id.id),  #
            ("date_from", "=", self.date_from),  #
            ("date_to", "=", self.date_to),  #
        ]
        return self.search(domain)  #

    def action_print_payslip(self):  #
        self.ensure_one()
        report = self.env.ref("hr_payroll.action_report_payslip", raise_if_not_found=False)  #
        if not report:
            raise UserError(self.env._("The payslip PDF report is not configured."))  #
        return self.env["ir.actions.report"]._get_report_action(report, self)  #

    def _generate_pdf(self, report_xmlid="hr_payroll.action_report_payslip"):  #
        """Render and attach the payslip PDF, clearing the queue flag."""  #
        self.ensure_one()
        report = self.env.ref(report_xmlid, raise_if_not_found=False)  #
        if not report:
            return False
        pdf = report._render_qweb_pdf(report_xmlid, res_ids=self.ids)[0]  #
        filename = "%s.pdf" % (self.name or "payslip")  #
        self.env["ir.attachment"].create({  #
            "name": filename,
            "raw": pdf,
            "res_model": self._name,
            "res_id": self.id,
            "mimetype": "application/pdf",  #
        })
        self.write({"queued_for_pdf": False})  #
        self._pdf_post_create(pdf, filename)  #
        return True

    def _pdf_post_create(self, pdf_content, filename):  #
        """Hook for sibling modules archiving payslip PDFs in documents."""  #
        return True

    @api.model
    def _cron_generate_pdf(self):
        """Batch generator processing queued payslip PDFs."""  #
        slips = self.search([("queued_for_pdf", "=", True)], limit=50)  #
        for slip in slips:
            try:
                slip._generate_pdf()
            except Exception as exc:  # pragma: no cover - defensive cron  #
                _logger.warning("Payslip PDF generation failed for %s: %s", slip.name, exc)  #
        return True

    @api.model
    def _cron_update_payroll_data(self):  #
        """Periodic refresh of payroll version, warning and data-file state."""  #
        # Refresh computed issue flags on draft payslips of active employees.  #
        slips = self.search([("state", "=", "draft")], limit=500)  #
        slips._compute_wrong_data_flags()  #
        self._run_payroll_data_update()  #
        return True

    def action_send_by_email(self):  #
        """Send the payslip document to the employee by email."""  #
        template = self.env.ref(
            "hr_payroll.mail_template_new_payslip", raise_if_not_found=False  #
        )
        for slip in self:  #
            if not template or not slip.employee_id.work_email:  #
                raise UserError(
                    self.env._(
                        "No payslip email template or employee work email is configured."  #
                    )
                )
            template.send_mail(slip.id, force_send=True)  #
        return True

    def action_open_salary_attachments(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslip Adjustments"),  #
            "res_model": "hr.salary.attachment",  #
            "view_mode": "form",
            "domain": [("employee_id", "=", self.employee_id.id)],  #
            "context": {"default_employee_id": self.employee_id.id},  #
        }

    def action_open_leaves(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Time Off"),  #
            "res_model": "hr.leave",
            "view_mode": "list,form",
            "domain": [
                ("employee_id", "=", self.employee_id.id),  #
                ("date_from", "<=", self.date_to),  #
                ("date_to", ">=", self.date_from),  #
            ],
        }

    def _has_new_salary_attachment(self):  #
        """R11(b): open adjustment created after this payslip's reference date."""
        self.ensure_one()
        if not (self.employee_id and self.struct_id):  #
            return False
        reference = self.done_date or self.create_date  #
        if not reference:  #
            return False
        rules = self.struct_id.rule_ids.filtered("input_usage_payslip")  #
        if not rules:  #
            rules = self.env["hr.salary.rule"].search([  #
                ("struct_ids", "in", [self.struct_id.id]),  #
                ("input_usage_payslip", "=", True),  #
            ])  #
        if not rules:  #
            return False
        domain = [  #
            ("state", "=", "1_open"),  #
            ("employee_id", "=", self.employee_id.id),  #
            ("salary_rule_id", "in", rules.ids),  #
            ("date_start", "<=", self.date_to or self.date_from),  #
            "|",
            ("date_estimated_end", "=", False),  #
            ("date_estimated_end", ">", self.date_from),  #
            "|",
            ("date_end", "=", False),  #
            ("date_end", ">", self.date_from),  #
            ("create_date", ">", reference),  #
        ]
        if self.company_id:  #
            domain.append(("company_id", "=", self.company_id.id))  #
        return bool(self.env["hr.salary.attachment"].sudo().search_count(domain))  #

    def _give_back_attachment_payments(self):  #
        """R14: reverse adjustment payments when a paid payslip leaves paid."""
        for slip in self:  #
            if slip._has_newer_reversal_payslip():  #
                continue
            Payment = self.env["hr.payslip.attachment.payment"]  #
            payments = Payment.search([("payslip_id", "=", slip.id)])  #
            for payment in payments:  #
                payment.attachment_id._reverse_payment(payment)  #
            payments.unlink()  #
        # R14/F5: keep the payslip/attachment link so a direct re-pay after  #
        # "Mark Unpaid" records the payment again; the link is only a tracking  #
        # relation and does not prevent the adjustment from reopening.  #
        return True

    def _has_newer_reversal_payslip(self):  #
        """True when a newer refund/correction for the same key already reversed payments."""
        self.ensure_one()
        if not (  #
            self.employee_id and self.version_id and self.struct_id  #
            and self.date_from and self.date_to  #
        ):
            return False
        candidates = self.search([  #
            ("id", "!=", self.id),  #
            ("employee_id", "=", self.employee_id.id),  #
            ("version_id", "=", self.version_id.id),  #
            ("struct_id", "=", self.struct_id.id),  #
            ("date_from", "=", self.date_from),  #
            ("date_to", "=", self.date_to),  #
        ])
        for other in candidates:  #
            is_reversal = (  #
                other.is_refund_payslip  #
                or other.is_correction_payslip  #
                or other.origin_payslip_id == self  #
            )
            if not is_reversal:  #
                continue
            if other.create_date and self.create_date and other.create_date > self.create_date:  #
                return True
        return False

