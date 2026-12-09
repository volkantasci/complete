# Meeting Rooms (`room`)

Clean-room Odoo 20.0 AGPL-3 Meeting Rooms application for Complete.

## Features

- Office and Room directory with per-company visibility, custom dynamic per-office properties, unique public short codes, copyable room display links, background images, customizable available/booked backdrop colors, and rich-text amenities.
- Backend Bookings **Gantt** (Day scale with quarter-hour precision showing all active rooms, one-hour quick creation), **Calendar**, **List**, mobile **Kanban**, and **Form** views with strict overlap prevention and chatter tracking.
- Standalone public token-gated tablet booking kiosk (`/room/<short_code>/book`) featuring live clock/date, `AVAILABLE` / `BOOKED` translucent room-colored backdrop, `hh:mm:ss` countdown timer, **Start now** quick booking with automatic upcoming-meeting clamping, interactive 30-minute square time-slot scheduler with week navigation, edit/delete/end confirmation dialogs, two-minute inactivity auto-reset, and instant multi-screen synchronization via `bus.bus`.

## License

`AGPL-3.0-only`
