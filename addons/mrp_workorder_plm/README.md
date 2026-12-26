# PLM integration for Work Order Instructions (`mrp_workorder_plm`)

Auto-installed bridge (`auto_install: True`) linking **Manufacturing Shop Floor** (`mrp_workorder`) and **Product Lifecycle Management** (`mrp_plm`).

- **Dependencies:** `mrp_workorder`, `mrp_plm`
- **License:** AGPL-3

## Capabilities

- Surfaces operation-level quality instruction diffs (Add, Update including test-type transitions, and Delete) referencing Quality Points inside the ECO Review summary with clickable record links.
- Connects Shop Floor chain insertions (`add_check_in_chain()`) and the change-proposal wizard (`update_step`, `remove_step`, `set_picture`) to open ECO draft revisions (resequencing steps, logging To-Do activities when missing, and rejecting ambiguous draft operations with a `UserError`).
- Clones baseline operation quality steps automatically when a Manufacturing Order triggers revision BoM cloning (`_create_revision_bom()`).
- **Sequence-aware quality-point sync (Wave R1 / 046):** the `_get_sync_values` match key adds the point sequence, so reordering draft steps produces a change line and the ECO applies the new order. New Shop Floor steps get the next operation sequence (highest sequence of the operation + 10, or 10) while the remaining draft points are resequenced in chain order.

## Screenshots

![ECO Review summary showing operation step instruction changes](../../docs/assets/mrp_workorder_plm/15-eco-form-operation-step-changes.png)
