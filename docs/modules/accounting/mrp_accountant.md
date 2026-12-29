# MRP/stock accountant settings bridge (`complete_mrp_accountant`)

Original Complete settings bridge for Manufacturing WIP accounting and stock valuation;
not an Enterprise parity module. It only exposes existing CE company fields and actions in
the settings screens; no model, field, or accounting rule is created or changed.

## Purpose

- Accountants can set the Manufacturing WIP account and the WIP overhead account from
  **Manufacturing > Configuration > Settings** (per company) instead of editing company
  fields directly, and reach the existing CE Manufacturing WIP wizard
  (`mrp.account.wip.accounting`) with a button/menu for month-end WIP posting and reversal.
- Accountants get an **Inventory Valuation** block in **Invoicing > Configuration >
  Settings** that opens the CE valued stock locations (Production / Inventory Loss usages
  that carry a valuation account) and the CE per-category valuation settings (Product
  Categories).
- No duplicate Enterprise company-level valuation fields are introduced; CE's per-category
  valuation model (`product.category`: `property_valuation`, `property_cost_method`,
  `property_stock_valuation_account_id`) stays the single source of truth.

## CE fields exposed

| Settings field | CE company field (source) | Meaning |
|---|---|---|
| `account_production_wip_account_id` | `res.company.account_production_wip_account_id` (CE `stock_account/models/res_company.py:11`) | Production WIP account debited on a Manufacturing WIP entry |
| `account_production_wip_overhead_account_id` | `res.company.account_production_wip_overhead_account_id` (CE `stock_account/models/res_company.py:12`) | Production WIP overhead account credited for work-center overhead |

Both settings fields are `related="company_id.<field>"`, `readonly=False` (so the same
field works for the single-company form and the multi-company company switcher), with an
account domain excluding `off_balance`, `asset_receivable` and `liability_payable`.
Persistence is the CE company field itself: saving writes to `res.company` per company
through the standard related-field settings mechanism; no extra storage, model, or
migration is added.

## Settings UI

- **Manufacturing > Configuration > Settings** (`mrp.res_config_settings_view_form`, inside
  the `mrp` app carrying `mrp.group_mrp_manager` as in CE): a new **WIP Accounting** block
  (`complete_mrp_wip_accounting_setting_container`) appears after the CE Operations block:
  - setting `complete_mrp_wip_accounts` (`company_dependent="1"`) with the two account
    fields;
  - setting `complete_mrp_wip_wizard` with a **Post WIP Accounting Entry** button
    (`type="action"`, `%(mrp_account.action_wip_accounting)d`, visible to
    `account.group_account_manager`) opening the existing CE wizard.
- **Invoicing > Configuration > Settings** (`account.res_config_settings_view_form`):
  a new **Inventory Valuation** block (`complete_inventory_valuation_setting_container`)
  after the CE Fiscal Periods block, inside the CE `account` app:
  - setting `complete_stock_open_valued_locations`: **Valued Locations** button
    (`action_stock_open_valued_locations`);
  - setting `complete_stock_valuation_categories`: **Product Categories** button
    (`action_open_inventory_valuation_categories`).
- **Invoicing > Accounting > Closing > Post WIP Accounting Entry** menu
  (`menu_mrp_wip_accounting`, `account.group_account_manager`) opens the same CE
  `mrp_account.action_wip_accounting` action for manual month-end WIP posting when no
  manufacturing order is selected.

## Actions

- `complete_mrp_accountant.action_prod_inv_location_form` (act_window on
  `stock.location`, `view_mode=list,form`, views `stock.view_location_tree2` and
  `stock.view_location_search`) with context
  `{'search_default_inventory': 1, 'search_default_prod_inv_location': 1}`: the two
  existing CE search filters (`inventory` = Inventory Loss, `prod_inv_location` =
  Production) are in the same search-view filter group, so they OR to the locations whose
  usage carries a valuation account and which appear in the stock valuation closing
  reclassification (CE `stock_account` location form shows `valuation_account_id` only
  for `usage in ('inventory', 'production')`).
  `ResConfigSettings.action_stock_open_valued_locations` returns this action via
  `_for_xml_id`.
- `ResConfigSettings.action_open_inventory_valuation_categories` opens CE
  `product.product_category_action_form` (Product Categories), where
  `property_valuation`, `property_cost_method` and `property_stock_valuation_account_id`
  live on the Accounting tab of each category.
- `mrp_account.action_wip_accounting` is the real existing CE wizard action
  (`mrp.account.wip.accounting`, bound to `mrp.production`, `target=new`); this module
  only references it, it does not redefine it. The wizard also works without an active
  manufacturing order: it defaults to a manual entry whose reference contains
  "Manual Entry".

