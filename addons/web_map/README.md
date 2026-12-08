# Web Map (`web_map`)

Clean-room AGPL-3.0-only Map View framework for Odoo 20 Community.

Provides `<map>` view registration (`ir.ui.view`, `ir.actions.act_window.view`),
QWeb `<popover>` support, schema validation, `_get_default_map_view`, shared
partner address and coordinate persistence (`contact_address_complete`,
`update_latitude_longitude`), optional Mapbox token configuration in General
Settings, zero-config OpenStreetMap slippy-tile rendering with offline fallback,
teardrop markers, count badges, color-coded grouping, resizable Pin List sidebar,
CardPopover integration, dark theme parity, and mobile Locations bottom sheet.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/cohort_map/`:

![Map Contacts](../../docs/assets/cohort_map/02-map-contacts.png)

![Map Contacts (Dark)](../../docs/assets/cohort_map/02-map-contacts-dark.png)

![Map Contacts (Mobile)](../../docs/assets/cohort_map/02-map-contacts.mobile.png)
