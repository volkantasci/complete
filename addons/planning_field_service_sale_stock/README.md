# Field Service Sale Stock (`planning_field_service_sale_stock`)

Clean-room Odoo 20.0 AGPL-3 bridge validating physical inventory consumption for materials added during field interventions.

## Scope

- Introduces **Vehicle Warehouses** mapping service vans to technicians and synchronizing each technician's company default warehouse on create/write/unlink, with unique warehouse and one-vehicle-per-user-per-company constraints.
- Adds the **Validate Lot/Serial Number** tracking wizard (`field.service.stock.tracking`) that synchronizes chosen lots with Sales Order Items, stock moves, and customer equipment.
- Adds the **Deliveries / Done** stat button on interventions and automatically validates matching outgoing transfers when the intervention completes, updating customer equipment.
- Adds `fsm_lot_id` on Sales Order Items, procurement/warehouse resolution from the technician vehicle, tracked product helpers (`serial_missing`, `action_assign_serial`), and keeps open Field Service orders unlocked.

## Provenance

Spec package: `032-wave-d4-field-service` (`model.md` 3.6). See [docs/module-authoring.md](../../docs/module-authoring.md).

## Tests

```
make test MODULES=planning_field_service_sale_stock
```
