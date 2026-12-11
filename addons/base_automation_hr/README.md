# Automation Rules based on Employee Contracts (`base_automation_hr`)

Auto-installed bridge (`auto_install: True`) linking **Automation Rules** (`base_automation`) with **Employees** (`hr`).

- **Dependencies:** `base_automation`, `hr`
- **License:** AGPL-3

## Capabilities

- Adds the **Use employee work schedule** (`trg_date_resource_field_id`) selector on date-based `base.automation` rules directly above **Use Calendar**.
- Resolves the target user's linked employee contract version working calendar (`resource.calendar`) for day-based delay scheduling and falls back cleanly to standard calendar/wall-clock behavior when no user or contract work schedule is configured.

## Screenshots

![Automation rule configured with Use employee work schedule](../../docs/assets/base_automation_hr/20-base-automation-hr-rule.png)
