# Turkish i18n rollout: inventory and tiers

This page records the measured Turkish translation inventory in the Complete repository
and the rollout order. It is reproducible with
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

## Measured inventory after all waves (source extractor)

Recomputed on local main `406e09e7` with `python -m tools.i18n_tools inventory`. The tool
scans `addons/` and `oca/` modules that carry a manifest (349 modules = 240 `addons/` +
109 `oca/`); `upstream/` modules keep their upstream translations and are not part of the
inventory table. Repo-wide `tr.po` files: **352** (240 `addons/` + 109 `oca/` + 3
`upstream/`) — every repository module now has one. R3 translated the last 73 baseline
modules (T2 15 + excluded 58; 5,975 source terms); EE-1 added the 8 new modules
(62 terms) on 2026-12-31.

| Area | Modules scanned | With `tr.po` | Missing `tr.po` | Translatable terms in missing modules |
|---|---:|---:|---:|---:|
| `addons/` | 240 | 240 | 0 | 0 |
| `oca/` | 109 | 109 | 0 | 0 |
| **Total** | **349** | **349** | **0** | **0** |

Term counts come from the documented source extractor in `tools/i18n_tools.py`
(`_()`/`_lt()` Python literals, `_t()` JavaScript calls, QWeb text and translated
attributes, data/view XML translated attributes and record text, manifest name and
summary, README module description, base-field labels redefined by the module, and
XML constraint messages). It does not need a database; it reproduces the same
msgid set as Odoo 20 `i18n export` minus database-derived labels (model names,
inherited field help) and without duplicates across modules.

Pilots: `web_enterprise` and `mrp_workorder` were the first two `tr.po` files of the
track (23/23 and 317/317 Odoo-exported msgids, 100 %); see [pilot coverage](#pilot-coverage).

## Tiers

**All tiers are done** at `406e09e7`: every module carries a `tr.po` — **T0 18/18**,
**T1 255/255**, **T2 18/18** and **excluded 58/58** in the inventory (349 addons+oca; the
3 upstream modules also ship `tr.po`), with missing 0. T0/T1 were delivered in R2; the
remaining T2 + excluded modules in the R3 final wave; the 8 EE-1 modules (62 terms) were
translated after EE-1 batch 1; the 13 EE-2 modules (426 terms) were translated after EE-2 batch 2.

### T0 — shell, accounting and factory daily use (18 modules incl. pilots, 3,399 source terms)

All translated in the T0-a/b/c waves: `accountant`, `account_reports`,
`account_accountant`, `web_studio` (T0-a); `mrp_plm`, `mrp_mps`, `quality`,
`quality_control`, `quality_mrp`, `stock_barcode`, `stock_barcode_mrp`,
`maintenance_enterprise` (T0-b); `planning`, `planning_field_service`,
`timesheet_grid`, `project_enterprise` (T0-c); plus the two pilots `web_enterprise`
and `mrp_workorder`. 4,066 POT msgids in total (1,506 + 1,342 + 878 across T0-a/b/c,
plus 340 for the two pilots).

### T1 — other user-facing apps and bridges (157 modules / 7,471 source terms — complete)

All 157 T1 modules are translated and merged, in split buckets: A 30, B 31, C 31, D 32,
E 33 modules (waves A2/B3/C2/D2/E2a/E2b). Every bucket was validated with
`tools.i18n_tools validate`, covered 100 % of its Odoo-exported POT msgids and loaded
into a scratch `tr_TR` database; all reviews were 100/100 TRUSTED WITH NOTES and raw
test runs ended 0 failed. The inventory at `017721ea` shows 228 T1 modules with `tr.po`
(157 originally-missing T1 plus modules that already shipped or were reclassified).

### T2 — small bridges, demo-only and developer tools (15 missing modules, 553 terms — translated in R3)

`test_web_gantt` (119), `databases` (119), `pos_settle_due` (77), `web_map` (50),
`web_cohort` (32), `crm_helpdesk` (30), `l10n_tr_nilvera_edispatch_quality` (26),
`test_timer` (25), `web_grid` (24), `timer` (13), `web_mobile` (12),
`product_unspsc` (11), `databases_auth` (8), `pos_hr_mobile` (4),
`l10n_tr_nilvera_einvoice_subscription_sale` (3). Three other T2 modules already ship
`tr.po` (`complete_ai_gateway`, `complete_l10n_tr_rates`, `complete_ocr`). All 18 T2
modules are now translated; R3 covered the 15 missing ones with 100% Odoo-POT coverage.

### Excluded from the initial rollout — translated in R3 (58 modules, 5,422 source terms)

Modules whose English strings were still changing in R1 batches 043/048, plus
`mrp_account_enterprise` (batch 049 changed strings there; translate it only after the
strings freeze):

- `documents*`, `sign`, `hr_recruitment_sign`, `spreadsheet_edition*`,
  `spreadsheet_dashboard_edition`, `spreadsheet_dashboard_documents`,
- `knowledge`, `website_helpdesk*`, `website_knowledge`, `website_helpdesk_slides*`,
- `pos_enterprise*`, `pos_restaurant_preparation_display`, `helpdesk*`,
- `frontdesk`, `whatsapp*`, `marketing_automation`, `social*`, `sale_subscription`,
  `voip`, `mrp_account_enterprise`.

Translating them earlier would have created obsolete msgids while 043/048 (and 049 for
`mrp_account_enterprise`) were still changing English strings. Those batches are merged and
their strings are frozen; R3 translated all 58 modules (5,422 source terms; 100% POT
coverage) in the final wave.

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

## Delivered waves and remaining order

1. **T0-a (shell/accounting):** `accountant`, `account_reports`, `account_accountant`,
   `web_studio` — done (`1221bc1d`, 1,506 msgids).
2. **T0-b (factory):** `mrp_plm`, `mrp_mps`, `quality`, `quality_control`,
   `quality_mrp`, `stock_barcode`, `stock_barcode_mrp`, `maintenance_enterprise` —
   done (`58ccb481`, 1,342 msgids).
3. **T0-c (planning/timesheet/project):** `planning`, `planning_field_service`,
   `timesheet_grid`, `project_enterprise` — done (`196f7ef5`, 878 msgids).
4. **T1:** 157 modules in five buckets (30/31/31/32/33 modules), all done and
   reviewed; see the [delivery history](../delivery-history.md) (R2 section).
5. **R3 final wave — T2 + excluded:** the last 73 modules (T2 15 + excluded 58; 5,975
   source terms) translated in buckets B1/B1b and B2–B8; every Odoo-POT msgid covered 100%;
   all 73 files imported into scratch DB `local_all_r2` and rendered labels spot-checked;
   pushed to `origin/main` with CI run `52764377572` 6/6 green; see the [delivery history](../delivery-history.md) (R3 section).
6. **All 352 repository modules** now carry a `tr.po`; inventory missing 0 (349 addons+oca + 3 upstream).

All translations (T0, T1, T2 and excluded) are AI-authored and need native-speaker/owner spot review.
Every module must pass `python -m tools.i18n_tools validate` and the `coverage` check
against an Odoo 20 POT exported from a scratch DB before it is committed. A known
packaging follow-up (LESSONS L062): stale Odoo 19 sibling `.pot` files in some OCA
modules cause PoFileReader to drop metadata on plain import; the `.po` files themselves
are correct.
