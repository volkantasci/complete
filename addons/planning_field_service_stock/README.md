# Field Service Stock (`planning_field_service_stock`)

Clean-room Odoo 20.0 AGPL-3 bridge adding customer equipment tracking by serial or lot number to Field Service interventions.

## Scope

- Links interventions (`planning.slot.lot_ids`) to customer-owned `stock.lot` records and filters selected lots to the customer's commercial partner.
- Adds an **Equipment** tab and a **Documents** smart button opening the attached product manuals on interventions.
- Adds **Delivery Date** and an **Interventions** stat button on Lot/Serial forms, with delivery date guards tied to the outgoing customer transfer.
- Keeps Equipment and Lots/Serial Numbers settings in sync and renders an **Equipment** section on the intervention portal and PDF report.

## Provenance

Spec package: `032-wave-d4-field-service` (`model.md` 3.4). See [docs/module-authoring.md](../../docs/module-authoring.md).

## Tests

```
make test MODULES=planning_field_service_stock
```
