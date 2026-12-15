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

## Screenshots

![Planning schedule with Field Service interventions](../../docs/assets/planning_field_service/01-planning-schedule-gantt.png)
![Maps by resource](../../docs/assets/planning_field_service/02-maps-by-resource.png)
![Intervention form](../../docs/assets/planning_field_service/03-intervention-form-scheduled.png)
![Intervention list](../../docs/assets/planning_field_service/04-intervention-list.png)
![Intervention kanban](../../docs/assets/planning_field_service/05-intervention-kanban.png)
![Planning settings](../../docs/assets/planning_field_service/06-planning-settings.png)
![Intervention form dark](../../docs/assets/planning_field_service/07-intervention-form-dark.png)
![Intervention form mobile](../../docs/assets/planning_field_service/08-intervention-form-mobile.png)
