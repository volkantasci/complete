# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging

from odoo import api, models
from odoo.exceptions import AccessError

_logger = logging.getLogger(__name__)


class PosLoadMixin(models.AbstractModel):
    _inherit = 'pos.load.mixin'

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        return []

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):
        return []

    @api.model
    def _load_pos_preparation_data_dependencies(self):
        return []

    @api.model
    def _load_pos_preparation_data_read(self, records, config=None):
        fields = self._load_pos_preparation_data_fields()  # pdis
        if not fields:
            return []
        fields = list(fields)
        if 'write_date' not in fields and 'write_date' in self._fields:
            fields.append('write_date')
        return records._filtered_access('read').read(fields, load=False) or []

    @api.model
    def _load_prep_data_domain_and_dependencies(self, data):  # pdis
        adapted = {}
        for model_name, entry in data.items():
            if isinstance(entry, dict) and 'records' in entry:
                adapted[model_name] = entry['records']
            else:
                adapted[model_name] = entry
        fields = self._load_pos_preparation_data_fields()  # pdis
        return {
            'domain': self._load_pos_preparation_data_domain(adapted),
            'dependencies': self._load_pos_preparation_data_dependencies(),
            'fields': fields,
            'relations': self._load_data_relations(fields),
        }

    @api.model
    def _load_prep_metadata(self, data, search_params=None):
        search_params = search_params or {}
        try:
            result = self._load_prep_data_domain_and_dependencies(data)  # pdis
            domain = search_params.get('domain') or result['domain']
            data[self._name] = {
                **result,
                'records': self.search(
                    domain,
                    limit=search_params.get('limit', False),
                    offset=search_params.get('offset', 0),
                ),
            }
        except AccessError:
            data[self._name] = {
                'domain': [],
                'dependencies': [],
                'fields': [],
                'relations': {},
                'records': self.browse(),
            }
            _logger.info('Preparation display could not load model %s', self._name)
        return data

    @api.model
    def _read_prep_data_from_metadata(self, server_data, local_data, config_id=None):
        model = self._name
        local_models = (local_data or {}).get('models') or []
        local_records = (local_data or {}).get('records') or {}
        records = server_data['records']
        if model in local_models and local_records.get(model):
            known = local_records[model]
            records = records.filtered(
                lambda rec: str(rec.id) not in known
                or (rec.write_date and int(rec.write_date.timestamp()) > known[str(rec.id)])
            )
        try:
            read = self._load_pos_preparation_data_read(records, config_id)
        except AccessError:
            read = []
        return {
            'id': self.id,
            'records': read,
        }
