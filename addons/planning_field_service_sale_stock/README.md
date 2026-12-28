# Field Service Sale Stock (`planning_field_service_sale_stock`)

Clean-room Odoo 20.0 AGPL-3 bridge validating physical inventory consumption for materials added during field interventions.

## Scope

- Introduces **Vehicle Warehouses** mapping service vans to technicians and synchronizing each technician's company default warehouse on create/write/unlink, with unique warehouse and one-vehicle-per-user-per-company constraints.
- Adds the **Validate Lot/Serial Number** tracking wizard (`field.service.stock.tracking`) that synchronizes chosen lots with Sales Order Items, stock moves, and customer equipment.
- Adds the **Deliveries / Done** stat button on interventions and automatically validates matching outgoing transfers when the intervention completes, updating customer equipment.
- Adds `fsm_lot_id` on Sales Order Items, procurement/warehouse resolution from the technician vehicle, tracked product helpers (`serial_missing`, `action_assign_serial`), and keeps open Field Service orders unlocked.
- Batch 045 (R25): materials preparation delegates the auto-delivery decision to the shared hook, excludes stock-delivered lines (`qty_delivered_method = stock_move`), and validates stock unless the non-cancelled, non-destination stock moves of the order's lines total more than the ordered quantity — in that case validation is skipped and the decrease of the ordered quantity is logged on the order.

## Batch 045 delta (R25)

- **Auto-delivery hook:** `planning.slot._can_auto_deliver_material` excludes lines whose delivered quantity comes from stock moves; a stock-delivered line takes its delivered quantity only from stock validation, never from the automatic write on completion.
- **Stock validation skip (moves exceed ordered):** `planning.slot._prepare_materials_delivery` sums the non-cancelled, non-destination moves per stock-managed line (`_has_stock_overflow` / `_get_stock_move_total`); on overflow it logs the decreased ordered quantity (`_log_decreased_ordered_quantity`) and leaves validation skipped. Otherwise `_validate_stock()` runs and the moves' done quantities become the delivered quantities.
- **Warranty:** the under-warranty material zero-price rule stays in force on a warranty intervention.
- **Tests:** `tests/test_sale_stock.py` covers A22 (moves exceed vs. cover the ordered quantity, milestone service lines and stock-delivered lines not auto-delivered) and A25 material zero-price.
- **Screenshots:** no new UI surface is introduced by this module's batch 045 delta (behaviour is computed on existing intervention and delivery surfaces); baseline captures remain under `docs/assets/planning_field_service/`.

## Provenance

Spec package: `032-wave-d4-field-service` (`model.md` 3.6). See [docs/module-authoring.md](../../docs/module-authoring.md).

## Tests

```
make test MODULES=planning_field_service_sale_stock
```
