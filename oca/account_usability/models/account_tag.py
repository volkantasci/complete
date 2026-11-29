# Copyright 2018 FOREST AND BIOMASS ROMANIA SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models

# Table of the tag_ids field of account.account (account module): this field
# reads and writes the same links from the tag side.
ACCOUNT_TAG_TABLE = "account_account_account_tag"


class AccountAccountTag(models.Model):
    _inherit = "account.account.tag"

    # The tag form cannot edit tag_ids of the accounts; this inverse can.
    account_ids = fields.Many2many("account.account", ACCOUNT_TAG_TABLE, string="Accounts")
