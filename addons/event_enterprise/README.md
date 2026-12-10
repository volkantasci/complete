# Events Organization Add-on (`event_enterprise`)

Pure XML auto-installed bridge connecting **Events** (`event`) with **Cohort** (`web_cohort`), **Gantt** (`web_gantt`), and **Map** (`web_map`).

## Capabilities

- Adds `event_enterprise.event_view_gantt` for `event.event`: non-plannable annual timeline grouped by venue (`address_id`), colored by stage (`stage_id`), with a popover header displaying event name and body showing stage and date span separated by a Material Symbol `east` arrow.
- Adds `event_enterprise.event_event_view_map` for `event.event`: plots events by partner venue address (`address_id`) with hidden partner headers and concise **Name** and **Venue** rows.
- Adds `event_enterprise.event_registration_view_cohort` for `event.registration`: backward daily churn analysis from `event_begin_date` back to `create_date` with sample preview support.
- Extends `event.action_event_view` with `gantt` and `map` view modes, and appends `cohort` to both `event.action_registration` and `event.act_event_registration_from_event` without altering `website_event_track_gantt`.

## Screenshots

![Events annual Gantt timeline grouped by venue in light mode](../../docs/assets/event_enterprise/12-backend-event-gantt.png)

![Events venue Map view plotting partner locations](../../docs/assets/event_enterprise/13-backend-event-map.png)

![Attendees backward daily churn Cohort matrix](../../docs/assets/event_enterprise/14-backend-event-registration-cohort.png)

![Events annual Gantt timeline in dark mode](../../docs/assets/event_enterprise/16-backend-event-gantt.dark.png)
