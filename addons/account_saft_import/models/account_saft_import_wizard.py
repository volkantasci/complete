# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import re
from datetime import timedelta

from lxml import etree
from odoo import Command, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import BinaryValue as _BinaryValue

SAFT_ACCOUNT_TYPE_MAP = {
    "receivable": "asset_receivable",
    "payable": "liability_payable",
    "bank": "asset_cash",
    "cash": "asset_cash",
    "fixed": "asset_fixed",
    "noncurrent": "asset_non_current",
    "non-current": "asset_non_current",
    "current": "asset_current",
    "equity": "equity",
    "capital": "equity",
    "liability": "liability_current",
    "income": "income",
    "revenue": "income",
    "sales": "income",
    "expense": "expense",
    "cost": "expense",
}
JOURNAL_TYPE_MAP = (
    (("sale", "sales", "income"), "sale"),
    (("purchase", "supplier", "expense"), "purchase"),
    (("bank",), "bank"),
    (("cash",), "cash"),
)


class AccountSaftImportWizard(
    models.TransientModel,
):
    _name = "account.saft.import.wizard"
    _description = "SAF-T Import Wizard"

    attachment_id = fields.Binary("SAF-T File", required=True)
    attachment_name = fields.Char("File Name")
    company_id = fields.Many2one(
        "res.company",
        "Company",
        required=True,
        default=lambda self: self.env.company,
    )
    import_opening_balance = fields.Boolean("Import account opening balances", default=False)

    # ------------------------------------------------------------------
    # XML helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _local_name(tag):
        if not isinstance(tag, str):
            return ""
        return tag.rsplit("}", 1)[-1]

    def _parse_xml(self, raw):
        try:
            if raw.startswith(b"\xef\xbb\xbf"):
                raw = raw[3:]
            raw = raw.lstrip(b" \t\r\n")
            parser = etree.XMLParser(
                resolve_entities=False, no_network=True, recover=False, huge_tree=False
            )
            root = etree.fromstring(raw, parser=parser)
        except (etree.XMLSyntaxError, ValueError, TypeError) as exc:
            raise UserError(
                self.env._("The uploaded file is not a valid XML document: %s", exc)
            ) from exc
        return root

    def _get_cleaned_namespace(
        self,
        saft,
    ):
        if isinstance(saft, (bytes, bytearray)):
            root = self._parse_xml(bytes(saft))
        elif isinstance(saft, str):
            root = self._parse_xml(saft.encode("utf-8"))
        elif hasattr(saft, "getroot"):
            root = saft.getroot()
        else:
            root = saft
        for element in root.iter():
            if isinstance(element.tag, str):
                element.tag = self._local_name(element.tag)
            for attr in list(element.attrib):
                if "}" in attr:
                    element.attrib[attr.rsplit("}", 1)[-1]] = element.attrib.pop(attr)
        return root

    def _get_saft_version(
        self,
        tree,
    ):
        if not hasattr(tree, "iter"):
            tree = self._get_cleaned_namespace(tree)
        for element in tree.iter():
            if self._local_name(element.tag) == "AuditFileVersion":
                return (element.text or "").strip()
        return ""

    def _elements(self, root, name):
        return [el for el in root.iter() if self._local_name(el.tag) == name]

    def _find_text(self, element, *names):
        names_set = set(names)
        for node in element.iter():
            if self._local_name(node.tag) in names_set and (node.text or "").strip():
                return (node.text or "").strip()
        return ""

    def _direct_children(self, element, name):
        return [el for el in element if self._local_name(el.tag) == name]

    def _to_float(self, value, default=0.0):
        text = (value or "").strip().replace(" ", "")
        if not text:
            return default
        try:
            return float(text.replace(",", "."))
        except ValueError:
            return default

    def _to_date(self, value):
        text = (value or "").strip()
        if not text:
            return False
        text = text[:10]
        try:
            return fields.Date.to_date(text)
        except ValueError:
            return False

    def _validate_tree(self, tree):
        if self._local_name(tree.tag) != "AuditFile":
            raise UserError(
                self.env._("Unsupported SAF-T structure: the root element must be AuditFile.")
            )
        root_names = {self._local_name(el.tag) for el in tree}
        missing = [
            name
            for name in ("Header", "MasterFiles", "GeneralLedgerEntries")
            if name not in root_names
        ]
        if missing:
            raise UserError(
                self.env._("The SAF-T file is missing required sections: %s.", ", ".join(missing))
            )
        return True

    def _get_selection_start_date(self, tree):
        header = next((el for el in tree if self._local_name(el.tag) == "Header"), None)
        if header is not None:
            parsed = self._to_date(self._find_text(header, "SelectionStartDate"))
            if parsed:
                return parsed
        dates = []
        for element in self._elements(tree, "TransactionDate"):
            parsed = self._to_date(element.text)
            if parsed:
                dates.append(parsed)
        return min(dates) if dates else fields.Date.context_today(self)

    # ------------------------------------------------------------------
    # Data preparation
    # ------------------------------------------------------------------

    def _map_account_type(self, saft_type, code):
        key = (saft_type or "").strip().lower()
        for token, account_type in SAFT_ACCOUNT_TYPE_MAP.items():
            if token in key:
                return account_type
        first = (code or "").strip()[:1]
        return {
            "1": "asset_current",
            "2": "asset_current",
            "3": "asset_current",
            "4": "liability_current",
            "5": "income",
            "6": "expense",
            "7": "income",
            "8": "expense",
        }.get(first, "asset_current")

    def _get_account_code(self, element_account, nsmap=None):
        for name in ("AccountID", "AccountCode"):
            if nsmap:
                for ns in nsmap.values():
                    node = element_account.find(f"{{{ns}}}{name}") if ns else None
                    if node is not None and (node.text or "").strip():
                        return (node.text or "").strip()
            for child in element_account.iter():
                if self._local_name(child.tag) == name and (child.text or "").strip():
                    return (child.text or "").strip()
        return ""

    def _prepare_account_data(
        self,
        tree,
    ):
        accounts = {}
        for node in self._elements(tree, "Account"):
            code = self._get_account_code(node)
            if not code:
                continue
            description = self._find_text(node, "AccountDescription", "Description", "Name") or code
            account_type = self._find_text(node, "AccountType", "StandardAccountID", "Type")
            opening_debit = self._to_float(self._find_text(node, "OpeningDebitBalance"))
            opening_credit = self._to_float(self._find_text(node, "OpeningCreditBalance"))
            accounts[code] = {
                "code": code,
                "name": description,
                "account_type": self._map_account_type(account_type, code),
                "saft_type": account_type,
                "opening_debit": opening_debit,
                "opening_credit": opening_credit,
            }
        return accounts

    def _prepare_partner_data(
        self,
        tree,
    ):
        partners = {}
        for tag, kind, id_tags in (
            ("Customer", "customer", ("CustomerID", "ID")),
            ("Supplier", "supplier", ("SupplierID", "ID")),
        ):
            for node in self._elements(tree, tag):
                external_id = self._find_text(node, *id_tags)
                name = self._find_text(node, "Name", "CompanyName", "CustomerName", "SupplierName")
                if not external_id and not name:
                    continue
                key = f"{kind}:{external_id or name}"
                partners[key] = {
                    "external_id": external_id or name,
                    "name": name or external_id,
                    "kind": kind,
                    "vat": self._find_text(
                        node, "TaxRegistrationNumber", "TaxID", "VATNumber", "VatNumber"
                    ),
                    "street": self._find_text(node, "StreetName", "AddressLine1", "AddressLine"),
                    "city": self._find_text(node, "City"),
                    "zip": self._find_text(node, "PostalCode", "ZipCode"),
                    "country_code": self._find_text(node, "Country", "CountryCode"),
                    "phone": self._find_text(node, "Telephone", "Phone"),
                    "email": self._find_text(node, "Email"),
                }
        return partners

    def _prepare_tax_data(
        self,
        tree,
    ):
        taxes = {}
        for table in self._elements(tree, "TaxTable"):
            for node in self._elements(table, "Tax"):
                code = self._find_text(node, "TaxCode", "Code")
                name = self._find_text(node, "TaxDescription", "Description") or code
                if not name:
                    continue
                tax_type = self._find_text(node, "TaxType").lower()
                type_tax_use = "purchase" if "purchase" in tax_type else "sale"
                taxes[code or name] = {
                    "code": code,
                    "name": name,
                    "amount": self._to_float(
                        self._find_text(node, "TaxPercentage", "Percentage", "Rate")
                    ),
                    "type_tax_use": type_tax_use,
                }
        return taxes

    def _map_journal_type(self, value):
        key = (value or "").strip().lower()
        for tokens, journal_type in JOURNAL_TYPE_MAP:
            if any(token in key for token in tokens):
                return journal_type
        return "general"

    def _prepare_journal_data(self, tree, *args, **kwargs):
        journals = {}
        for node in self._elements(tree, "Journal"):
            journal_id = self._find_text(node, "JournalID", "ID")
            name = self._find_text(node, "Description", "Name") or journal_id
            if not journal_id and not name:
                continue
            raw_code = journal_id or name
            code = re.sub(r"[^A-Za-z0-9]", "", raw_code).upper()[:5] or "SAFT"
            journals[journal_id or name] = {
                "journal_id": journal_id or name,
                "name": name or journal_id,
                "code": code,
                "type": self._map_journal_type(self._find_text(node, "Type")),
            }
        return journals

    def _prepare_move_data(self, tree, *args, **kwargs):
        moves = []
        for journal_node in self._elements(tree, "Journal"):
            journal_id = self._find_text(journal_node, "JournalID", "ID") or self._find_text(
                journal_node, "Description", "Name"
            )
            for tx_node in self._direct_children(journal_node, "Transaction"):
                transaction_id = self._find_text(tx_node, "TransactionID", "ID")
                tx_date = self._to_date(
                    self._find_text(tx_node, "TransactionDate", "GlPostingDate")
                )
                customer_id = self._find_text(tx_node, "CustomerID")
                supplier_id = self._find_text(tx_node, "SupplierID")
                lines = []
                for line_node in self._direct_children(tx_node, "Lines") + self._direct_children(
                    tx_node, "Line"
                ):
                    line_elements = (
                        self._direct_children(line_node, "Line")
                        if self._local_name(line_node.tag) == "Lines"
                        else [line_node]
                    )
                    for element_line in line_elements:
                        account_code = self._find_text(element_line, "AccountID", "AccountCode")
                        debit = self._to_float(
                            self._find_text(element_line, "DebitAmount", "Debit")
                        )
                        credit = self._to_float(
                            self._find_text(element_line, "CreditAmount", "Credit")
                        )
                        partner_key = ""
                        if customer_id:
                            partner_key = f"customer:{customer_id}"
                        elif supplier_id:
                            partner_key = f"supplier:{supplier_id}"
                        line_customer = self._find_text(element_line, "CustomerID")
                        line_supplier = self._find_text(element_line, "SupplierID")
                        if line_customer:
                            partner_key = f"customer:{line_customer}"
                        elif line_supplier:
                            partner_key = f"supplier:{line_supplier}"
                        lines.append(
                            {
                                "record_id": self._find_text(element_line, "RecordID", "ID"),
                                "account_code": account_code,
                                "description": self._find_text(element_line, "Description", "Name"),
                                "debit": debit,
                                "credit": credit,
                                "partner_key": partner_key,
                                "tax_code": self._find_text(element_line, "TaxCode"),
                            }
                        )
                moves.append(
                    {
                        "journal_key": journal_id,
                        "transaction_id": transaction_id,
                        "date": tx_date,
                        "description": self._find_text(tx_node, "Description"),
                        "source_id": self._find_text(tx_node, "SourceID"),
                        "lines": lines,
                    }
                )
        return moves

    def _get_data(self):
        if not self.attachment_id:
            raise UserError(self.env._("Please upload a SAF-T XML file."))
        value = self.attachment_id
        if isinstance(value, _BinaryValue):
            raw = bytes(value)
        elif isinstance(value, str):
            raw = base64.b64decode(value)
        elif isinstance(value, (bytes, bytearray)):
            raw = bytes(value)
            if not raw.lstrip().startswith((b"<", b"\xef\xbb\xbf<")):
                try:
                    raw = base64.b64decode(raw, validate=True)
                except Exception:
                    raw = bytes(value)
        else:
            raise UserError(self.env._("Please upload a SAF-T XML file."))
        tree = self._get_cleaned_namespace(raw)
        self._validate_tree(tree)
        version = self._get_saft_version(tree)
        return {
            "tree": tree,
            "version": version,
            "selection_start_date": self._get_selection_start_date(tree),
            "accounts": self._prepare_account_data(tree),
            "partners": self._prepare_partner_data(tree),
            "taxes": self._prepare_tax_data(tree),
            "journals": self._prepare_journal_data(tree),
            "moves": self._prepare_move_data(tree),
        }

    def _prepare_opening_balance_move(
        self,
        tree,
        map_accounts,
    ):
        company = self.company_id or self.env.company
        account_data = self._prepare_account_data(tree)
        selection_start = self._get_selection_start_date(tree)
        move_date = selection_start - timedelta(days=1)
        account_model = self.env["account.account"].sudo().with_company(company)
        aml_model = self.env["account.move.line"].sudo()
        line_commands = []
        total_diff = 0.0
        for code, vals in account_data.items():
            account = map_accounts.get(code)
            if not account:
                account = account_model.search(
                    [("code", "=", code), ("company_ids", "in", [company.id])], limit=1
                )
            if not account:
                continue
            imported_net = vals["opening_debit"] - vals["opening_credit"]
            existing_lines = aml_model.search(
                [
                    ("account_id", "=", account.id),
                    ("company_id", "=", company.id),
                    ('parent_state', '=', 'posted'),
                ]
            )
            existing_net = sum(existing_lines.mapped("balance"))
            diff = imported_net - existing_net
            if abs(diff) < 0.005:
                continue
            total_diff += diff
            line_commands.append(
                Command.create(
                    {
                        "name": self.env._("SAF-T Opening Balance"),
                        "account_id": account.id,
                        "debit": diff if diff > 0 else 0.0,
                        "credit": -diff if diff < 0 else 0.0,
                    }
                )
            )
        if not line_commands:
            return False
        if abs(total_diff) >= 0.005:
            offset_account = account_model.search(
                [
                    ("company_ids", "in", [company.id]),
                    ("account_type", "in", ("equity_unaffected", "equity")),
                ],
                limit=1,
            )
            if not offset_account:
                offset_account = account_model.create(
                    {
                        "name": self.env._("Opening Balance Adjustment"),
                        "code": "999999",
                        "account_type": "equity",
                        "company_ids": [Command.set([company.id])],
                    }
                )
            line_commands.append(
                Command.create(
                    {
                        "name": self.env._("SAF-T Opening Balance Offset"),
                        "account_id": offset_account.id,
                        "debit": -total_diff if total_diff < 0 else 0.0,
                        "credit": total_diff if total_diff > 0 else 0.0,
                    }
                )
            )
        journal = (
            self.env["account.journal"]
            .sudo()
            .search([("company_id", "=", company.id), ("type", "=", "general")], limit=1)
        )
        if not journal:
            journal = (
                self.env["account.journal"]
                .sudo()
                .create(
                    {
                        "name": self.env._("Miscellaneous"),
                        "code": "MISC",
                        "type": "general",
                        "company_id": company.id,
                    }
                )
            )
        return {
            "journal_id": journal.id,
            "date": fields.Date.to_string(move_date),
            "ref": self.env._("SAF-T Opening Balance"),
            "move_type": "entry",
            "line_ids": line_commands,
        }

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------

    def _unique_journal_code(self, env, company, base_code):
        code = (base_code or "SAFT")[:5]
        candidate = code
        counter = 1
        while env["account.journal"].search_count(
            [("company_id", "=", company.id), ("code", "=", candidate)]
        ):
            candidate = f"{code[:4]}{counter}"[:5]
            counter += 1
        return candidate

    def action_import(self):
        self.ensure_one()
        company = self.company_id or self.env.company
        if company not in self.env.user.company_ids:
            raise AccessError(self.env._("You cannot import into this company."))
        data = self._get_data()
        env = self.with_company(company).env
        created_accounts = env["account.account"]
        created_partners = env["res.partner"]
        created_taxes = env["account.tax"]
        created_journals = env["account.journal"]
        created_moves = env["account.move"]
        accounts_by_code = {}
        Account = env["account.account"]
        for code, vals in data["accounts"].items():
            account = Account.search(
                [("code", "=", code), ("company_ids", "in", [company.id])], limit=1
            )
            if not account:
                account = Account.create(
                    {
                        "code": code,
                        "name": vals.get("name") or code,
                        "account_type": vals.get("account_type") or "asset_current",
                        "company_ids": [Command.set([company.id])],
                    }
                )
                created_accounts |= account
            accounts_by_code[code] = account
        Partner = env["res.partner"]
        partner_map = {}
        Country = env["res.country"]
        for key, vals in data["partners"].items():
            external_id = vals.get("external_id") or ""
            name = vals.get("name") or external_id
            domain = []
            if vals.get("vat"):
                domain = [("vat", "=", vals["vat"])]
            elif external_id:
                domain = [("ref", "=", external_id)]
            else:
                domain = [("name", "=ilike", name)]
            partner = Partner.with_context(active_test=False).search(domain, limit=1)
            if not partner:
                create_vals = {
                    "name": name,
                    "ref": external_id or False,
                    "vat": vals.get("vat") or False,
                    "street": vals.get("street") or False,
                    "city": vals.get("city") or False,
                    "zip": vals.get("zip") or False,
                    "phone": vals.get("phone") or False,
                    "email": vals.get("email") or False,
                }
                if vals.get("country_code"):
                    country = Country.search([("code", "=", vals["country_code"])], limit=1)
                    if country:
                        create_vals["country_id"] = country.id
                if vals.get("kind") == "customer":
                    create_vals["customer_rank"] = 1
                elif vals.get("kind") == "supplier":
                    create_vals["supplier_rank"] = 1
                partner = Partner.create(create_vals)
                created_partners |= partner
            elif vals.get("kind") == "customer" and not partner.customer_rank:
                partner.customer_rank = 1
            elif vals.get("kind") == "supplier" and not partner.supplier_rank:
                partner.supplier_rank = 1
            partner_map[key] = partner
        Tax = env["account.tax"]
        country = company.account_fiscal_country_id or company.country_id
        tax_group_domain = [("company_id", "=", company.id)]
        if country:
            tax_group_domain.append(("country_id", "=", country.id))
        tax_group = env["account.tax.group"].search(tax_group_domain, limit=1)
        if not tax_group:
            tax_group = env["account.tax.group"].create(
                {
                    "name": "SAF-T",
                    "company_id": company.id,
                    'country_id': country.id if country else False,
                }
            )
        for key, vals in data["taxes"].items():
            name = vals.get("name") or key
            tax = Tax.search([("name", "=ilike", name), ("company_id", "=", company.id)], limit=1)
            if not tax:
                tax_vals = {
                    "name": name,
                    "amount": vals.get("amount") or 0.0,
                    "amount_type": "percent",
                    "type_tax_use": vals.get("type_tax_use") or "sale",
                    "company_id": company.id,
                    "tax_group_id": tax_group.id,
                }
                if country:
                    tax_vals["country_id"] = country.id
                tax = Tax.create(tax_vals)
                created_taxes |= tax
        Journal = env["account.journal"]
        journals_by_key = {}
        for key, vals in data["journals"].items():
            name = vals.get("name") or key
            base_code = vals.get("code") or "SAFT"
            journal = Journal.search(
                [
                    ("company_id", "=", company.id),
                    "|",
                    ("name", "=ilike", name),
                    ("code", "=ilike", base_code),
                ],
                limit=1,
            )
            if not journal:
                journal = Journal.create(
                    {
                        "name": name,
                        "code": self._unique_journal_code(env, company, base_code),
                        "type": vals.get("type") or "general",
                        "company_id": company.id,
                    }
                )
                created_journals |= journal
            journals_by_key[key] = journal
        default_journal = Journal.search(
            [("company_id", "=", company.id), ("type", "=", "general")], limit=1
        )
        if not default_journal:
            default_journal = Journal.create(
                {
                    "name": self.env._("Miscellaneous"),
                    "code": self._unique_journal_code(env, company, "MISC"),
                    "type": "general",
                    "company_id": company.id,
                }
            )
            created_journals |= default_journal
        Move = env["account.move"]
        for move_data in data["moves"]:
            journal = journals_by_key.get(move_data.get("journal_key")) or default_journal
            line_commands = []
            for line_data in move_data.get("lines") or []:
                account_code = line_data.get("account_code")
                account = accounts_by_code.get(account_code)
                if not account and account_code:
                    account = Account.search(
                        [("code", "=", account_code), ("company_ids", "in", [company.id])],
                        limit=1,
                    )
                    if not account:
                        account = Account.create(
                            {
                                "code": account_code,
                                "name": account_code,
                                "account_type": "asset_current",
                                "company_ids": [Command.set([company.id])],
                            }
                        )
                        created_accounts |= account
                    accounts_by_code[account_code] = account
                if not account:
                    continue
                partner = partner_map.get(line_data.get("partner_key"))
                debit = line_data.get("debit") or 0.0
                credit = line_data.get("credit") or 0.0
                if not debit and not credit:
                    continue
                line_vals = {
                    "name": line_data.get("description") or "/",
                    "account_id": account.id,
                    "debit": debit,
                    "credit": credit,
                }
                if partner:
                    line_vals["partner_id"] = partner.id
                line_commands.append(Command.create(line_vals))
            if not line_commands:
                continue
            move = Move.create(
                {
                    "journal_id": journal.id,
                    "date": move_data.get("date") or fields.Date.context_today(self),
                    "ref": move_data.get("transaction_id") or move_data.get("description") or False,
                    "move_type": "entry",
                    "line_ids": line_commands,
                }
            )
            created_moves |= move
        if bool(self.import_opening_balance):
            opening_vals = self._prepare_opening_balance_move(data["tree"], accounts_by_code)
            if opening_vals:
                opening_move = Move.create(opening_vals)
                created_moves |= opening_move
        summary = env["account.import.summary"].create(
            {
                "import_summary_account_ids": [Command.set(created_accounts.ids)],
                "import_summary_journal_ids": [Command.set(created_journals.ids)],
                "import_summary_move_ids": [Command.set(created_moves.ids)],
                "import_summary_partner_ids": [Command.set(created_partners.ids)],
                "import_summary_tax_ids": [Command.set(created_taxes.ids)],
            }
        )
        return summary.action_open_summary_view()
