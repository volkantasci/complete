# ESG (`esg`)

Sustainability and carbon-accounting application: greenhouse-gas factors,
emitted/offset emissions, the Carbon Footprint accounting report, CSRD
metrics and double materiality, stakeholder feedback, ESG actions and
Knowledge-backed VSME/CSRD disclosure reporting with PDF export.

## Provides

- Local/offline ESG catalogs (databases, emission sources, gases with GWP,
  emission factors, assignation rules) with CSV/XLSX import; no live external
  ESG data-provider HTTP connectors.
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
- [Carbon Footprint Report](../../docs/assets/esg/esg_carbon_footprint_report.png)
- [CSRD Metric Form](../../docs/assets/esg/esg_metric_form.png)
- [ESG Reports Kanban](../../docs/assets/esg/esg_reports_kanban.png)

## Provenance

Clean-room implementation for slice 037-wave-d9-equity-esg from the slice
specification (`complete-specs/slices/037-wave-d9-equity-esg`). All artwork
and VSME/CSRD template prose are original AGPL-3 content.
