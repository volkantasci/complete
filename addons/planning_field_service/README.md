# Planning Field Service

Core Planning-unified Field Service application for Complete.

## Features

- Extends `planning.slot` with customer details, phone, priority stars, break time, signature, and a four-stage lifecycle (Draft, Scheduled, In Progress, Completed).
- Offline Haversine travel distance and duration estimation with travel-aware rescheduling and Auto Plan hooks.
- Optional technician live geolocation with daily cleanup cron.
- Customer confirmation, rating request, and report emails.
- Field Service Report QWeb PDF/HTML and customer portal routes under `/my/field-service`.
- Map, Live Map, and Map-Timeline views based on Complete's OpenStreetMap engine.
- Planning Analysis SQL dimensions for Customer, address, and priority.

## Usage

Open Planning -> Maps or the intervention form to start and complete an intervention. Enable feature toggles in Planning -> Configuration -> Settings.

## Behavior notes

- **Time allocation:** for time-allocated interventions, the allocated percentage uses allocated hours over allocated hours plus the in-schedule break; editing Break Time on the form recomputes allocated hours with the same in-schedule break.
- **Assignment editing:** assigned non-manager planning users can edit their non-draft interventions, including the resource list; removing themselves is refused with the self-unassignment policy reason (company policy, past shift or passed deadline), while adding colleagues and manager edits are allowed.
- **Location and report access:** starting or completing an intervention posts the work-location chatter note with an OpenStreetMap link only when both work-location coordinates are present; the customer OSM navigation action is unchanged. The intervention report checks read access before rendering and then reads related data with elevated access.
- **Confirmation email:** a customer confirmation is generated only when a draft intervention becomes published (Send, Publish & Send wizard or batch), grouped per company through the company confirmation template and toggle; the default-template fallback is removed. Archiving or deleting the company confirmation template also turns the toggle off; deleting the configured rating template raises a user error while archiving does not.
- **Rating request:** the request goes to the customer partner and is rated by the first public employee's work contact; it is sent once from completion when the report is not available for signature, or from the portal signature flow; the configured template parameter is read directly with no default fallback.
- **Sign-in:** when public employees are assigned, the end extension divides allocated hours by the number of public employees before adding break time, with the 1-hour default when the result is zero.
- **Portal signature:** the report page opens the signature form (existing full-name field and canvas, existing JSON endpoint) in a modal dialog that is full-screen on small viewports and shows a close button beside the name field in a landscape phone viewport (height at most 600 px). Its stylesheet ships in the front-end asset bundle only.
- **Maps:** the shared map user-position lookup resolves into the current view data when called without an explicit argument and stores a fresh copy of the user position; the locate-current-user button shows an active state while a user position is displayed and toggles the shown position off and back on through the existing locate path without starting or stopping any timer or watch. The Live Map and Field Service map inherit this behavior.
- **Lifecycle guards:** interventions in progress or completed cannot be moved back to draft or unscheduled; only planning managers can move an intervention to draft.

## Screenshots

![Planning schedule with Field Service interventions](../../docs/assets/planning_field_service/01-planning-schedule-gantt.png)
![Maps by resource](../../docs/assets/planning_field_service/02-maps-by-resource.png)
![Intervention form](../../docs/assets/planning_field_service/03-intervention-form-scheduled.png)
![Intervention list](../../docs/assets/planning_field_service/04-intervention-list.png)
![Intervention kanban](../../docs/assets/planning_field_service/05-intervention-kanban.png)
![Planning settings](../../docs/assets/planning_field_service/06-planning-settings.png)
![Intervention form dark](../../docs/assets/planning_field_service/07-intervention-form-dark.png)
![Intervention form mobile](../../docs/assets/planning_field_service/08-intervention-form-mobile.png)

## Screenshot limitations

The eight PNGs above are the baseline captures already stored under `docs/assets/planning_field_service/`; no new Complete captures were added for this delta, and none of the reference PNGs were copied. The following changed states are covered by Python/browser tests instead of screenshots:

- Portal signature modal in portrait and landscape phone layouts (the report page HTML and modal wrapper are checked by the backend/portal tests).
- Live Map user-location active state and position toggle (checked by the `web_map` browser test).
- Confirmation and rating email renderings (checked through generated mail records; no mail-client view was captured).
- In-schedule break / allocation percentage recalculations, self-unassignment warning, and report access-error dialog (backend behavior only).
