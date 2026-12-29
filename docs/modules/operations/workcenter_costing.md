# Workcenter costing (tezgah maliyeti)

Original Complete feature, not an Enterprise parity slice. It adds work center cost components, a work center based cost analysis report and a live work center cost view on top of Odoo 20 Community Manufacturing and the existing Production Analysis (`mrp.report`).

## Purpose
- Make the standard work center hourly cost (`mrp.workcenter.costs_hour`, used by MO valuation, `mrp.workorder._cal_cost`, Production Analysis and work center analytics) the sum of explicit cost components instead of a single manual number.
- Give a per work order/operation breakdown of cost by type, hours, total and unit cost to complement the MO-based Production Analysis.
- Show the accrued cost of currently running work orders per work center (live cost).

## Data model
### `complete.workcenter.cost.component`
| Field | Type | Meaning |
|---|---|---|
| `workcenter_id` | Many2one `mrp.workcenter` (required, cascade) | Owner work center |
| `sequence` | Integer | Order in the cost structure tab |
| `name` | Char (required) | Component label |
| `cost_type` | Selection: energy, depreciation, tooling, maintenance, labor, overhead, other | Cost bucket |
| `cost_basis` | Selection: hourly, monthly | How `amount` is stated |
| `amount` | Monetary (company currency) | Amount in the chosen basis |
| `currency_id` | Many2one `res.currency` (related, stored) | Company currency of the work center |
| `hourly_cost` | Float (computed, stored) | Hourly rate (see formula) |
| `active` | Boolean | Inactive components are ignored everywhere |

### `mrp.workcenter` extensions
| Field | Type | Meaning |
|---|---|---|
| `monthly_planned_hours` | Float, default 176.0 | Planned monthly hours for monthly-to-hourly conversion |
| `cost_component_ids` | One2many `complete.workcenter.cost.component` | Cost structure |
| `component_costs_hour` | Float, computed | Sum of active component `hourly_cost` |
| `has_cost_components` | Boolean, computed | True when at least one active component exists |
| `effective_hourly_cost` | Float, computed | `component_costs_hour` when components exist, else `costs_hour` |
| `manual_costs_hour` | Float, stored | Manual rate preserved while components drive `costs_hour` |
| `open_workorder_count` | Integer, computed, searchable | Open (not done/cancel) work orders on the work center |
| `live_hours` | Float, computed | Hours accrued on those work orders up to now |
| `live_cost` | Monetary, computed | `live_hours` x active rate |

## Cost formulas and invariants
- Hourly component: `hourly_cost = amount`.
- Monthly component: `hourly_cost = amount / monthly_planned_hours`; when `monthly_planned_hours <= 0` the rate is `0.0` (zero guard). `monthly_planned_hours` cannot be negative (constraint).
- `component_costs_hour = sum(hourly_cost for active components)`.
- **Standard hourly cost invariant:** when a work center has at least one active component, `costs_hour = component_costs_hour`; when it has none, `costs_hour` keeps the manual value. Creating the first component records the current `costs_hour` in `manual_costs_hour` before the component sum takes over; removing the last component restores `manual_costs_hour` into `costs_hour`. Changing a component amount, basis, type, active flag or `monthly_planned_hours` recalculates the sum and writes it to `costs_hour`. Existing manual behavior (no components) is untouched; `mrp_account_enterprise` and CE costing paths read `costs_hour` as before.
- Existing databases on install: the module's `init` copies a non-zero `costs_hour` into `manual_costs_hour` for work centers without components, so the manual rate is preserved if components are added later.
- Report row costs: `type_cost = hours x type_hourly_rate`; `total_cost = hours x hourly_rate`, where `hourly_rate` is `component_costs_hour` when the work center has active components, else the work order/standard rate used by Production Analysis (`workorder.costs_hour or workcenter.costs_hour`). Without components the entire total is represented under `other_cost` and the other six buckets are `0` (the breakdown is not fabricated).
- `unit_cost = total_cost / qty_produced` when `qty_produced != 0`, else `0`.

