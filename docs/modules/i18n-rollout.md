# Turkish i18n rollout: inventory and tiers

This page records the measured Turkish translation gap in the Complete repository and
the rollout order. It is reproducible with
`python -m tools.i18n_tools inventory` (see [i18n-terms-tr.md](i18n-terms-tr.md) for
the terminology and tool usage).

## Baseline

Odoo Community core already ships official Turkish translations: 430 of 712
Community add-ons in the Odoo 20 reference tree have an `i18n/tr.po`
(`odoo-reference/community/odoo-20.0.post20261223/odoo/addons/*/i18n/tr.po`: 430).
The gap is therefore in the clean-room add-ons under `addons/` and in the OCA
modules under `oca/` that were ported without a Turkish file. Complete does not
duplicate Community translations; it translates its own English msgids, using
Community Turkish for terminology consistency.

## Measured gap (source extractor)

Measured at base `080c692f` plus the two pilot `tr.po` files of this track (the
`excluded` tier accounts for 58 modules and 5,378 terms of the totals below):

| Area | Modules | With `tr.po` | Missing `tr.po` | Translatable terms in missing modules |
|---|---:|---:|---:|---:|
| `addons/` | 212 | 24 | 188 | 15,202 |
| `oca/` | 109 | 51 | 58 | 1,293 |
| **Total** | **321** | **75** | **246** | **16,495** |

Term counts come from the documented source extractor in `tools/i18n_tools.py`
(`_()`/`_lt()` Python literals, `_t()` JavaScript calls, QWeb text and translated
attributes, data/view XML translated attributes and record text, manifest name and
summary, README module description, base-field labels redefined by the module, and
XML constraint messages). It does not need a database; it reproduces the same
msgid set as Odoo 20 `i18n export` minus database-derived labels (model names,
inherited field help) and without duplicates across modules.

