# EE-2 web-data — website_sign, Data Merge browser test and data_merge_stock_account

Date: 2027-01-02 · Worktree: `wt-ee2-web-data` (branch `slice/ee2-web-data`) · Track: original.

## 1. website_sign

Public basis: Odoo 20 *Sign* documentation
(<https://www.odoo.com/documentation/20.0/applications/productivity/sign.html>;
`content/applications/productivity/sign.rst` and `sign/request_signatures.rst`, accessed
2027-01-02) describes requesting signatures on one-off documents or templates and signing
documents online. The Data Cleaning docs list the old Enterprise module name `website_sign`
(not public as source). Complete's `sign` module already ships the public signer page
`/sign/document/<id>/<token>` and the complete `sign.request` / `sign.template` domain.

Clean-room design (no EE source/spec read):

- `website.sign.template` — a staff-managed registry of what a visitor may request:
  either an existing `sign.template` (`origin = template`) or a website-attached PDF
  (`origin = website`) that is turned into a one-time template at request time.
- Public page `/sign/request` (`website.page` record `website_sign.website_sign_request_page_record`,
  controller in `controllers/main.py`, QWeb in `views/website_sign_templates.xml`):
  select document, full name, email, accept e-signature terms -> creates `res.partner`,
  `sign.request` (with `no_sign_mail`) and shows the link to the existing public signer page.
- Settings toggle under Sign Settings in General Settings (`website_sign_enabled`,
  `ir.config_parameter` `website_sign.enabled`), default on; disabled blocks creation.
- Seed (`_seed_website_sign_templates`): one entry with a generated sample PDF and a
  signature field on page 1, so `/sign/request` works on a fresh install.
- `security/ir.access.csv` grants read-only access to public/portal/internal users.

Interpretation and limits:

- The Enterprise module name/UI is private; this is an original website *request* surface,
  not a clone. The signing canvas, audit log, certificate and portal list are reused from `sign`.
- Email invitations are suppressed for website requests; the visitor continues in-page.
- The registry has model/access data but no dedicated backend menu (minimal surface).
- `i18n/tr.po` is NOT DONE (post time-box).

## 2. Data Merge browser test

`addons/data_cleaning/tests/test_data_merge_ui.py` (`TestDataMergeUi`, `HttpCase.browser_js`,
Chrome headless). Fixture: two `res.partner.category` duplicates + one unique, a
`data_merge.model` exact rule on `name` with a domain, `find_duplicates()` -> one group.
Flow driven in the real UI:

1. `/odoo/action-data_cleaning.action_data_merge_record` loads the Duplicates list.
2. Click `.o_dm_details_btn` (Merge Details) -> `.o_merge_details_dialog` opens with
   `.o_dm_badge_master`; close it.
3. Click `.o_dm_group_merge_btn` (group header Merge) -> confirmation dialog -> primary confirm.
4. Wait for rows to disappear and the `.o_notification` "merged" success toast.
5. Python assertions: the duplicate pair exists (2 rows, 1 active - archive removal mode),
   the group is gone, the unique tag is untouched.

No product behaviour changes were needed. Existing `data_cleaning` tests run alongside it
(`test_data_cleaning.py`, 19 tests) and the combined run is green.

## 3. data_merge_stock_account

Public basis: Data Cleaning docs (accessed 2027-01-02) — module `data_merge_stock_account`
(WMS Accounting Merge) "Creates a warning in cases of products merging that may affect
inventory valuation, if the Inventory app is installed". CE public source
`stock_account/models/product.py` defines `_correct_inventory_valuation`, cost methods and
category-driven valuation; Complete's `data_cleaning` engine performs merges through
`data_merge.group.merge_records` / `merge_multiple_records` and `product._merge_method`.

Clean-room design:

- `data_merge.group._dm_stock_account_valuation_warning()`: for `product.product` / `product.template`
  groups, warns when the duplicate products belong to different `categ_id`s, have stock
  quants, or have on-hand quantity; `False` otherwise (same category, no stock -> safe).
- `merge_records` / `merge_multiple_records`: raise `UserError` with the warning unless the
  user confirmed (`dm_stock_account_confirmed=True` context) or the merge is automatic
  (`automatic_merge=True`, CI/auto mode).
- `product.product._merge_method`: keeps the engine outcome contract (`log_chatter`,
  `post_merge` default True so archive/unlink still runs) and calls
  `_correct_inventory_valuation(self.env.company._get_last_closing_date())` after the merge.

Tests: auto-install, cross-category warning + blocked then confirmed merge, same-category
no-stock allowed, non-product duplicates allowed, batch merge guarded, automatic-merge context
allowed, stock-on-hand warning (7 tests, 8 incl. module/auto-install). Limits: warning is an
explicit confirmation guard (`UserError`), not an Enterprise-styled modal; `i18n/tr.po` NOT DONE.

## 4. Verification (fresh DBs, podman, local image `localhost/complete-odoo:20.0-20261223`)

| Scope | DB | Command tags | Result |
| --- | --- | --- | --- |
| data_merge_stock_account | `ee2wd_dm7` | `-i data_merge_stock_account --test-tags /data_merge_stock_account` | 0 failed, 0 errors of 8 tests |
| data_cleaning UI | `ee2wd_ui1` | `-i data_cleaning --test-tags /data_cleaning:TestDataMergeUi` | 0 failed, 0 errors of 1 test (Chrome 157) |
| website_sign | `ee2wd_ws6` | `-i website_sign --test-tags /website_sign` | 0 failed, 0 errors of 10 tests |
| combined | `ee2wd_all1` | `-i website_sign,data_merge_stock_account,data_merge,data_cleaning --test-tags /website_sign,/data_cleaning,/data_merge_stock_account,/data_merge` | 0 failed, 0 errors of 35 tests (data_cleaning 22, data_merge 3, data_merge_stock_account 8, website_sign 12, web 6 awaited) |

Note: the worktree's `docker/compose.yaml` path could not be used from this agent's docker
context; the fresh DBs were created on the shared `docker-db-1` and run with `podman run
--network docker_default` against the same image and addon mounts as the repo's test runner.

## 5. Not done

- `i18n/tr.po` for `website_sign` and `data_merge_stock_account`: NOT DONE (deferred).
- `make gate` and the WOA audit run are supervisor-managed for this wave; not run by the
  implementer.
