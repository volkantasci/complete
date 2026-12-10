# MRP Subcontracting Quality (`mrp_subcontracting_quality`)

Auto-installed runtime bridge (`auto_install: True`) linking **Quality Control** (`quality_control`) and **MRP Subcontracting** (`mrp_subcontracting`).

- **Dependencies:** `quality_control`, `mrp_subcontracting`
- **License:** AGPL-3

## Capabilities

- Allows authenticated subcontractor portal users editing subcontracted component move lines to remove pending linked quality checks via tightly scoped `sudo()` elevation without leaking elevated rights beyond the unlink operation.
- Keeps non-subcontractor portal users strictly blocked with `AccessError`.

## Screenshots

This addon is a runtime-only portal access-control bridge with no standalone screens.
