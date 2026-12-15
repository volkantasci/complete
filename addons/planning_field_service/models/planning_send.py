# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class FieldServicePlanningSend(models.TransientModel):
    _inherit = "planning.send"

    def action_send(self):
        return super().action_send()
