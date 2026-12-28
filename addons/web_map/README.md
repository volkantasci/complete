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

## User location behavior

- The map model's user-position lookup accepts an explicit view-data argument (`_resolveUserAnchor(data = this.state)`) and defaults to the current map state when called without one; the resolved position is always a fresh copy, never an alias of a service-owned object.
- The locate-current-user toolbar button carries an active state while a user position is displayed; the first click clears the shown position and the next one resolves the current position again through the existing browser-GPS/manual/saved/company-address path, without starting or stopping any timer or watch. The Field Service map and Live Map inherit this behavior.
- The existing map markers, routes, pins, sidebar, dark theme, and technician locate action are unchanged.

## Screenshot limitations

The three PNGs above are the existing baseline captures under `docs/assets/cohort_map/`; no new Complete captures were added for the user-location active-state or toggle behavior, which is covered by the `TestWebMapUserLocationUI` headless browser test instead.