The pilot modules `web_enterprise` and `mrp_workorder` are no longer missing:
their `tr.po` files cover 23/23 and 317/317 Odoo-exported msgids (100 %), see
[pilot coverage](#pilot-coverage).

## Tiers

### T0 — shell, accounting and factory daily use (missing: 16 modules, 3,093 terms)

In rollout order (largest first for planning):

| Module | Terms |
|---|---:|
| `web_studio` | 476 |
| `account_reports` | 429 |
| `planning` | 383 |
| `mrp_plm` | 370 |
| `stock_barcode` | 279 |
| `timesheet_grid` | 183 |
| `planning_field_service` | 180 |
| `mrp_mps` | 147 |
| `account_accountant` | 143 |
| `quality_control` | 129 |
| `quality` | 107 |
| `stock_barcode_mrp` | 96 |
| `project_enterprise` | 95 |
| `quality_mrp` | 20 |
| `maintenance_enterprise` | 8 |
| `accountant` | 3 |

Already done in this track: `web_enterprise` (23) and `mrp_workorder` (317).
`mrp_account_enterprise` is T0 but excluded from the initial rollout (see below).

### T1 — other user-facing apps and bridges (missing: 157 modules, 7,471 terms)

This is the bulk of the remaining modules. Largest missing first: `esg` (795),
`hr_payroll` (571), `appointment` (529), `dms` (294), `hr_referral` (289),
`hr_appraisal` (278), `equity` (262), `hr_contract_salary` (242), `sale_renting`
(192), `approvals` (170), `mrp_multi_level` (160), `account_direct_debit` (138),
`room` (127), `data_cleaning` (124), `hr_appraisal_survey` (117). The full list is
`python -m tools.i18n_tools inventory --tier T1 --format table`.

### T2 — small bridges, demo-only and developer tools (missing: 15 modules, 553 terms)

`test_web_gantt` (119), `databases` (117), `pos_settle_due` (77), `web_map` (50),
`web_cohort` (32), `crm_helpdesk` (26), `l10n_tr_nilvera_edispatch_quality` (26),
`test_timer` (25), `web_grid` (24), `timer` (13), `web_mobile` (12),
`product_unspsc` (11), `databases_auth` (8), `pos_hr_mobile` (4),
`l10n_tr_nilvera_einvoice_subscription_sale` (3).

### Excluded from the initial rollout (58 modules, 5,378 terms)

Modules whose English strings are still changing in R1 batches 043/048, plus
`mrp_account_enterprise` (batch 049 adds new strings there; translate it only
after 049 or with a note):

- `documents*`, `sign`, `hr_recruitment_sign`, `spreadsheet_edition*`,
  `spreadsheet_dashboard_edition`, `spreadsheet_dashboard_documents`,
- `knowledge`, `website_helpdesk*`, `website_knowledge`, `website_helpdesk_slides*`,
- `pos_enterprise*`, `pos_restaurant_preparation_display`, `helpdesk*`,
- `frontdesk`, `whatsapp*`, `marketing_automation`, `social*`, `sale_subscription`,
  `voip`,
- `mrp_account_enterprise`.

Translating them now would create obsolete msgids that the next English edit
breaks; they return to the inventory once their strings are frozen (the tool
classifies them under the `excluded` tier).

## Pilot coverage

| Module | Odoo POT msgids | Translated | Validator |
|---|---:|---:|---|
| `addons/web_enterprise/i18n/tr.po` | 23 | 23 (100 %) | OK |
| `addons/mrp_workorder/i18n/tr.po` | 317 | 317 (100 %) | OK |

Both files include the README module description, and the `tr.po` headers carry
`Language: tr`, `Content-Type: text/plain; charset=UTF-8`, and
`Plural-Forms: nplurals=2; plural=(n != 1);`. They were validated with
`python -m tools.i18n_tools validate` and loaded into a fresh Odoo 20 scratch
database (`r2_i18n_scratch`, `tr_TR` active):

- `odoo i18n import -l tr_TR -w addons/web_enterprise/i18n/tr.po addons/mrp_workorder/i18n/tr.po`
  reported `translations are loaded successfully`;
- server-side labels render in Turkish: model names (`res.users` = Kullanıcı,
  `res.users.settings` = Kullanıcı ayarları, `ir.http` = HTTP Yönlendirme,
  `mrp.workorder` = İş Emri, `quality.point` = Kalite Denetim Kontrol Noktası,
  `quality.check` = Kalite Denetim Kaydı), fields (`color_scheme` = Renk Şeması,
  `current_quality_check_id` = Geçerli Adım, `check_ids` = Operasyon Adımları,
  `employee_assigned_ids` = Atanmış Operatörler, `employee_ids` on `mrp.production`
  = Etkin Operatörler, on `mrp.workorder` = Çalışan Operatörler), groups
  (`group_mrp_wo_shop_floor` = Üretim Alanı Uygulaması, `group_mrp_wo_tablet_timer`
  = Üretim Alanı İş Emri Zamanlayıcısı), menus/actions (Üretim Alanı, Genel Bakış),
  step types (`Take a Picture` = Fotoğraf Çek, `Register Production` = Üretim Kaydet,
  `Print Lot/SN Label` = Lot/Seri Etiketi Yazdır, `Register By-products` = Yan Ürünleri
  Kaydet), and module metadata (description, summary, `Web Kurumsal`);
- `code_translations.get_python_translations("mrp_workorder", "tr_TR")` returns
  `Work order not found.` → `İş emri bulunamadı.`; the web/JS message table returns
  `Home` → `Ana Sayfa`, `Previous view` → `Önceki görünüm`, `Find an app or menu` →
  `Uygulama veya menü bul`, `My WO` → `İş Emirlerim`, `Pass` → `Geçti`, `Produce` →
  `Üret`, `Reload Data` → `Verileri Yeniden Yükle`.

## Recommended wave order and effort

Measured pilot throughput: 340 Odoo-exported msgids plus ~510 lines of module
description were authored, validated and loaded in one focused implementer session
(roughly 1.5–2 h including tooling, glossary and DB round-trip, i.e. about 250–340
msgids per focused session for modules of this size; small modules are faster per
term). Based on that:

1. **Wave T0-a (shell/accounting, ~1,300 terms):** `accountant`, `account_reports`,
   `account_accountant`, then `web_studio`. These are the screens every user opens
   daily, and `account_reports` reuses the accounting glossary already in place.
2. **Wave T0-b (factory, ~1,700 terms):** `mrp_plm`, `mrp_mps`, `quality`,
   `quality_control`, `quality_mrp`, `stock_barcode`, `stock_barcode_mrp` —
   `mrp_workorder` already establishes the Shop Floor vocabulary.
3. **Wave T0-c (planning/timesheet/project, ~760 terms):** `planning`,
   `planning_field_service`, `timesheet_grid`, `project_enterprise`,
   `maintenance_enterprise`.
4. **Wave T1:** other user-facing apps and bridges, largest first (7,429 terms).
5. **Wave T2:** small bridges, demo-only and developer tools (553 terms).
6. **Deferred:** the 58 excluded modules (5,378 terms) once 043/048 (and 049 for
   `mrp_account_enterprise`) freeze their strings.

Rough effort at the measured pilot rate: T0 3,093 terms ≈ 3–4 focused sessions
(1–2 working days); T1 7,471 terms ≈ 6–8 sessions (3–4 days); T2 553 terms ≈
half a session; excluded 5,378 terms ≈ 4–6 sessions after the freeze. Every module
must pass `python -m tools.i18n_tools validate` and the `coverage` check against an
Odoo 20 POT exported from a scratch DB before it is committed.
