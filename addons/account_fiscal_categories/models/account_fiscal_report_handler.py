# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CompleteFiscalReportHandler(models.AbstractModel):
    _name = 'account.fiscal.report.handler'
    _inherit = 'account.report.custom.handler'
    _description = 'Fiscal Report Handler'

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _resolve_period(self, report, options: dict) -> tuple[date, date]:
        """Resolve the effective [date_from, date_to] of the report."""
        date_from = options.get('date_from')
        date_to = options.get('date_to')
        date_range = options.get('date')
        if isinstance(date_range, dict):
            date_from = date_from or date_range.get('date_from')
            date_to = date_to or date_range.get('date_to')
        elif isinstance(date_range, (list, tuple)) and len(date_range) == 2:
            date_from = date_from or date_range[0]
            date_to = date_to or date_range[1]
        if not date_from:
            date_from = getattr(report, 'date_from', None) or getattr(
                report, 'fy_start_date', None)
        if not date_to:
            date_to = getattr(report, 'date_to', None) or getattr(
                report, 'fy_end_date', None)
        if not date_from or not date_to:
            today = fields.Date.context_today(self)
            fy = self.env.company.compute_fiscalyear_dates(today)
            date_from = date_from or fy['date_from']
            date_to = date_to or fy['date_to']
        return fields.Date.to_date(date_from), fields.Date.to_date(date_to)

    @api.model
    def _get_rate_slices(
            self, account, date_from: date, date_to: date) -> list[dict]:
        """Split [date_from, date_to] into effective rate slices.

        The rate effective on or before ``date_from`` starts the first
        slice; each rate whose ``date_from`` falls inside the period
        ``(date_from, date_to]`` starts a new slice. When no dated rate
        applies on or before the journal item's date, the account is
        considered fully deductible: the rate defaults to 100.0%
        (deductible = 100% of the base amount).

        :return: list of dicts with keys 'date_from', 'date_to' (inclusive)
                 and 'rate'.
        """
        company = self.env.company
        rates = sorted(
            account.rate_ids.filtered(
                lambda r: r.company_id == company),
            key=lambda r: (r.date_from, r.id),
        )
        slices = []
        # F6.1: accounts without a dated rate on or before the journal
        # item's date default to a 100.0% (fully deductible) rate.
        current_rate = 100.0
        current_from = date_from
        for rate in rates:
            if rate.date_from <= date_from:
                # rates are sorted ascending: last one wins
                current_rate = rate.rate
                continue
            if rate.date_from > date_to:
                continue
            if rate.date_from > current_from:
                slices.append({
                    'date_from': current_from,
                    'date_to': rate.date_from - timedelta(days=1),
                    'rate': current_rate,
                })
            current_rate = rate.rate
            current_from = rate.date_from
        slices.append({
            'date_from': current_from,
            'date_to': date_to,
            'rate': current_rate,
        })
        return slices

    @api.model
    def _fetch_account_base(self, report, options, account, date_from=None,
                            date_to=None):
        """Fetch the base amount (debit - credit) of an account."""
        domain = [('account_id', '=', account.id)]
        if date_from:
            domain += [('date', '>=', date_from)]
        if date_to:
            domain += [('date', '<=', date_to)]
        col_groups = options.get('column_groups') or []
        col_group = col_groups[0] if col_groups else {'date': options.get('date') or {}}
        _total, _count, rows = report._fetch_aml_totals(
            domain, options, col_group, 'strict_range')
        base = 0.0
        for row in rows:
            balance = row.get('balance')
            if balance is None:
                balance = (row.get('debit') or 0.0) - (row.get('credit') or 0.0)
            base += balance
        return base

    @api.model
    def _compute_account_fiscal_data(self, report, options, account):
        """Return (slices, slice_bases, base_total, deductible, rate)."""
        date_from, date_to = self._resolve_period(report, options)
        slices = self._get_rate_slices(account, date_from, date_to)
        slice_bases = []
        if len(slices) == 1:
            base = self._fetch_account_base(
                report, options, account, date_from=date_from, date_to=date_to)
            slice_bases.append(base)
        else:
            for s in slices:
                slice_bases.append(self._fetch_account_base(
                    report, options, account,
                    date_from=s['date_from'], date_to=s['date_to']))
        base_total = sum(slice_bases)
        deductible = sum(
            b * s['rate'] / 100.0
            for b, s in zip(slice_bases, slices, strict=False)
        )
        rate = slices[0]['rate'] if len(slices) == 1 else None
        return slices, slice_bases, base_total, deductible, rate

    @api.model
    def _get_fiscal_accounts(self):
        return self.env['account.account'].search([
            ('fiscal_category_id', '!=', False),
            ('company_ids', 'in', [self.env.company.id]),
        ])

    def _format_money(self, value: float, options: dict | None = None) -> str:
        """Format a monetary value, optionally with the company currency
        symbol (e.g. ``$ 3,600.00``) when requested by the options."""
        if (options or {}).get('show_currency_symbol'):
            currency = self.env.company.currency_id
            symbol = currency.symbol or currency.name
            prefix = '-' if value < 0 else ''
            text = f'{abs(value):,.2f}'
            if currency.position == 'after':
                return f'{prefix}{text} {symbol}'
            return f'{prefix}{symbol} {text}'
        return f'{value:,.2f}'

    def _make_columns(
            self, report, base: float, rate: float | None,
            deductible: float, options: dict | None = None) -> list[dict]:
        if hasattr(report, '_make_cell') and options and options.get('main_company_id'):
            cols = options.get('columns') or [
                {'expression_label': 'total_amount', 'figure_type': 'monetary'},
                {'expression_label': 'rate', 'figure_type': 'percentage', 'shaded': True},
                {'expression_label': 'deductible_amount', 'figure_type': 'monetary'},
            ]
            c_base = report._make_cell(base, cols[0], options)
            if rate is None:
                c_rate = {
                    'name': '',
                    'no_format': None,
                    'figure_type': 'percentage',
                    'expression_label': 'rate',
                    'is_zero': True,
                    'shaded': True,
                }
            else:
                rate_col = {**cols[1], 'shaded': True}
                c_rate = report._make_cell(rate, rate_col, options)
            if rate is not None:
                # F6.2: strictly 2-decimal rate formatting at every level.
                c_rate['name'] = f'{float(rate):.2f}%'
            c_ded = report._make_cell(deductible, cols[2], options)
            return [c_base, c_rate, c_ded]
        use_symbol = bool((options or {}).get('show_currency_symbol'))
        return [
            {
                'name': (self._format_money(base, options) if use_symbol
                         else f'{base:,.2f}'),
                'expression_label': 'total_amount',
                'no_format': base,
                'figure_type': 'monetary',
                'is_zero': round(base, 2) == 0.0,
            },
            {
                'name': (f'{float(rate):.2f}%' if rate is not None else ''),
                'expression_label': 'rate',
                'no_format': rate,
                'figure_type': 'percentage',
                'is_zero': rate is None or rate == 0.0,
                'shaded': True,
            },
            {
                'name': (self._format_money(deductible, options) if use_symbol
                         else f'{deductible:,.2f}'),
                'expression_label': 'deductible_amount',
                'no_format': deductible,
                'figure_type': 'monetary',
                'is_zero': round(deductible, 2) == 0.0,
            },
        ]

    # ------------------------------------------------------------------
    # Engine contract
    # ------------------------------------------------------------------

    @api.model
    def _custom_options_initializer(
            self, report, options: dict,
            previous_options: dict | None = None) -> dict:
        # F6.2: render currency symbols (e.g. "$ 3,600.00") on all rows.
        options['show_currency_symbol'] = True
        options.setdefault('multi_rate_accounts', [])
        options['multi_rate_in_period'] = False
        date_from, date_to = self._resolve_period(report, options)
        multi_rate_accounts = []
        for account in self._get_fiscal_accounts():
            slices = self._get_rate_slices(account, date_from, date_to)
            if len(slices) > 1:
                multi_rate_accounts.append(account.id)
        options['multi_rate_accounts'] = multi_rate_accounts
        options['multi_rate_in_period'] = bool(multi_rate_accounts)
        return options

    @api.model
    def _customize_warnings(self, report, options, warnings):
        if options.get('multi_rate_in_period'):
            warnings.append({
                'id': 'fiscal_multi_rate',
                'level': 'info',
                'message': _(
                    "Some accounts had a different fiscal rate during the "
                    "period. Fiscal amounts are computed per rate slice."),
                'action_text': _('Review multi-rate accounts'),
                'action': 'open_multi_rate_accounts',
                'action_param': None,
            })
        return warnings

    def _build_account_caret_options(
        self, account, date_from: date | None = None, date_to: date | None = None
    ) -> list[dict]:
        extra = {"res_id": account.id}
        if date_from and date_to:
            extra["date_from"] = fields.Date.to_string(date_from)
            extra["date_to"] = fields.Date.to_string(date_to)
        return [
            {
                "label": _("General Ledger"),
                "name": _("General Ledger"),
                "action": "open_general_ledger",
                **extra,
            },
            {
                "label": _("Journal Items"),
                "name": _("Journal Items"),
                "action": "open_journal_items",
                **extra,
            },
        ]

    @api.model
    def _caret_options_initializer(self) -> dict:
        return {
            'account.account': [
                {
                    'label': _('General Ledger'),
                    'name': _('General Ledger'),
                    'action': 'open_general_ledger',
                },
                {
                    'label': _('Journal Items'),
                    'name': _('Journal Items'),
                    'action': 'open_journal_items',
                },
            ],
        }

    @api.model
    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        lines = []
        categories = self.env['account.fiscal.category'].search([
            ('company_id', 'in', [False, self.env.company.id]),
        ]).sorted('code')
        unfolded_ids = set(options.get('unfolded_lines') or options.get('unfolded') or [])
        unfold_all = bool(options.get('unfold_all'))
        for category in categories:
            cat_base = 0.0
            cat_deductible = 0.0
            account_lines = []
            cat_line_id = f'fiscal_cat_{category.id}'
            for account in category.account_ids.sorted('code'):
                (slices, _slice_bases, base, deductible, rate) = \
                    self._compute_account_fiscal_data(report, options, account)
                cat_base += base
                cat_deductible += deductible
                acc_line_id = f'fiscal_acc_{account.id}'
                acc_unfolded = unfold_all or acc_line_id in unfolded_ids
                account_lines.append({
                    'id': acc_line_id,
                    'parent_id': cat_line_id,
                    'name': f'{account.code} {account.name}',
                    'level': 2,
                    'unfoldable': len(slices) > 1,
                    'unfolded': len(slices) > 1 and acc_unfolded,
                    'expand_function': '_report_expand_unfoldable_line_account_line'
                    if len(slices) > 1 else None,
                    'model': 'account.account',
                    'res_id': account.id,
                    'caret_options': self._build_account_caret_options(account),
                    'columns': self._make_columns(report, base, rate, deductible, options),
                })
                if len(slices) > 1 and acc_unfolded:
                    account_lines.extend(
                        self._report_expand_unfoldable_line_account_line(
                            report, options, acc_line_id
                        )
                    )
            cat_unfolded = (
                unfold_all
                or cat_line_id in unfolded_ids
                or str(category.id) in unfolded_ids
            )
            lines.append({
                'id': cat_line_id,
                'name': f'{category.code} - {category.name}',
                'level': 1,
                'unfoldable': True,
                'unfolded': cat_unfolded,
                'expand_function': '_report_expand_unfoldable_line_category_line',
                'model': 'account.fiscal.category',
                'res_id': category.id,
                'caret_options': None,
                'columns': self._make_columns(report, cat_base, None, cat_deductible, options),
            })
            if cat_unfolded:
                lines.extend(account_lines)
        category_lines = [ln for ln in lines if ln['level'] == 1]
        lines.append({
            'id': 'fiscal_total',
            'name': _('Total'),
            'level': 0,
            'unfoldable': False,
            'unfolded': False,
            'expand_function': None,
            'model': None,
            'res_id': None,
            'caret_options': None,
            'columns': self._make_columns(
                report,
                sum(ln['columns'][0]['no_format'] or 0.0
                    for ln in category_lines),
                None,
                sum(ln['columns'][2]['no_format'] or 0.0
                    for ln in category_lines),
                options,
            ),
        })
        return lines

    @api.model
    def _report_expand_unfoldable_line_category_line(
            self, report, options: dict, line_dict_id: str,
            progress=None, offset: int = 0) -> list[dict]:
        category_id = int(line_dict_id.replace('fiscal_cat_', ''))
        category = self.env['account.fiscal.category'].browse(category_id)
        lines = []
        for account in category.account_ids.sorted('code'):
            (slices, _slice_bases, base, deductible, rate) = \
                self._compute_account_fiscal_data(report, options, account)
            lines.append({
                'id': f'fiscal_acc_{account.id}',
                'parent_id': line_dict_id,
                'name': f'{account.code} {account.name}',
                'level': 2,
                'unfoldable': len(slices) > 1,
                'unfolded': False,
                'expand_function': '_report_expand_unfoldable_line_account_line'
                if len(slices) > 1 else None,
                'model': 'account.account',
                'res_id': account.id,
                'caret_options': self._build_account_caret_options(account),
                'columns': self._make_columns(
                    report, base, rate, deductible, options),
            })
        return lines

    @api.model
    def _report_expand_unfoldable_line_account_line(
            self, report, options: dict, line_dict_id: str,
            progress=None, offset: int = 0) -> list[dict]:
        account_id = int(line_dict_id.replace('fiscal_acc_', ''))
        account = self.env['account.account'].browse(account_id)
        date_from, date_to = self._resolve_period(report, options)
        slices = self._get_rate_slices(account, date_from, date_to)
        lines = []
        for index, s in enumerate(slices):
            base = self._fetch_account_base(
                report, options, account,
                date_from=s['date_from'], date_to=s['date_to'])
            lines.append({
                'id': f'fiscal_slice_{account.id}_{index}',
                'parent_id': line_dict_id,
                'name': (
                    f"{fields.Date.to_string(s['date_from'])} - "
                    f"{fields.Date.to_string(s['date_to'])}"
                ),
                'level': 3,
                'unfoldable': False,
                'unfolded': False,
                'expand_function': None,
                'model': 'account.account',
                'res_id': account.id,
                'caret_options': self._build_account_caret_options(
                    account, s['date_from'], s['date_to']
                ),
                'columns': self._make_columns(
                    report, base, s['rate'], base * s['rate'] / 100.0, options),
            })
        return lines

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    @api.model
    def open_journal_items(self, report, options: dict, params: dict | None) -> dict:
        params = params or {}
        account = self.env['account.account'].browse(params.get('res_id'))
        if not account:
            raise UserError(_('No account associated with this line.'))
        domain = [('account_id', '=', account.id)]
        date_from = params.get('date_from')
        date_to = params.get('date_to')
        if date_from and date_to:
            domain += [('date', '>=', date_from), ('date', '<=', date_to)]
        else:
            pf, pt = self._resolve_period(report, options)
            domain += [('date', '>=', pf), ('date', '<=', pt)]
        return {
            'type': 'ir.actions.act_window',
            'name': _('Journal Items'),
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': domain,
            'context': {
                'search_default_account_id': account.id,
                'default_account_id': account.id,
            },
        }

    @api.model
    def open_general_ledger(self, report, options: dict, params: dict | None) -> dict:
        params = params or {}
        account = self.env['account.account'].browse(params.get('res_id'))
        gl_action = self.env.ref(
            'account_reports.action_account_report_general_ledger',
            raise_if_not_found=False,
        )
        gl_report = self.env.ref(
            'account_reports.general_ledger_report', raise_if_not_found=False)
        if gl_action:
            ctx = {'report_id': gl_report.id} if gl_report else {}
            if account:
                ctx['active_id'] = account.id
                ctx['default_account_id'] = account.id
            action_dict = {
                'type': 'ir.actions.client',
                'name': gl_action.name or _('General Ledger'),
                'tag': gl_action.tag or 'account_report',
                'context': ctx,
                'params': {
                    'report_id': gl_report.id if gl_report else False,
                    'options': {
                        'date': (options or {}).get('date') or {},
                        'filter_search_bar': account.code if account else '',
                    },
                },
            }
            return action_dict
        return self.open_journal_items(report, options, params)

    @api.model
    def open_multi_rate_accounts(self, report, options: dict, params: dict | None) -> dict:
        account_ids = options.get('multi_rate_accounts', []) or []
        return {
            'type': 'ir.actions.act_window',
            'name': _('Multi-Rate Fiscal Accounts'),
            'res_model': 'account.account',
            'view_mode': 'list,form',
            'domain': [('id', 'in', account_ids)],
            'context': {
                'search_default_fiscal_category_id': True,
            },
        }