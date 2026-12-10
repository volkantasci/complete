# Maintenance - MRP (`mrp_maintenance`)

Auto-installed bridge (`auto_install: True`) linking **Enterprise Maintenance** (`maintenance_enterprise`), **Stock Maintenance** (`stock_maintenance`), and **Manufacturing Shop Floor** (`mrp_workorder`).

- **Dependencies:** `maintenance_enterprise`, `stock_maintenance`, `mrp_workorder`
- **License:** AGPL-3

## Capabilities

- Adds **Planning by Workcenter** Gantt timelines (light and dark mode) displaying work-center unavailability shading, bidirectional resource-leave synchronization across Maintenance and Manufacturing timelines, recurring preventive leaves (`1+2`), planned work-order overlap validation, and flexible slot auto-shifting with a 700-day horizon warning activity.
- Adds the **Maintenance Work Centers** Kanban overview with pending request pills, extends the Work Center form with a `Maintenance` smart button plus **Equipment** and **Maintenance** tabs (MTBF/MTTR metrics), and links Equipment records directly back to their assigned Work Center.
- Extends Maintenance Requests with Equipment vs. Work Center targeting (`For`), **Block Workcenter**, technician/team defaults, read-only Manufacturing Order / Work Order links, MO smart-button drill-down, Shop Floor trigger support, and clean action/domain restoration via `uninstall_hook`.

## Screenshots

![Planning by Workcenter Gantt timeline (desktop light)](../../docs/assets/mrp_maintenance/02-maintenance-planning-workcenter-gantt.png)

![Maintenance Work Centers Kanban overview (desktop light)](../../docs/assets/mrp_maintenance/03-maintenance-workcenters-kanban.png)

![Work Center form showing Equipment and Maintenance tabs with MTBF and MTTR metrics](../../docs/assets/mrp_maintenance/04-workcenter-form-maintenance-tab.png)

![Equipment form showing linked Work Center field and smart button](../../docs/assets/mrp_maintenance/05-equipment-form-workcenter-link.png)

![Maintenance Request form in Work Center mode with Block Workcenter and MO/WO links](../../docs/assets/mrp_maintenance/06-maintenance-request-workcenter-form.png)

![Planning by Workcenter Gantt timeline (desktop dark)](../../docs/assets/mrp_maintenance/21-maintenance-workcenter-gantt.dark.png)
