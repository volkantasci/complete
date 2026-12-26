# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import csv
import io
from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


def _read_factor_rows(content, filename=""):
    """Read tabular factor data from a CSV/TSV payload or an XLSX workbook."""
    if isinstance(content, bytes):
        text = None
        if filename.lower().endswith(".xlsx"):
            try:
                import openpyxl
            except ImportError as exc:
                raise UserError(
                    "Reading XLSX emission-factor files requires openpyxl."
                ) from exc
            workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = workbook.active
            rows = [
                ["" if cell is None else str(cell) for cell in row]
                for row in sheet.iter_rows(values_only=True)
            ]
            workbook.close()
            return rows
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("latin-1")
    else:
        text = content or ""
    text = text.strip()
    if not text:
        return []
    sample = text[:4096]
    delimiter = "\t" if sample.count("\t") > sample.count(",") else ","
    return [list(row) for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


def _parse_rows(rows):
    """Turn tabular rows into normalized factor dictionaries."""
    if not rows:
        return []
    header = [cell.strip().lower().replace(" ", "_") for cell in rows[0]]
    aliases = {
        "factor_code": "code",
        "emission_factor_code": "code",
        "id": "code",
        "factor_name": "name",
        "emission_factor": "name",
        "gas_code": "gas",
        "gas_id": "gas",
        "ghg": "gas",
        "value": "quantity",
        "kg": "quantity",
        "amount": "quantity",
        "activity": "activity_type",
    }
    header = [aliases.get(column, column) for column in header]
    result = []
    for raw in rows[1:]:
        if not any(cell and cell.strip() for cell in raw):
            continue
        item = {
            column: (raw[index].strip() if index < len(raw) and raw[index] else "")
            for index, column in enumerate(header)
            if column
        }
        if item.get("code") or item.get("name"):
            result.append(item)
    return result


def _gas_for_code(env, code):
    if not code:
        return env["esg.gas"]
    key = code.strip().lower()
    aliases = {
        "co2": "esg.esg_gas_co2",
        "carbon_dioxide": "esg.esg_gas_co2",
        "carbon dioxide": "esg.esg_gas_co2",
        "ch4": "esg.esg_gas_ch4",
        "methane": "esg.esg_gas_ch4",
        "n2o": "esg.esg_gas_n2o",
        "nitrous_oxide": "esg.esg_gas_n2o",
        "sf6": "esg.esg_gas_sf6",
        "nf3": "esg.esg_gas_nf3",
    }
    xmlid = aliases.get(key)
    if xmlid:
        gas = env.ref(xmlid, raise_if_not_found=False)
        if gas:
            return gas
    gas = env["esg.gas"].search([("category", "=", key)], limit=1)
    if gas:
        return gas
    return env["esg.gas"].search([("name", "ilike", code.strip())], limit=1)


def _activity_type_for_code(env, code):
    if not code:
        return env["esg.activity.type"]
    return env["esg.activity.type"].search([("name", "ilike", code.strip())], limit=1)


class EsgDatabase(models.Model,):
    _name = "esg.database"
    _description = "ESG Emission Factor Database"
    _order = "name, id"

    name = fields.Char(string="Database", required=True)
    url = fields.Char(string="Source URL")
    image = fields.Binary(string="Logo", attachment=True)
    last_update = fields.Date(string="Last Update")
    latest_version = fields.Date(string="Latest Version")
    color = fields.Integer(string="Color Index", compute="_compute_color")
    kanban_text = fields.Char(string="Summary", compute="_compute_kanban_text")
    can_be_downloaded = fields.Boolean(
        string="Can Be Downloaded", compute="_compute_can_be_downloaded"
    )

    @api.depends("name")
    def _compute_color(self):
        palette = [1, 2, 3, 4, 5, 6, 7, 8, 9]
        for database in self:
            database.color = palette[
                sum(ord(char) for char in (database.name or "")) % len(palette)
            ]

    @api.depends("name", "last_update", "latest_version")
    def _compute_kanban_text(self):
        for database in self:
            count = self.env["esg.emission.factor"].search_count(
                [("database_id", "=", database.id)]
            )
            updated = database.latest_version or database.last_update
            database.kanban_text = self.env._(
                "%(count)s factors - updated %(date)s",
                count=count,
                date=updated or self.env._("offline catalog"),
            )

    @api.depends("name")
    def _compute_can_be_downloaded(self,):
        # Catalogs are maintained locally; no outbound HTTP connector is shipped.
        for database in self:
            database.can_be_downloaded = not self.env.context.get("esg_catalog_download", True)

    def _get_ipcc_xls_file(self, content, filename=""):
        """Load IPCC factor rows, updating the first existing gas line in place."""
        self.ensure_one()
        Factor = self.env["esg.emission.factor"]
        Line = self.env["esg.emission.factor.line"]
        rows = _parse_rows(_read_factor_rows(content, filename))
        existing_by_code = defaultdict(lambda: self.env["esg.emission.factor.line"])
        for line in Line.search([("esg_emission_factor_id.database_id", "=", self.id)], order="id"):
            factor = line.esg_emission_factor_id
            if factor.code:
                existing_by_code[factor.code] = existing_by_code[factor.code] | line
        grouped = defaultdict(list)
        for row in rows:
            code = row.get("code")
            if code:
                grouped[code].append(row)
        for code, factor_rows in grouped.items():
            first = factor_rows[0]
            factor = Factor.search(
                [("database_id", "=", self.id), ("code", "=", code)], limit=1, order="id"
            )
            gas = _gas_for_code(self.env, first.get("gas"))
            quantity = float(first.get("quantity") or 0.0)
            activity = _activity_type_for_code(self.env, first.get("activity_type"))
            line_vals = {
                "gas_id": gas.id,
                "quantity": quantity,
                "activity_type_id": activity.id,
            }
            if factor:
                existing_lines = existing_by_code.get(code)
                commands = []
                if existing_lines:
                    commands.append((1, existing_lines[0].id, line_vals))
                    commands.extend((2, line.id, 0) for line in existing_lines[1:])
                else:
                    commands.append((0, 0, line_vals))
                factor.write({"gas_line_ids": commands})
            else:
                Factor.create(
                    {
                        "name": first.get("name") or code,
                        "code": code,
                        "database_id": self.id,
                        "source_id": self.env.ref(
                            "esg.esg_emission_source_direct_1", raise_if_not_found=False
                        ).id,
                        "gas_line_ids": [(0, 0, line_vals)],
                    }
                )
        return True

    def _action_import_ademe_file(self, content, filename=""):
        """Refresh ADEME factors after bulk-removing gas lines of updated factors."""
        self.ensure_one()
        Factor = self.env["esg.emission.factor"]
        Line = self.env["esg.emission.factor.line"]
        rows = _parse_rows(_read_factor_rows(content, filename))
        updates = defaultdict(dict)
        for row in rows:
            code = row.get("code")
            if not code:
                continue
            factor = Factor.search(
                [("database_id", "=", self.id), ("code", "=", code)], limit=1
            )
            if not factor:
                continue
            vals = updates[factor.id]
            if row.get("name"):
                vals["name"] = row["name"]
            if row.get("gas") or row.get("quantity") or row.get("activity_type"):
                gas = _gas_for_code(self.env, row.get("gas"))
                activity = _activity_type_for_code(self.env, row.get("activity_type"))
                vals.setdefault("gas_lines", []).append(
                    {
                        "gas_id": gas.id,
                        "quantity": float(row.get("quantity") or 0.0),
                        "activity_type_id": activity.id,
                    }
                )
        if not updates:
            return True
        factors = Factor.browse(list(updates))
        # Remove all old gas lines of exactly the refreshed factors in one operation.
        Line.search([("esg_emission_factor_id", "in", factors.ids)]).unlink()
        for factor in factors:
            vals = updates[factor.id]
            write_vals = {key: value for key, value in vals.items() if key != "gas_lines"}
            write_vals["gas_line_ids"] = [
                Command.create(line) for line in vals.get("gas_lines", [])
            ]
            factor.write(write_vals)
        return True

    def action_import_factor_file(self, content, filename=""):
        """Dispatch an emission-factor file to the matching catalog importer."""
        self.ensure_one()
        name = (self.name or "").strip().lower()
        if "ademe" in name:
            return self._action_import_ademe_file(content, filename)
        return self._get_ipcc_xls_file(content, filename)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_seeded_databases(self):
        protected = self.env["ir.model.data"].sudo().search(
            [
                ("module", "=", "esg"),
                ("name", "in", ("esg_database_ademe", "esg_database_ipcc")),
                ("model", "=", "esg.database"),
                ("res_id", "in", self.ids),
            ]
        )
        if protected:
            raise UserError(self.env._("The built-in emission factor databases cannot be deleted."))
