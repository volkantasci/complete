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
