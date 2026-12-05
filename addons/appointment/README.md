# Appointments (`appointment`)

Clean-room AGPL-3.0-only implementation of the Appointments online scheduling and resource booking application for Odoo 20 Complete.

## Capabilities

- **Appointment Types:** Weekly repeating schedules, date-limited schedules, flexible one-shot slots, and personal Calendar Links for staff users and physical resources.
- **Availability & Capacity Engine:** Timezone-aware slot generation, staff conflict checks, resource capacity and shareability rules, symmetric linked-resource combination allocation, arrival congestion caps, and auto-confirmation thresholds.
- **Share Links & Calendar Integration:** Unique short codes (`/book/<short_code>`), Calendar `Share` dropdown (`My availabilities`, `One-time link`, `New Appointment`), `Booking Pages` sidebar, interactive drag-to-pick `Time Slots` mode, and `/Appointment` HTML editor powerbox command.
- **Schedule & Reporting:** Resource and Staff Gantt views with status pills, unavailability shading, one-click status popover (`Booked`, `Check In`, `No Show`), `Add Closing Day`, Bookings Pivot/Graph, Answer Breakdown, and Ratings.
- **Public Booking & Portal:** Unauthenticated `/appointment` directory, Step 1 date/time/entity/party-size selector, Step 2 details/questions/guests form, Step 3 confirmation/reschedule/cancel/add-guests/video page (`/calendar/view/<token>`), and `/my/appointments` Customer Portal list.
