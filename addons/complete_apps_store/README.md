# Complete Apps Store & Settings Bridge

Automatically installed with the web/base_setup stack (it no longer requires
`web_enterprise`) to keep the Apps catalog and Settings free of Odoo Enterprise
sales surfaces:

- Removes every `to_buy=True` placeholder record (no `Upgrade` card, no pricing
  link, no hidden EE stub left in the database) and keeps the Apps action domain
  filtered. `sale_amazon` has no Complete counterpart, so its EE placeholder is
  removed instead of being advertised; the other 19 EE app names are provided
  by Complete's canonical modules.
- Neutralises EE marketing summaries still shipped by CE manifests: the CE
  `website` app card now reads **Website builder** (and **Web sitesi
  oluşturucu** in Turkish) instead of *Enterprise website builder*.
- Settings `upgrade_boolean` toggles render without purple Enterprise badges and
  never open external vendor upgrade popups. Core Settings toggles map directly
  to their open-source Complete/OCA equivalents:
  `account_budget` -> `complete_account_budget`, `account_extract` ->
  `complete_account_ocr`, `hr_expense_extract` -> `complete_hr_expense_ocr`,
  `hr_recruitment_extract` -> `complete_hr_recruitment_ocr`,
  `currency_rate_live` -> `currency_rate_update`, `sale_commission` ->
  `sale_commission_oca`; `account_batch_payment` is provided natively.

The clean-up runs on install/upgrade, again after **Update Apps List**
(`ir.module.module.update_list()`), and after any language translation reload
(`_update_translations` / non-installed manifest terms), so vendor manifests or
translations cannot re-introduce marketing text later (e.g. the Turkish
"Kurumsal web sitesi oluşturucu" translation of the website summary is also
neutralised).

Note: the standard **Upgrade** action on an installed module card is Odoo's
ordinary module-upgrade button; it is not an Enterprise sales link.