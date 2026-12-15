# Field Service Reports (`planning_field_service_worksheet`)

Clean-room Odoo 20.0 AGPL-3 bridge connecting Field Service interventions to the canonical property-based worksheet framework.

## Scope

- Adds shift-scoped **Configuration -> Worksheet Templates** (planning managers).
- Adds `worksheet_template_id`, `worksheet_properties`, and `photo_ids` to interventions and a **Worksheet** tab plus a multi-photo gallery header button.
- Propagates the worksheet template from Shift Templates onto shifts.
- Registers `planning.slot` with the worksheet deletion guard and adds the worksheet template dimension to Planning Analysis and to the intervention portal and PDF reports.

## Provenance

Spec package: `032-wave-d4-field-service` (`model.md` 3.3). See [docs/module-authoring.md](../../docs/module-authoring.md).

## Tests

```
make test MODULES=planning_field_service_worksheet
```

## Screenshots

![Worksheet templates](../../docs/assets/planning_field_service_worksheet/01-worksheet-templates-list.png)
![Intervention worksheet tab](../../docs/assets/planning_field_service_worksheet/02-intervention-worksheet-tab.png)
