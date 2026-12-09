# Meeting Rooms (`room`)

Clean-room Odoo 20.0 AGPL-3 Meeting Rooms application for Complete, built on top
of `mail` and `web_gantt` (`application: True`, sequence `6`).

## Features

- Office and Room directory with per-company visibility, custom dynamic per-office properties, unique public short codes, copyable room display links, background images, customizable available/booked backdrop colors, and rich-text amenities.
- Backend Bookings **Gantt** (Day scale with quarter-hour precision showing all active rooms, one-hour quick creation), **Calendar**, flat **List**, flat mobile **Kanban**, and **Form** views with strict overlap prevention and chatter tracking.
- Standalone public token-gated tablet booking kiosk (`/room/<short_code>/book`) featuring live clock/date, `AVAILABLE` / `BOOKED` translucent room-colored backdrop, `hh:mm:ss` countdown timer, **Start now** quick booking with automatic upcoming-meeting clamping, interactive 30-minute square time-slot scheduler with week navigation, edit/delete/end confirmation dialogs, two-minute inactivity auto-reset, and instant multi-screen synchronization via `bus.bus`.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile
touch) under `docs/assets/room/`:

- **Bookings Gantt & Mobile Kanban (Light, Dark & Mobile)**

  ![Room Bookings Gantt (Light)](../../docs/assets/room/01-room-bookings-gantt.png)

  ![Room Bookings Gantt (Dark)](../../docs/assets/room/01-room-bookings-gantt-dark.png)

  ![Room Bookings Kanban (Mobile)](../../docs/assets/room/01-room-bookings-kanban.mobile.png)

- **Bookings List**

  ![Room Bookings List](../../docs/assets/room/02-room-bookings-list.png)

- **Meeting Rooms Directory & Room Form (Light, Dark & Mobile)**

  ![Meeting Rooms Kanban (Light)](../../docs/assets/room/03-room-rooms-kanban.png)

  ![Meeting Rooms Kanban (Dark)](../../docs/assets/room/03-room-rooms-kanban-dark.png)

  ![Meeting Rooms Kanban (Mobile)](../../docs/assets/room/03-room-rooms-kanban.mobile.png)

  ![Meeting Room Form](../../docs/assets/room/04-room-form.png)

- **Public Tablet Booking Kiosk — Available, Quick Create & Booked**

  ![Public Kiosk Available (Desktop)](../../docs/assets/room/05-room-kiosk-available.png)

  ![Public Kiosk Available (Mobile)](../../docs/assets/room/05-room-kiosk-available.mobile.png)

  ![Public Kiosk Quick Create](../../docs/assets/room/06-room-kiosk-quick-create.png)

  ![Public Kiosk Booked (Desktop)](../../docs/assets/room/07-room-kiosk-booked.png)

  ![Public Kiosk Booked (Mobile)](../../docs/assets/room/07-room-kiosk-booked.mobile.png)

- **Public Tablet Booking Kiosk — Time-Slot Scheduler (Desktop & Mobile)**

  ![Public Kiosk Scheduler (Desktop)](../../docs/assets/room/08-room-kiosk-scheduler.png)

  ![Public Kiosk Scheduler (Mobile)](../../docs/assets/room/08-room-kiosk-scheduler.mobile.png)

## License

`AGPL-3.0-only`