## Limits

- Settings/UI bridge only: no new model, no WIP posting logic, no valuation computation,
  no automatic WIP entry. The WIP entry itself remains the CE wizard
  (`mrp.account.wip.accounting.confirm`).
- No Enterprise company-level valuation fields (`valuation_method`,
  `stock_valuation_account_id`, `stock_journal_id`) are introduced; valuation is chosen
  per product category in CE.
- The **WIP Accounting** block is under the Manufacturing app and therefore visible to
  `mrp.group_mrp_manager` (the CE app gate); the wizard button and menu are additionally
  restricted to `account.group_account_manager` (CE wizard ACL is
  `account.group_account_manager`). The **Inventory Valuation** block is under the
  Invoicing app and visible to accounting managers (`account.group_account_manager`).
- **049 is not built on this module**: `complete_workcenter_costing` (049) depends on
  `mrp_account_enterprise`/`mrp_account` and uses `mrp.workcenter.costs_hour` and
  work-center component rates; `complete_mrp_accountant` exposes WIP accounts and the WIP
  wizard only, and does not feed `costs_hour` or work-center costing. The two modules are
  independent.
- Only the CE account domain for WIP accounts is applied; the CE wizard itself resolves
  defaults (journal, overhead account fallback to `property_stock_account_production_cost_id`)
  unchanged.

## Turkish terms

Work in Progress (WIP) = Devam Eden Üretim (YMM); Production WIP Account = Üretim WIP
Hesabı; Production WIP Overhead Account = Üretim WIP Genel Gider Hesabı; WIP Accounting =
WIP Muhasebesi; Inventory Valuation = Stok Değerleme; Valued Locations = Değerlenen
Konumlar; Product Categories = Ürün Kategorileri; Post WIP Accounting Entry = WIP Muhasebe
Kaydını Muhasebeleştir; Settings = Ayarlar; Manufacturing = Üretim; Invoicing = Fatura.

## Usage steps

1. Open **Invoicing > Configuration > Settings > Inventory Valuation**: click **Valued
   Locations** to review Production / Inventory Loss locations (each can carry a valuation
   account on its Accounting Information group), or **Product Categories** to set
   Valuation, Cost Method and Stock Valuation Account per product category.
2. Open **Manufacturing > Configuration > Settings > WIP Accounting**: choose the
   Production WIP Account and Production WIP Overhead Account for the current company
   (switch companies with the company selector to configure another company), then click
   **Post WIP Accounting Entry** (or **Invoicing > Accounting > Closing > Post WIP
   Accounting Entry**) to open the CE wizard and post/reverse a WIP entry.

## Security / access

- No new ACL, record rule, or model: the module only exposes existing company fields via
  `res.config.settings` (settings access is the standard admin/settings access, and the
  related fields write the CE company fields with the user's rights) and references
  existing CE actions/views with their own groups.
- Menu `complete_mrp_accountant.menu_mrp_wip_accounting` is restricted to
  `account.group_account_manager`; the settings wizard button follows the same group.

## Tests

- `tests/test_mrp_accountant.py` (11 tests): related fields exist with help and account
  domain; settings form contains both blocks under the correct CE apps; saving persists
  per company and clearing one company does not touch another; domain excludes
  receivable/off-balance; valued-locations action model/views/context and method return;
  OR search domain on production/inventory usages; product category shortcut and CE
  valuation fields present on the category form; WIP wizard shortcut is the existing CE
  action (binding, target, menu parent, manual-entry defaults, no posting); manifest
  metadata; tr.po labels present.

## Files

- `addons/complete_mrp_accountant/__manifest__.py` — depends `mrp_account`,
  `stock_account`, `account`; loads the three view files.
- `addons/complete_mrp_accountant/models/res_config_settings.py` — related WIP fields,
  valued-locations and product-category actions.
- `addons/complete_mrp_accountant/views/res_config_settings_views.xml` — Manufacturing
  WIP Accounting block and Invoicing Inventory Valuation block.
- `addons/complete_mrp_accountant/views/stock_location_views.xml` — valued-locations
  action record.
- `addons/complete_mrp_accountant/wizard/mrp_wip_accounting_views.xml` — Closing menu
  entry pointing at CE `mrp_account.action_wip_accounting`.
- `addons/complete_mrp_accountant/i18n/tr.po` — Turkish strings (100% source coverage).
- `provenance/complete_mrp_accountant.yaml` — original-track provenance.
