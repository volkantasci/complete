# ESG (`esg`)

Sustainability and carbon-accounting application: greenhouse-gas factors,
emitted/offset emissions, the Carbon Footprint accounting report, CSRD
metrics and double materiality, stakeholder feedback, ESG actions and
Knowledge-backed VSME/CSRD disclosure reporting with PDF export.

## Provides

- Local/offline ESG catalogs (databases, emission sources, gases with GWP,
  emission factors, assignation rules) with CSV/XLSX import; no live external
  ESG data-provider HTTP connectors.
- Emission-factor database imports keep gas lines current: an IPCC import
  updates the first existing gas line of each imported factor and removes extra
  gas lines (creating one when none exists), while an ADEME refresh clears the
  old gas lines of exactly the factors being updated before writing the
  refreshed values. Re-importing the same data is idempotent and factors
  outside the import keep their gas lines.
- The custom date-range display widget used by Other Emissions, its list view
  and carbon-emission rows shows the separator arrow and end date only when an
  end date is set; a start-date-only record displays just the start date.
- Editable Carbon Emissions register (emitted/offset) over accounting and
  manual emissions, `Carbon Footprint` report handler integrated into
  Complete's `account_reports`, auto-assignment wizard/learning and kWh unit
  detach hook on uninstall.
- CSRD metrics with materiality/priority/gap scoring, stakeholder survey
  feedback wizards, ESG actions, and original clean-room VSME/CSRD Knowledge
  templates with dynamic placeholders plus a self-contained Knowledge-to-PDF
  exporter (ESG depends directly on Complete's shipped `knowledge` +
  `account_reports`; `accountant_knowledge` remains deferred).
- Clean-room SVG/OWL widgets and dashboard assets, light/dark/mobile styles,
  settings, security and tests covering the slice acceptance scenarios.

## Dependencies

`account_reports`, `knowledge`, `base_import`, `survey`, `web_hierarchy`,
`account`, `mail`, `uom`.

## Screenshots

- [ESG Dashboard](../../docs/assets/esg/esg_dashboard.png)
- [Emitted Emissions](../../docs/assets/esg/esg_emitted_emissions.png)
- [Emitted Emissions, Start Date Only](../../docs/assets/esg/esg_emitted_emissions_empty_end.png)
- [Other Emission Form, Both Dates](../../docs/assets/esg/esg_other_emission_form.png)
- [Other Emission Form, Empty End Date](../../docs/assets/esg/esg_other_emission_form_empty_end.png)
- [Other Emission Form Mobile](../../docs/assets/esg/esg_other_emission_form_mobile.png)
- [Other Emission Form, Empty End Date Mobile](../../docs/assets/esg/esg_other_emission_form_empty_end_mobile.png)
- [Other Emission Form Dark](../../docs/assets/esg/esg_other_emission_form_dark.png)
- [Other Emission Form, Empty End Date Dark](../../docs/assets/esg/esg_other_emission_form_empty_end_dark.png)
- [Emission Factor Form](../../docs/assets/esg/esg_emission_factor_form.png)
- [Emission Factor Form Dark](../../docs/assets/esg/esg_emission_factor_form_dark.png)
- [Carbon Footprint Report](../../docs/assets/esg/esg_carbon_footprint_report.png)
- [CSRD Metric Form](../../docs/assets/esg/esg_metric_form.png)
- [ESG Reports Kanban](../../docs/assets/esg/esg_reports_kanban.png)

## Tests

```
make test MODULES=esg
```

The acceptance tests cover IPCC re-import idempotency, ADEME gas-line cleanup
scoped to refreshed factors, and the date-range widget states. The on-demand
screenshot test is skipped unless `ESG_SCREENS` is set:

```
podman compose --env-file docker/versions.env --env-file docker/.env -f docker/compose.yaml run --rm -e ESG_SCREENS=1 -v "$PWD/.cache/esg_screens:/mnt/shots" odoo odoo -d test_esg -i esg --test-tags esg_screens --screenshots /mnt/shots --stop-after-init
```

## Provenance

Clean-room implementation for slice 037-wave-d9-equity-esg from the slice
specification (`complete-specs/slices/037-wave-d9-equity-esg`). All artwork
and VSME/CSRD template prose are original AGPL-3 content.