## Workcenter Cost Analysis report
Model `complete.workcenter.cost.report` (`_auto = False`, SQL view over `mrp.workorder` with `state != 'cancel'`, so one row per non-cancelled work order/operation).
- **Date source:** `workorder.date_start`, falling back to the production date start, then `workorder.date_finished`, then the production date finished.
- **Hours source:** same semantics as Production Analysis (`mrp_account_enterprise.report.mrp_report._operation_duration_sql`): the work order's stored `duration`, or its `duration_expected` when `cost_mode = 'estimated'` and `duration_expected <> 0`. Hours = minutes / 60.
- **Fields:** work order, manufacturing order, work center, operation, operation name, product, date, status, quantity produced, hours, per-type costs (`energy_cost`, `depreciation_cost`, `tooling_cost`, `maintenance_cost`, `labor_cost`, `overhead_cost`, `other_cost`), `total_cost`, `hourly_rate`, `unit_cost`, currency, company.
- **Views:** list (optional breakdown columns), form, pivot (work center rows, operation columns, total cost/hours/quantity measures), graph (bars by work center over date), search with Date period filter and group-by filters for Work Center, Operation, Product, Manufacturing Order and Date. Filters are also available as search fields for period, work center, product and MO.
- **Menu:** Manufacturing > Reporting > Workcenter Cost Analysis, `mrp.group_mrp_manager` like Production Analysis. Cost/breakdown fields carry `mrp.group_mrp_routings`, consistent with Production Analysis cost fields.
- **Currency:** company currency of the work order's production; `unit_cost` average is quantity-weighted in `_read_group`.

## Live workcenter cost semantics
- Work orders on the work center with `state not in ('done', 'cancel')` (blocked, ready, progress) are open.
- For each open work order every time log (`mrp.workcenter.productivity`) is counted: closed logs use `date_end - date_start`; open logs (`date_end` empty) use `now - date_start`. Overlapping intervals are merged so parallel timers count once. Elapsed minutes are converted to hours.
- `live_hours` is the sum over open work orders; `live_cost = live_hours x rate`, where rate is `component_costs_hour` when active components exist, else `costs_hour`.
- `now` defaults to `fields.Datetime.now()` and is frozen for tests through the `wc_costing_now` context key (injected via `@api.depends_context`).
- Computed on read/reload (no stored values, no websocket): reopen the form/list or reload the browser to refresh. The dedicated list menu is Manufacturing > Reporting > Live Workcenter Cost (`mrp.group_mrp_manager`); live values are also on the work center form and optional list columns.

## Security / access
- `complete.workcenter.cost.component`: `mrp.group_mrp_manager` create/read/write/delete; `mrp.group_mrp_user` read only; multi-company rule on `workcenter_id.company_id in company_ids`.
- `complete.workcenter.cost.report`: `mrp.group_mrp_manager` read only; multi-company rule on `company_id in company_ids`. Users without manufacturing manager rights cannot read the report; report and live cost columns are restricted to users who can see work center costs (`mrp.group_mrp_routings` for cost fields on work centers is inherited from Production Analysis conventions; the component/report models require manager access).
- Menus carry `mrp.group_mrp_manager`.

## v1 limitations
- Costs use the current component rates at read time; there is no historical rate snapshot per period. A future enhancement could snapshot component rates onto work orders at completion.
- Live cost counts all logs of open work orders (any loss type), including blocked/non-productive time, and does not convert through the resource calendar; it is wall-clock elapsed time merged per work order.
- Live cost is not stored and therefore not groupable/searchable beyond open work order count; report averages are read-time based.
- The report includes non-cancelled work orders; the date is the work order start date, not a posting/completion date.

## Turkish terms
Work Center = İş Merkezi; Work Order = İş Emri; Manufacturing Order = Üretim Emri; Operation = Operasyon; Reporting = Raporlama; Depreciation = Amortisman; Cost Component = Maliyet Bileşeni; Cost Type = Maliyet Türü; Hourly Rate = Saatlik Ücret; Live Cost = Anlık Maliyet; Monthly Planned Hours = Aylık Planlanan Saat.

## Usage steps
1. Manufacturing > Configuration (or Operations) > Work Centers: open a work center, enter **Monthly Planned Hours** if needed, and add **Cost Components** in the Cost Components tab (name, cost type, basis, amount). The Costing Information group shows component total, effective hourly cost and live cost.
2. Save; `costs_hour` now equals the component sum (manual rate is preserved in `manual_costs_hour`).
3. Manufacturing > Reporting > Workcenter Cost Analysis: filter by period/work center/product/MO, group by work center, operation, product, MO or date, switch to pivot or graph.
4. Manufacturing > Reporting > Live Workcenter Cost: see running work orders' accrued hours and cost; reload to refresh.
