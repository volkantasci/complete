# © 2016 Julien Coux (Camptocamp)
# © 2018 Forest and Biomass Romania SA
# Copyright 2020 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


from odoo import api, models
from odoo.tools.float_utils import float_is_zero


class TrialBalanceReport(models.AbstractModel):
    _name = "report.account_financial_report.trial_balance"
    _description = "Trial Balance Report"
    _inherit = "report.account_financial_report.abstract_report"

    def _get_initial_balances_bs_ml_domain(
        self,
        account_ids,
        journal_ids,
        partner_ids,
        company_id,
        date_from,
        only_posted_moves,
        show_partner_details,
    ):
        accounts_domain = [
            ("company_ids", "in", [company_id]),
            ("include_initial_balance", "=", True),
        ]
        if account_ids:
            accounts_domain += [("id", "in", account_ids)]
        domain = [("date", "<", date_from)]
        accounts = (
            self.env["account.account"]
            .with_context(active_test=False)
            .search(accounts_domain)
        )
        domain += [("account_id", "in", accounts.ids)]
        if company_id:
            domain += [("company_id", "=", company_id)]
        if journal_ids:
            domain += [("journal_id", "in", journal_ids)]
        if partner_ids:
            domain += [("partner_id", "in", partner_ids)]
        if only_posted_moves:
            domain += [("move_id.state", "=", "posted")]
        else:
            domain += [("move_id.state", "in", ["posted", "draft"])]
        if show_partner_details:
            domain += [
                (
                    "account_id.account_type",
                    "in",
                    ["asset_receivable", "liability_payable"],
                )
            ]
        return domain

    def _get_initial_balances_pl_ml_domain(
        self,
        account_ids,
        journal_ids,
        partner_ids,
        company_id,
        date_from,
        only_posted_moves,
        show_partner_details,
        fy_start_date,
    ):
        accounts_domain = [
            ("company_ids", "in", [company_id]),
            ("include_initial_balance", "=", False),
        ]
        if account_ids:
            accounts_domain += [("id", "in", account_ids)]
        domain = [("date", "<", date_from), ("date", ">=", fy_start_date)]
        accounts = (
            self.env["account.account"]
            .with_context(active_test=False)
            .search(accounts_domain)
        )
        domain += [("account_id", "in", accounts.ids)]
        if company_id:
            domain += [("company_id", "=", company_id)]
        if journal_ids:
            domain += [("journal_id", "in", journal_ids)]
        if partner_ids:
            domain += [("partner_id", "in", partner_ids)]
        if only_posted_moves:
            domain += [("move_id.state", "=", "posted")]
        else:
            domain += [("move_id.state", "in", ["posted", "draft"])]
        if show_partner_details:
            domain += [
                (
                    "account_id.account_type",
                    "in",
                    ["asset_receivable", "liability_payable"],
                )
            ]
        return domain

    @api.model
    def _get_period_ml_domain(
        self,
        account_ids,
        journal_ids,
        partner_ids,
        company_id,
        date_to,
        date_from,
        only_posted_moves,
        show_partner_details,
    ):
        domain = [
            (
                "display_type",
                "not in",
                ["line_note", "line_section", "line_subsection"],
            ),
            ("date", ">=", date_from),
            ("date", "<=", date_to),
        ]
        if company_id:
            domain += [("company_id", "=", company_id)]
        if account_ids:
            domain += [("account_id", "in", account_ids)]
        if journal_ids:
            domain += [("journal_id", "in", journal_ids)]
        if partner_ids:
            domain += [("partner_id", "in", partner_ids)]
        if only_posted_moves:
            domain += [("move_id.state", "=", "posted")]
        else:
            domain += [("move_id.state", "in", ["posted", "draft"])]
        if show_partner_details:
            domain += [
                (
                    "account_id.account_type",
                    "in",
                    ["asset_receivable", "liability_payable"],
                )
            ]
        return domain

    def _get_initial_balance_fy_pl_ml_domain(
        self,
        account_ids,
        journal_ids,
        partner_ids,
        company_id,
        fy_start_date,
        only_posted_moves,
        show_partner_details,
    ):
        accounts_domain = [
            ("company_ids", "in", [company_id]),
            ("include_initial_balance", "=", False),
        ]
        if account_ids:
            accounts_domain += [("id", "in", account_ids)]
        domain = [("date", "<", fy_start_date)]
        accounts = (
            self.env["account.account"]
            .with_context(active_test=False)
            .search(accounts_domain)
        )
        domain += [("account_id", "in", accounts.ids)]
        if company_id:
            domain += [("company_id", "=", company_id)]
        if journal_ids:
            domain += [("journal_id", "in", journal_ids)]
        if partner_ids:
            domain += [("partner_id", "in", partner_ids)]
        if only_posted_moves:
            domain += [("move_id.state", "=", "posted")]
        else:
            domain += [("move_id.state", "in", ["posted", "draft"])]
        if show_partner_details:
            domain += [
                (
                    "account_id.account_type",
                    "in",
                    ["asset_receivable", "liability_payable"],
                )
            ]
        return domain

    def _get_pl_initial_balance(
        self,
        account_ids,
        journal_ids,
        partner_ids,
        company_id,
        fy_start_date,
        only_posted_moves,
        show_partner_details,
        foreign_currency,
    ):
        domain = self._get_initial_balance_fy_pl_ml_domain(
            account_ids,
            journal_ids,
            partner_ids,
            company_id,
            fy_start_date,
            only_posted_moves,
            show_partner_details,
        )
        initial_balances = self.env["account.move.line"].formatted_read_group(
            domain=domain,
            aggregates=["balance:sum", "amount_currency:sum"],
            groupby=["account_id", "currency_id"],
        )
        pl_initial_balance = 0.0
        pl_initial_currency_balance = 0.0
        for initial_balance in initial_balances:
            pl_initial_balance += initial_balance["balance:sum"]
            if foreign_currency:
                pl_initial_currency_balance += round(
                    initial_balance["amount_currency:sum"], 2
                )
        return pl_initial_balance, pl_initial_currency_balance

    @api.model
    def _compute_account_amount(
        self, total_amount, tb_initial_acc, tb_period_acc, foreign_currency
    ):
        for tb in tb_period_acc:
            acc_id = tb["account_id"][0]
            total_amount[acc_id] = self._prepare_total_amount(
                tb,
                foreign_currency,
                total_amount.get(acc_id),
                initial=False,
            )
            if "__context" in tb and "group_by" in tb["__context"]:
                group_by = tb["__context"]["group_by"][0]
                total_amount[acc_id]["group_by"] = group_by
                gb_data = total_amount[acc_id].setdefault("group_by_data", {})
                tb_grouped = self.env["account.move.line"].formatted_read_group(
                    domain=tb["__domain"],
                    aggregates=[
                        "debit:sum",
                        "credit:sum",
                        "balance:sum",
                        "amount_currency:sum",
                    ],
                    groupby=group_by,
                )
                for tb2 in tb_grouped:
                    gb_id = tb2[group_by][0] if tb2[group_by] else 0
                    gb_data[gb_id] = self._prepare_total_amount(
                        tb2,
                        foreign_currency,
                        gb_data.get(gb_id),
                        initial=False,
                    )
        for tb in tb_initial_acc:
            acc_id = tb["account_id"]
            if acc_id not in total_amount.keys():
                total_amount[acc_id] = self._prepare_total_amount(tb, foreign_currency)
                total_amount[acc_id]["group_by_data"] = {}
                total_amount[acc_id]["group_by_data"][0] = self._prepare_total_amount(
                    tb, foreign_currency
                )
            else:
                total_amount[acc_id]["initial_balance"] += (
                    tb["balance"] if "balance" in tb else tb["balance:sum"]
                )
                total_amount[acc_id]["ending_balance"] += (
                    tb["balance"] if "balance" in tb else tb["balance:sum"]
                )
                if foreign_currency:
                    amount_currency = (
                        tb["amount_currency"]
                        if "amount_currency" in tb
                        else tb["amount_currency:sum"]
                    )
                    total_amount[acc_id]["initial_currency_balance"] += round(
                        amount_currency, 2
                    )
                    total_amount[acc_id]["ending_currency_balance"] += round(
                        amount_currency, 2
                    )
                if "group_by_data" in tb:
                    for gb_key in list(tb["group_by_data"]):
                        tb2 = tb["group_by_data"][gb_key]
                        if "group_by_data" in total_amount[acc_id]:
                            if gb_key not in total_amount[acc_id]["group_by_data"]:
                                total_amount[acc_id]["group_by_data"][gb_key] = (
                                    self._prepare_total_amount(tb2, foreign_currency)
                                )
                            else:
                                total_amount[acc_id]["group_by_data"][gb_key][
                                    "initial_balance"
                                ] += tb2["balance"]
                                total_amount[acc_id]["group_by_data"][gb_key][
                                    "ending_balance"
                                ] += tb2["balance"]
                                if foreign_currency:
                                    total_amount[acc_id]["group_by_data"][gb_key][
                                        "initial_currency_balance"
                                    ] = round(tb2["amount_currency"], 2)
                                    total_amount[acc_id]["group_by_data"][gb_key][
                                        "ending_currency_balance"
                                    ] += round(tb2["amount_currency"], 2)
        return total_amount

    @api.model
    def _prepare_total_amount(
        self, tb, foreign_currency, total_amount=None, initial=True
    ):
        balance = tb["balance"] if "balance" in tb else tb["balance:sum"]
        if foreign_currency:
            amount_currency = (
                tb["amount_currency"]
                if "amount_currency" in tb
                else tb["amount_currency:sum"]
            )
        if total_amount is None:
            total_amount = {
                "credit": 0.0,
                "debit": 0.0,
                "balance": 0.0,
                "initial_balance": balance if initial else 0.0,
                "ending_balance": balance if initial else 0.0,
            }
            if foreign_currency:
                total_amount["initial_currency_balance"] = (
                    round(amount_currency, 2) if initial else 0.0
                )
                total_amount["ending_currency_balance"] = (
                    round(amount_currency, 2) if initial else 0.0
                )
        elif initial:
            total_amount["initial_balance"] += balance
            total_amount["ending_balance"] += balance
            if foreign_currency:
                total_amount["initial_currency_balance"] += round(amount_currency, 2)
                total_amount["ending_currency_balance"] += round(amount_currency, 2)
        if not initial:
            total_amount["credit"] += (
                tb["credit"] if "credit" in tb else tb["credit:sum"]
            )
            total_amount["debit"] += tb["debit"] if "debit" in tb else tb["debit:sum"]
            total_amount["balance"] += balance
            total_amount["ending_balance"] += balance
            if foreign_currency:
                total_amount["ending_currency_balance"] += round(amount_currency, 2)
        return total_amount

    @api.model
    def _compute_acc_prt_amount(
        self, total_amount, tb, acc_id, prt_id, foreign_currency
    ):
        # Add keys to dict if not exists
        if acc_id not in total_amount:
            total_amount[acc_id] = self._prepare_total_amount(tb, foreign_currency)
        if prt_id not in total_amount[acc_id]:
            total_amount[acc_id][prt_id] = self._prepare_total_amount(
                tb, foreign_currency
            )
        else:
            # Increase balance field values
            total_amount[acc_id][prt_id]["initial_balance"] += (
                tb["balance"] if "balance" in tb else tb["balance:sum"]
            )
            total_amount[acc_id][prt_id]["ending_balance"] += (
                tb["balance"] if "balance" in tb else tb["balance:sum"]
            )
            if foreign_currency:
                amount_currency = (
                    tb["amount_currency"]
                    if "amount_currency" in tb
                    else tb["amount_currency:sum"]
                )
                total_amount[acc_id][prt_id]["initial_currency_balance"] += round(
                    amount_currency, 2
                )
                total_amount[acc_id][prt_id]["ending_currency_balance"] += round(
                    amount_currency, 2
                )
        total_amount[acc_id][prt_id]["partner_name"] = (
            tb["partner_id"][1] if tb["partner_id"] else self.env._("Missing Partner")
        )
        return total_amount

    @api.model
    def _compute_partner_amount(
        self, total_amount, tb_initial_prt, tb_period_prt, foreign_currency
    ):
        partners_ids = set()
        partners_data = {}
        for tb in tb_period_prt:
            acc_id = tb["account_id"][0]
            prt_id = tb["partner_id"][0] if tb["partner_id"] else 0
            balance = tb["balance"] if "balance" in tb else tb["balance:sum"]
            if prt_id not in partners_ids:
                partner_name = (
                    tb["partner_id"][1]
                    if tb["partner_id"]
                    else self.env._("Missing Partner")
                )
                partners_data.update({prt_id: {"id": prt_id, "name": partner_name}})
            if prt_id not in total_amount[acc_id]:
                total_amount[acc_id][prt_id] = self._prepare_total_amount(
                    tb, foreign_currency
                )
            else:
                total_amount[acc_id][prt_id]["ending_balance"] += balance
            total_amount[acc_id][prt_id]["credit"] += (
                tb["credit"] if "credit" in tb else tb["credit:sum"]
            )
            total_amount[acc_id][prt_id]["debit"] += (
                tb["debit"] if "debit" in tb else tb["debit:sum"]
            )
            total_amount[acc_id][prt_id]["balance"] += balance
            total_amount[acc_id][prt_id]["initial_balance"] = 0.0
            total_amount[acc_id][prt_id]["partner_name"] = partners_data[prt_id]["name"]
            partners_ids.add(prt_id)
        for tb in tb_initial_prt:
            acc_id = tb["account_id"][0]
            prt_id = tb["partner_id"][0] if tb["partner_id"] else 0
            if prt_id not in partners_ids:
                partner_name = (
                    tb["partner_id"][1]
                    if tb["partner_id"]
                    else self.env._("Missing Partner")
                )
                partners_data.update({prt_id: {"id": prt_id, "name": partner_name}})
            total_amount = self._compute_acc_prt_amount(
                total_amount, tb, acc_id, prt_id, foreign_currency
            )
        # sort on partner_name
        # total_amount is a dictionary by account id that contains direct totalized
        # values for that account (credit, debit, balance...), but also other integer
        # keys that represents partner ids with the detail of each of them, and one
        # of the partner id keys is 0 for those with no partner
        for acc_id, total_data in total_amount.items():
            tmp_list = sorted(
                total_data.items(),
                key=lambda x: ("\xff" if not x[0] else x[1]["partner_name"])
                if isinstance(x[0], int)
                else "!",  # ~ is the last ASCII printable char, and ! the first
            )
            total_amount[acc_id] = {}
            for key, value in tmp_list:
                total_amount[acc_id][key] = value
        return total_amount, partners_data

    def _remove_accounts_at_cero(self, total_amount, show_partner_details, company):
        def is_removable(d):
            rounding = company.currency_id.rounding
            return (
                float_is_zero(d["initial_balance"], precision_rounding=rounding)
                and float_is_zero(d["credit"], precision_rounding=rounding)
                and float_is_zero(d["debit"], precision_rounding=rounding)
                and float_is_zero(d["ending_balance"], precision_rounding=rounding)
            )

        accounts_to_remove = []
        for acc_id, ta_data in total_amount.items():
            if is_removable(ta_data):
                accounts_to_remove.append(acc_id)
            elif show_partner_details:
                partner_to_remove = []
                for key, value in ta_data.items():
                    # If the show_partner_details option is checked,
                    # the partner data is in the same account data dict
                    # but with the partner id as the key
                    if isinstance(key, int) and is_removable(value):
                        partner_to_remove.append(key)
                for partner_id in partner_to_remove:
                    del ta_data[partner_id]
        for account_id in accounts_to_remove:
            del total_amount[account_id]

    # flake8: noqa: C901
    @api.model
    def _get_data(
        self,
        account_ids,
        journal_ids,
        partner_ids,
        company_id,
        date_to,
        date_from,
        foreign_currency,
        only_posted_moves,
        show_partner_details,
        hide_account_at_0,
        unaffected_earnings_account,
        fy_start_date,
        grouped_by,
    ):
        accounts_domain = [("company_ids", "in", [company_id])]
        if account_ids:
            accounts_domain += [("id", "in", account_ids)]
            # If explicit list of accounts is provided,
            # don't include unaffected earnings account
            unaffected_earnings_account = False
        accounts = (
            self.env["account.account"]
            .with_context(active_test=False)
            .search(accounts_domain)
        )
        tb_initial_acc = []
        for account in accounts:
            tb_initial_acc.append(
                {"account_id": account.id, "balance": 0.0, "amount_currency": 0.0}
            )
        groupby_fields = ["account_id", "currency_id"]
        if grouped_by:
            groupby_fields.append("analytic_account_ids")
        initial_domain_bs = self._get_initial_balances_bs_ml_domain(
            account_ids,
            journal_ids,
            partner_ids,
            company_id,
            date_from,
            only_posted_moves,
            show_partner_details,
        )
        tb_initial_acc_bs = self.env["account.move.line"].formatted_read_group(
            domain=initial_domain_bs,
            aggregates=["balance:sum", "amount_currency:sum"],
            groupby=groupby_fields + ["account_id"],
        )
        initial_domain_pl = self._get_initial_balances_pl_ml_domain(
            account_ids,
            journal_ids,
            partner_ids,
            company_id,
            date_from,
            only_posted_moves,
            show_partner_details,
            fy_start_date,
        )
        tb_initial_acc_pl = self.env["account.move.line"].formatted_read_group(
            domain=initial_domain_pl,
            aggregates=["amount_currency:sum", "balance:sum"],
            groupby=groupby_fields + ["account_id"],
        )
        tb_initial_acc_rg = tb_initial_acc_bs + tb_initial_acc_pl
        for account_rg in tb_initial_acc_rg:
            element = list(
                filter(
                    lambda acc_dict: acc_dict["account_id"]
                    == account_rg["account_id"][0],
                    tb_initial_acc,
                )
            )
            if element:
                element[0]["balance"] += account_rg["balance:sum"]
                element[0]["amount_currency"] += account_rg["amount_currency:sum"]
                if "__context" in account_rg and "group_by" in account_rg["__context"]:
                    group_by = account_rg["__context"]["group_by"][0]
                    gb_data = {}
                    account_rg_grouped = self.env[
                        "account.move.line"
                    ].formatted_read_group(
                        domain=account_rg["__domain"],
                        groupby=[group_by],
                    )
                    for a_rg2 in account_rg_grouped:
                        gb_id = a_rg2[group_by][0] if a_rg2[group_by] else 0
                        gb_data[gb_id] = {
                            "balance": a_rg2["balance"],
                            "amount_currency": a_rg2["amount_currency"],
                        }
                    element[0]["group_by"] = group_by
                    element[0]["group_by_data"] = gb_data
        if hide_account_at_0:
            tb_initial_acc = [p for p in tb_initial_acc if p["balance"] != 0]

        period_domain = self._get_period_ml_domain(
            account_ids,
            journal_ids,
            partner_ids,
            company_id,
            date_to,
            date_from,
            only_posted_moves,
            show_partner_details,
        )
        tb_period_acc = self.env["account.move.line"].formatted_read_group(
            domain=period_domain,
            aggregates=[
                "amount_currency:sum",
                "debit:sum",
                "credit:sum",
                "balance:sum",
            ],
            groupby=groupby_fields + ["account_id"],
        )

        if show_partner_details:
            tb_initial_prt_bs = self.env["account.move.line"].formatted_read_group(
                domain=initial_domain_bs,
                aggregates=["amount_currency:sum", "balance:sum"],
                groupby=["account_id", "partner_id", "currency_id"],
            )
            tb_initial_prt_pl = self.env["account.move.line"].formatted_read_group(
                domain=initial_domain_pl,
                aggregates=["amount_currency:sum", "balance:sum"],
                groupby=["account_id", "partner_id", "currency_id"],
            )
            tb_initial_prt = tb_initial_prt_bs + tb_initial_prt_pl
            if hide_account_at_0:
                tb_initial_prt = [p for p in tb_initial_prt if p["balance:sum"] != 0]
            tb_period_prt = self.env["account.move.line"].formatted_read_group(
                domain=period_domain,
                aggregates=[
                    "amount_currency:sum",
                    "debit:sum",
                    "credit:sum",
                    "balance:sum",
                    "amount_currency:sum",
                ],
                groupby=["account_id", "currency_id", "partner_id"],
            )
        total_amount = {}
        partners_data = []
        total_amount = self._compute_account_amount(
            total_amount, tb_initial_acc, tb_period_acc, foreign_currency
        )
        if show_partner_details:
            total_amount, partners_data = self._compute_partner_amount(
                total_amount, tb_initial_prt, tb_period_prt, foreign_currency
            )
        # Remove accounts a 0 from collections
        if hide_account_at_0:
            company = self.env["res.company"].browse(company_id)
            self._remove_accounts_at_cero(total_amount, show_partner_details, company)

        accounts_ids = list(total_amount.keys())
        unaffected_id = unaffected_earnings_account
        if unaffected_id:
            if unaffected_id not in accounts_ids:
                accounts_ids.append(unaffected_id)
                total_amount[unaffected_id] = {}
                total_amount[unaffected_id]["initial_balance"] = 0.0
                total_amount[unaffected_id]["balance"] = 0.0
                total_amount[unaffected_id]["credit"] = 0.0
                total_amount[unaffected_id]["debit"] = 0.0
                total_amount[unaffected_id]["ending_balance"] = 0.0
                if foreign_currency:
                    total_amount[unaffected_id]["amount_currency"] = 0
                    total_amount[unaffected_id]["initial_currency_balance"] = 0.0
                    total_amount[unaffected_id]["ending_currency_balance"] = 0.0
            if grouped_by:
                total_amount[unaffected_id]["group_by"] = grouped_by
                total_amount[unaffected_id]["group_by_data"] = {}
                # Fix to prevent side effects
                if (
                    foreign_currency
                    and "amount_currency" not in total_amount[unaffected_id]
                ):
                    total_amount[unaffected_id]["amount_currency"] = 0
                group_by_data_item = self._prepare_total_amount(
                    total_amount[unaffected_id], foreign_currency
                )
                total_amount[unaffected_id]["group_by_data"][0] = group_by_data_item
        accounts_data = self._get_accounts_data(accounts_ids)
        (
            pl_initial_balance,
            pl_initial_currency_balance,
        ) = self._get_pl_initial_balance(
            account_ids,
            journal_ids,
            partner_ids,
            company_id,
            fy_start_date,
            only_posted_moves,
            show_partner_details,
            foreign_currency,
        )
        if unaffected_id:
            total_amount[unaffected_id]["ending_balance"] += pl_initial_balance
            total_amount[unaffected_id]["initial_balance"] += pl_initial_balance
            if foreign_currency:
                total_amount[unaffected_id]["ending_currency_balance"] += (
                    pl_initial_currency_balance
                )
                total_amount[unaffected_id]["initial_currency_balance"] += (
                    pl_initial_currency_balance
                )
            if grouped_by:
                total_amount[unaffected_id]["group_by_data"][0]["ending_balance"] = (
                    total_amount[unaffected_id]["ending_balance"]
                )
                total_amount[unaffected_id]["group_by_data"][0]["initial_balance"] = (
                    total_amount[unaffected_id]["initial_balance"]
                )
                if foreign_currency:
                    total_amount[unaffected_id]["group_by_data"][0][
                        "ending_currency_balance"
                    ] = total_amount[unaffected_id]["ending_currency_balance"]
                    total_amount[unaffected_id]["group_by_data"][0][
                        "initial_currency_balance"
                    ] = total_amount[unaffected_id]["initial_currency_balance"]
        return total_amount, accounts_data, partners_data

    def _get_data_grouped(self, total_amount, accounts_data, foreign_currency):
        """Get the data grouped by analytical account instead of as used
        "without grouping".
        """
        trial_balance = {}
        total_amount_grouped = {"type": "total", "name": self.env._("TOTAL")}
        f_names = [
            "credit",
            "debit",
            "balance",
            "initial_balance",
            "ending_balance",
            "initial_currency_balance",
            "ending_currency_balance",
        ]
        for f_name in f_names:
            total_amount_grouped[f_name] = 0
        for a_id in list(total_amount.keys()):
            for key in list(total_amount[a_id]["group_by_data"].keys()):
                total_amount_item2 = total_amount[a_id]["group_by_data"][key]
                if key not in trial_balance:
                    trial_balance[key] = {}
                    for f_name in f_names:
                        if f_name in total_amount_item2:
                            trial_balance[key][f_name] = 0
                    trial_balance[key]["account_data"] = {}
                for f_name in f_names:
                    if f_name in total_amount_item2:
                        trial_balance[key][f_name] += total_amount_item2[f_name]
                # Prepare data_item
                data_item = total_amount_item2
                data_item["type"] = "account_type"
                data_item["id"] = a_id
                data_item["name"] = accounts_data[a_id]["name"]
                data_item["code"] = accounts_data[a_id]["code"]
                if foreign_currency:
                    data_item["currency_id"] = accounts_data[a_id]["currency_id"]
                    data_item["currency_name"] = accounts_data[a_id]["currency_name"]
                trial_balance[key]["account_data"][a_id] = data_item
        analytic_account_ids = list(trial_balance.keys())
        aa_data = {}
        aaa_model = self.env["account.analytic.account"].with_context(active_test=False)
        analytic_accounts = aaa_model.search_read(
            domain=[("id", "in", analytic_account_ids)],
            fields=["display_name"],
        )
        for aa in analytic_accounts:
            aa_data[aa["id"]] = aa
        for aa_id in analytic_account_ids:
            trial_balance[aa_id]["id"] = aa_id
            trial_balance[aa_id]["type"] = "analytic_account_type"
            trial_balance[aa_id]["name"] = (
                aa_data[aa_id]["display_name"]
                if aa_id in aa_data
                else self.env._("Without analytic account")
            )
            account_data_item = list(trial_balance[aa_id]["account_data"].values())
            account_data_item = sorted(account_data_item, key=lambda k: k["code"])
            trial_balance[aa_id]["account_data"] = account_data_item
            for f_name in f_names:
                if f_name in trial_balance[aa_id]:
                    total_amount_grouped[f_name] += trial_balance[aa_id][f_name]
        trial_balance = list(trial_balance.values())
        trial_balance = sorted(trial_balance, key=lambda k: k["name"])
        return trial_balance, total_amount_grouped

    def _get_prefix_parents(self, accounts):
        """Map code -> parent account for the codes that may hold an account
        without a parent of ``accounts`` (see ``_get_account_ancestors``).

        Two queries for the whole report, whatever the number of accounts.
        """
        prefixes = {
            account.code[:size]
            for account in accounts
            if not account.parent_id and account.code
            for size in range(2, len(account.code))
        }
        if not prefixes:
            return {}
        Account = accounts.with_context(active_test=False)
        candidates = Account.search(
            [
                ("company_ids", "in", accounts.env.company.ids),
                ("code", "in", list(prefixes)),
            ]
        )
        if not candidates:
            return {}
        # only accounts that are parents of other accounts of the company (a
        # child of another company, possible under an account shared with
        # it, does not make a group of this company's report)
        parents = Account.browse(
            parent.id
            for [parent] in Account._read_group(
                [
                    ("parent_id", "in", candidates.ids),
                    ("company_ids", "in", accounts.env.company.ids),
                ],
                ["parent_id"],
            )
        )
        return {parent.code: parent for parent in parents}

    def _get_prefix_parent(self, account, prefix_parents):
        """The parent account whose code is the longest proper prefix of at
        least two characters of ``account``'s code, if any (see
        ``_get_account_ancestors``)."""
        code = account.code or ""
        for size in range(len(code) - 1, 1, -1):
            closest = prefix_parents.get(code[:size])
            if closest:
                return closest
        return account.browse()

    def _get_account_ancestors(self, account, prefix_parents, is_parent=False):
        """Return the ancestors of ``account``, the root first.

        They are its parent accounts. An account without a parent, such as the
        bank and cash accounts a chart creates for its journals (``102001``,
        ``100001`` on the Turkish chart, whose class ``1`` and group ``10`` are
        inactive parent accounts), is placed under the parent account whose
        code is its longest proper prefix of at least two characters (a
        group, not a bare class: ``999999`` stays out of class ``9``), and
        that account's own ancestors. An account without a parent that holds
        other rows of the report (``is_parent``, see ``_get_groups_data``)
        stays a root, so that those rows stay below it. This applies to every chart and is close to, not the
        same as, 19.0's account groups, which held every account of their
        code prefix: here no one-character class takes an account, and only
        parent accounts of the report's company count; only the
        made-up ledger rows (``_get_missing_ledger_prefix``) are limited to
        the Turkish chart. ``prefix_parents`` comes from
        ``_get_prefix_parents``.
        """
        if account.parent_id:
            return account.parent_ids - account
        if is_parent:
            return account.browse()
        return self._get_prefix_parent(account, prefix_parents).parent_ids

    # Charts read at the class, group and 3-digit ledger levels whose
    # ledgers are not all accounts (see _get_missing_ledger_prefix).
    _uniform_ledger_charts = ("tr",)

    def _get_missing_ledger_prefix(self, account, ancestors, cache):
        """Return the 3-digit ledger prefix to show above ``account``, if any.

        Only for the Turkish uniform chart (``_uniform_ledger_charts``), read
        at the class (1 digit), group (2 digits) and ledger (3 digits) levels.
        Other charts with parent accounts (l10n_cn puts ``1001`` directly
        under ``10``) are left as they are. In 20.0's l10n_tr most ledgers are
        accounts (``120`` is ``120000``, child of group ``12``), but ``100``
        (cash) and ``102`` (banks) are not: the journal accounts (``100002``,
        ``102001``) and ``102997``-``102999`` sit directly under group ``10``.
        Such an account, longer than three characters, placed directly under
        the 2-character group of its code, gets a ledger row for its
        3-character prefix when no account carries that ledger: one whose
        code is the prefix, active or parent of other accounts of the
        company; or one whose code is the prefix padded with zeros to the
        account's length, parent of other accounts of the company, or active
        with no other account of the prefix beside it under the group (one
        whose parent is the group, or one without a parent, which the report
        places under the group of its code) (``120000`` is the ledger 120, but
        ``702000`` "Basic Salary", next to ``702100``-``702500`` under
        group ``70``, is one of the ledger 702's accounts).
        """
        if account.env.company.chart_template not in self._uniform_ledger_charts:
            return False
        code = account.code or ""
        if len(code) <= 3 or not ancestors or ancestors[-1].code != code[:2]:
            return False
        prefix = code[:3]
        padded = prefix.ljust(len(code), "0")
        key = (padded, ancestors[-1].id)
        if key not in cache:
            Account = account.with_context(active_test=False)
            company_domain = [("company_ids", "in", account.env.company.ids)]
            ledgers = Account.search(
                company_domain + [("code", "in", (prefix, padded))]
            )
            active_codes = set(ledgers.filtered("active").mapped("code"))
            cache[key] = bool(
                Account.search_count(
                    company_domain + [("parent_id", "in", ledgers.ids)], limit=1
                )
                or prefix in active_codes
                or padded in active_codes
                and not Account.search_count(
                    company_domain
                    + [
                        ("code", "=like", f"{prefix}%"),
                        ("id", "not in", ledgers.ids),
                        "|",
                        ("parent_id", "=", ancestors[-1].id),
                        ("parent_id", "=", False),
                    ],
                    limit=1,
                )
            )
        return False if cache[key] else prefix

    def _get_chart_ledger_codes(self, company, cache=None):
        """The account codes of the company's chart template as the template
        writes them, before the chart pads the codes of its active accounts
        with zeros (``601`` for ``601000``, ``702000`` for ``702000``)."""
        cache = {} if cache is None else cache
        key = ("chart_codes", company.chart_template)
        if key not in cache:
            codes = set()
            if company.chart_template:
                data = (
                    self.env["account.chart.template"]
                    .with_company(company)
                    ._get_chart_template_data(company.chart_template)
                )
                codes = {
                    vals["code"]
                    for vals in data.get("account.account", {}).values()
                    if vals.get("code")
                }
            cache[key] = codes
        return cache[key]

    def _get_ledger_prefix_name(self, prefix, company, padded=None, cache=None):
        """The label of a ledger row made for ``prefix``: the name of the
        account that is that ledger: the account whose code is the prefix,
        or the account whose code is the prefix padded with zeros
        (``padded``) when the chart template defines the ledger as the bare
        prefix, which the chart padded (``600`` became ``600000``, whose row
        a copy ``600001`` beside it turned into a made-up one). Not the name
        of an account the template defines under its full code (``702000``
        "Basic Salary"), which is one of the ledger's accounts, nor of an
        account the chart does not define (a user's ``100000``): neither is
        the chart's ledger. Else what the company setup uses the prefix for
        (several joined by " / " when the bank, cash or transfer prefixes
        are equal), else empty (the code alone).

        The rule reads the template's codes, not XML ids: an account a user
        creates, imports or copies has none, and a template is free to name
        its records, so an XML id says nothing reliable about the code the
        template gave."""
        Account = self.env["account.account"].with_company(company)
        for code in (prefix, padded):
            if not code:
                continue
            ledger = Account.with_context(active_test=False).search(
                [("company_ids", "in", company.ids), ("code", "=", code)], limit=1
            )
            if ledger and (
                code == prefix
                or prefix in self._get_chart_ledger_codes(company, cache)
            ):
                return ledger.name
        labels = [
            label
            for setup_prefix, label in (
                (company.bank_account_code_prefix, self.env._("Bank")),
                (company.cash_account_code_prefix, self.env._("Cash")),
                (company.transfer_account_code_prefix, self.env._("Transfers")),
            )
            if setup_prefix == prefix
        ]
        return " / ".join(labels)

    def _get_groups_data(
        self, accounts_data, total_amount, foreign_currency, company=None
    ):
        """Return the hierarchy rows of the report.

        Odoo 20 has no account groups: the hierarchy is given by the parent
        accounts (``account.account.parent_id``). Each parent account becomes a
        "group" row with the amounts of its own journal items and of all its
        descendant accounts.
        """
        accounts = (
            self.env["account.account"]
            .with_company(company or self.env.company)
            .with_context(active_test=False)
            .browse(list(accounts_data.keys()))
        )
        amount_keys = [
            "initial_balance",
            "debit",
            "credit",
            "balance",
            "ending_balance",
        ]
        if foreign_currency:
            amount_keys += ["initial_currency_balance", "ending_currency_balance"]
        groups_data = {}
        ledger_cache = {}
        prefix_parents = self._get_prefix_parents(accounts)
        # The accounts that hold rows of this report: the ancestors of its
        # rows, and the parent accounts that take a row without a parent by
        # its code prefix. A child that is no row of the report (of another
        # company, archived or without amounts when those are hidden) does
        # not keep an account without a parent out of the group of its code.
        parent_ids = {
            parent_id
            for account in accounts
            for parent_id in (account.parent_ids - account).ids
        }
        parent_ids |= {
            self._get_prefix_parent(account, prefix_parents).id
            for account in accounts
            if not account.parent_id and account.id not in parent_ids
        } - {False}
        for account in accounts:
            ancestors = self._get_account_ancestors(
                account, prefix_parents, is_parent=account.id in parent_ids
            )
            path = ancestors.mapped(lambda acc: acc.code or "")
            prefix = self._get_missing_ledger_prefix(account, ancestors, ledger_cache)
            if prefix:
                key = f"ledger_{prefix}"
                if key not in groups_data:
                    groups_data[key] = {
                        "id": False,
                        "code": prefix,
                        "name": self._get_ledger_prefix_name(
                            prefix,
                            accounts.env.company,
                            prefix.ljust(len(account.code), "0"),
                            ledger_cache,
                        ),
                        "parent_id": ancestors[-1].id,
                        "type": "group_type",
                        "complete_code": " / ".join(path + [prefix]),
                        "account_ids": [],
                        **dict.fromkeys(amount_keys, 0.0),
                    }
                group_data = groups_data[key]
                group_data["account_ids"].append(account.id)
                for amount_key in amount_keys:
                    group_data[amount_key] += total_amount[account.id][amount_key]
                path = path + [prefix]
            accounts_data[account.id]["complete_code"] = " / ".join(
                path + [account.code or ""]
            )
            for depth, parent in enumerate(ancestors):
                if parent.id not in groups_data:
                    groups_data[parent.id] = {
                        "id": parent.id,
                        "code": parent.code,
                        "name": parent.name,
                        "parent_id": ancestors[depth - 1].id if depth else False,
                        "type": "group_type",
                        "complete_code": " / ".join(
                            ancestors[: depth + 1].mapped(lambda acc: acc.code or "")
                        ),
                        "account_ids": [],
                        **dict.fromkeys(amount_keys, 0.0),
                    }
                group_data = groups_data[parent.id]
                group_data["account_ids"].append(account.id)
                for amount_key in amount_keys:
                    group_data[amount_key] += total_amount[account.id][amount_key]
        # A parent account with its own journal items is displayed only once,
        # as a group row that also includes its own amounts.
        for group_id, group_data in groups_data.items():
            if group_id in accounts_data:
                group_data["account_ids"].append(group_id)
                for amount_key in amount_keys:
                    group_data[amount_key] += total_amount[group_id][amount_key]
        return groups_data

    def _get_report_values(self, docids, data):
        res = super()._get_report_values(docids, data)
        show_partner_details = data["show_partner_details"]
        wizard_id = data["wizard_id"]
        company = self.env["res.company"].browse(data["company_id"])
        company_id = data["company_id"]
        partner_ids = data["partner_ids"]
        journal_ids = data["journal_ids"]
        account_ids = data["account_ids"]
        date_to = data["date_to"]
        date_from = data["date_from"]
        hide_account_at_0 = data["hide_account_at_0"]
        show_hierarchy = data["show_hierarchy"]
        show_hierarchy_level = data["show_hierarchy_level"]
        foreign_currency = data["foreign_currency"]
        only_posted_moves = data["only_posted_moves"]
        unaffected_earnings_account = data["unaffected_earnings_account"]
        fy_start_date = data["fy_start_date"]
        grouped_by = data["grouped_by"]
        total_amount, accounts_data, partners_data = self._get_data(
            account_ids,
            journal_ids,
            partner_ids,
            company_id,
            date_to,
            date_from,
            foreign_currency,
            only_posted_moves,
            show_partner_details,
            hide_account_at_0,
            unaffected_earnings_account,
            fy_start_date,
            grouped_by,
        )
        trial_balance_grouped = False
        total_amount_grouped = False
        if grouped_by:
            trial_balance_grouped, total_amount_grouped = self._get_data_grouped(
                total_amount, accounts_data, foreign_currency
            )
        trial_balance = []
        if not show_partner_details:
            for account_id in accounts_data.keys():
                accounts_data[account_id].update(
                    {
                        "initial_balance": total_amount[account_id]["initial_balance"],
                        "credit": total_amount[account_id]["credit"],
                        "debit": total_amount[account_id]["debit"],
                        "balance": total_amount[account_id]["balance"],
                        "ending_balance": total_amount[account_id]["ending_balance"],
                        "group_by": (
                            total_amount[account_id]["group_by"]
                            if "group_by" in total_amount[account_id]
                            else False
                        ),
                        "group_by_data": (
                            total_amount[account_id]["group_by_data"]
                            if "group_by_data" in total_amount[account_id]
                            else False
                        ),
                        "type": "account_type",
                    }
                )
                if foreign_currency:
                    accounts_data[account_id].update(
                        {
                            "ending_currency_balance": total_amount[account_id][
                                "ending_currency_balance"
                            ],
                            "initial_currency_balance": total_amount[account_id][
                                "initial_currency_balance"
                            ],
                        }
                    )
            if show_hierarchy:
                groups_data = self._get_groups_data(
                    accounts_data, total_amount, foreign_currency, company
                )
                trial_balance = list(groups_data.values())
                trial_balance += [
                    account_data
                    for account_id, account_data in accounts_data.items()
                    if account_id not in groups_data
                ]
                trial_balance = sorted(trial_balance, key=lambda k: k["complete_code"])
                for trial in trial_balance:
                    counter = trial["complete_code"].count("/")
                    trial["level"] = counter
            else:
                trial_balance = list(accounts_data.values())
                trial_balance = sorted(trial_balance, key=lambda k: k["code"])
        else:
            if foreign_currency:
                for account_id in accounts_data.keys():
                    total_amount[account_id]["currency_id"] = accounts_data[account_id][
                        "currency_id"
                    ]
                    total_amount[account_id]["currency_name"] = accounts_data[
                        account_id
                    ]["currency_name"]
        res.update(
            {
                "doc_ids": [wizard_id],
                "doc_model": "trial.balance.report.wizard",
                "docs": self.env["trial.balance.report.wizard"].browse(wizard_id),
                "foreign_currency": data["foreign_currency"],
                "company_name": company.display_name,
                "company_currency": company.currency_id,
                "currency_name": company.currency_id.name,
                "date_from": data["date_from"],
                "date_to": data["date_to"],
                "only_posted_moves": data["only_posted_moves"],
                "hide_account_at_0": data["hide_account_at_0"],
                "show_partner_details": data["show_partner_details"],
                "limit_hierarchy_level": data["limit_hierarchy_level"],
                "show_hierarchy": show_hierarchy,
                "hide_parent_hierarchy_level": data["hide_parent_hierarchy_level"],
                "trial_balance": trial_balance,
                "trial_balance_grouped": trial_balance_grouped,
                "total_amount": total_amount,
                "total_amount_grouped": total_amount_grouped,
                "accounts_data": accounts_data,
                "partners_data": partners_data,
                "show_hierarchy_level": show_hierarchy_level,
                "currency_model": self.env["res.currency"],
                "grouped_by": grouped_by,
            }
        )
        return res
