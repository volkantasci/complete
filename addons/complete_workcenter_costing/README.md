# Complete Workcenter Costing

Original Complete feature (not an Enterprise parity module) for manufacturing costing by work center on Odoo 20 Community.

## Features
- **Workcenter cost components** (`complete.workcenter.cost.component`): energy, depreciation, tooling, maintenance, labor, overhead and other costs entered per hour or per month, converted to an hourly rate with the work center's *Monthly Planned Hours* (default 176). The sum of active component hourly rates drives the standard `mrp.workcenter.costs_hour` used by MO costing. Without components the manual `costs_hour` is preserved unchanged.
- **Workcenter Cost Analysis** (`complete.workcenter.cost.report`): one row per work order/operation with quantity produced, hours, cost-type breakdown, total cost, hourly rate and unit cost, with list, form, pivot, graph and search views, grouped by work center, operation, product, manufacturing order and date. Menu: Manufacturing > Reporting > Workcenter Cost Analysis.
- **Live Workcenter Cost**: computed-on-read open work order count, live hours and live cost on the work center and in a dedicated list (Manufacturing > Reporting > Live Workcenter Cost). Open work orders' closed and open time logs are counted up to now; done and cancelled work orders are excluded.

## Dependencies
`mrp_account_enterprise` (which provides the Production Analysis `mrp.report` and work center costing views; pulls in `mrp_account`: `mrp`, `stock_account`).

## Usage
1. Open a work center and add **Cost Components** (Cost Components tab); choose the cost type, per hour or per month basis and amount.
2. Optionally adjust **Monthly Planned Hours** (default 176) to convert monthly costs to hourly rates.
3. The standard hourly cost follows the component sum; the Costing Information group also shows the component total and live cost.
4. Open **Manufacturing > Reporting > Workcenter Cost Analysis** for per-operation cost rows and totals; **Live Workcenter Cost** for running work orders.

## Design and tests
- Design document: [docs/modules/operations/workcenter_costing.md](../../docs/modules/operations/workcenter_costing.md)
- Tests: `make test MODULES=complete_workcenter_costing`
- Provenance: [provenance/complete_workcenter_costing.yaml](../../provenance/complete_workcenter_costing.yaml)
