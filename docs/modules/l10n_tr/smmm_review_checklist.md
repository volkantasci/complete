# Certified Accountant (SMMM) Statutory Review Checklist — Türkiye

This checklist consolidates the statutory accounting decisions across all nine Türkiye
modules (`complete_l10n_tr_*`) that directly affect official amounts, Tekdüzen Hesap Planı
placements, GİB XML output, or legal book ordering. Each item states the current default
implemented and verified by our automated full-fiscal-year integration test
(`addons/complete_l10n_tr_edefter/tests/test_annual_fiscal_year.py`).

A Turkish-language 10-question executive summary for rapid SMMM sign-off is also maintained
in the coordinator workspace (`muhasebeci-ozet-10-soru.md`).

---

## Part A — Core 10 Statutory Decisions (MSUGT, VUK, TTK)

| # | Area | Module | Question for Certified Accountant (SMMM) | Current Default in Complete | Sign-off (`Yes` / `Change`) |
|---|---|---|---|---|---|
| 1 | Balance Sheet & Income Statement column order | `complete_l10n_tr_statements` | Should comparative columns on Ayrıntılı Bilanço and Ayrıntılı Gelir Tablosu appear as **Previous Period** followed by **Current Period**? | Previous Period -> Current Period (`complete.tr.statement.run`). | [ ] Pending |
| 2 | Customer credit balances (`120` -> `340`) | `complete_l10n_tr_statements` | When a shared `120 Alıcılar` account has an individual customer in credit balance while the account total is debit, should it reclassify **per partner** to `340 Alınan Sipariş Avansları`? | Reclassification evaluates account total balance, not partner-level split. | [ ] Pending |
| 3 | Long-term contra-side reclassification | `complete_l10n_tr_statements` | Should opposite-side reclassification applied to short-term pairs (`120/340`, `320/159`, `131–136/331–336`, `102/300`) also apply to long-term pairs (`220/420`, `231–236/431–436`)? | Applied to short-term pairs only. | [ ] Pending |
| 4 | Balance sheet VAT netting (`191` / `391`) | `complete_l10n_tr_statements` | Should `191 İndirilecek KDV` and `391 Hesaplanan KDV` remain on separate statutory lines or be netted on interim balance sheets prior to monthly KDV tahakkuk? | Reported separately (not netted automatically). | [ ] Pending |
| 5 | Cost reflection (`7/A` vs `7/B`) and Odoo `702xxx` payroll accounts | `complete_l10n_tr_closing` | Are the default `7/A` mappings (`71–73 -> 151`, `74 -> 622`, `75 -> 630`, `76 -> 631`, `77 -> 632`, `78 -> 660`) and mapping `l10n_tr` `702000–702500` via `771 -> 632` acceptable? Do any clients require `7/B`? | `7/A` rules active and company-configurable (`complete.tr.reflection.rule`). | [ ] Pending |
| 6 | Tax provision netting (`370/371`) and `590` carry-forward | `complete_l10n_tr_closing` | During step 3 (`691` Dr / `370` Cr), should `371 Peşin Ödenen Vergiler` stay separate until filing? And on Jan 1 opening, should net profit remain in `590` until General Assembly (with `570` transfer optional)? | `371` not auto-netted; `590` stays in `590` by default (`tr_profit_to_570 = False`); `591` moves to `580` (`tr_loss_to_580 = True`). | [ ] Pending |
| 7 | Legal book `madde no` locking rule | `complete_l10n_tr_books` | Should Yevmiye entry numbers (`madde no`) freeze when the **global fiscal year lock date** advances, with same-date entries ordered by posting sequence? | Global lock date freezes numbers; same-date tie-breaker is posting order. | [ ] Pending |
| 8 | TCMB FX rate day & buying/selling default | `complete_l10n_tr_rates` | Should **previous business day TCMB Döviz Alış** (`forex_buying`, `next_day`) remain the default for both sales and purchase documents (or should purchases default to Döviz Satış)? | Previous business day `forex_buying`; configurable per company. | [ ] Pending |
| 9 | Year-end FX revaluation scope (VUK 280) | `complete_l10n_tr_revaluation` | On Dec 31 valuation using the Dec 31 bulletin: should payables also use `Döviz Alış` (cash uses `Efektif Alış`), advances (`159`, `340`) stay excluded, and Jan 1 auto-reversal remain disabled? | Payables use `Döviz Alış`, cash uses `Efektif Alış`, `159`/`340` excluded, auto-reversal off; prefixes configurable. | [ ] Pending |
| 10 | Cheques & notes sub-accounts and bounced instruments | `complete_l10n_tr_cheques` | Should bounced cheques / protested notes move directly to `128001` / `128002`, and issued cheques track under a single `103000` (rather than per-bank sub-accounts)? | Direct to `128001`/`128002`; single `103000` default (configurable per company). | [ ] Pending |

---

## Part B — Additional Statutory Items (e-Beyanname, e-Defter, Türkiye Bordro)

These five items cover the TR3 (`complete_l10n_tr_declarations`), TR4
(`complete_l10n_tr_edefter`), and Phase 7 (`complete_l10n_tr_payroll`) modules delivered
after the initial 10-question summary:

| # | Area | Module | Question for Certified Accountant (SMMM) | Current Default in Complete | Sign-off (`Yes` / `Change`) |
|---|---|---|---|---|---|
| 11 | Partial VAT withholding service codes (`KDV-1` / `KDV-2`) | `complete_l10n_tr_declarations` | Because Odoo CE `l10n_tr` tags only the withholding fraction (`2/10`..`9/10`), is configuring `tr_gib_kdv1_code` / `tr_gib_kdv2_code` (`601`..`627`) per tax record sufficient? | Default code mapping plus per-tax override fields on `account.tax`. | [ ] Pending |
| 12 | `KDV-1` `krediKarti` (POS sales) and `DAMGA_5` tax scope | `complete_l10n_tr_declarations` | Should `krediKarti` remain an editable declaration field (vs auto-derived from `108*`), and should `DAMGA_5` include both sales-side and purchase-side stamp taxes? | `krediKarti` is editable; both sales and purchase stamp taxes included in `DAMGA_5`. | [ ] Pending |
| 13 | `MUHSGK` document types (`odemeTur`) and payroll bridge | `complete_l10n_tr_declarations`, `complete_l10n_tr_payroll` | Is defaulting vendor `021`/`022` lines to `odemeTur=1` (S.M. Makbuzu) and other vendor withholdings to `4` (Fatura), combined with the payroll batch `011`/`012` bridge (`action_populate_muhsgk_declaration`), sufficient for GİB BDP import? | Implemented and validated offline against `MUHSGK_22.xsd`. | [ ] Pending |
| 14 | `e-Defter` splitting threshold & `e-Envanter` | `complete_l10n_tr_edefter` | For high-volume months, should multi-part splitting (`part_number > 0`) trigger on the 100 MB GİB XML size cap or fixed entry count? Do clients require optional `e-Envanter` (`envanter.xsd`)? | Single-part default (`000000`) with explicit `part_number` support; `e-Envanter` deferred pending demand. | [ ] Pending |
| 15 | Annual Bordro statutory parameters & GL payroll accounts | `complete_l10n_tr_payroll` | Confirm yearly parameter updates (minimum wage, SGK floor/ceiling, 193 GVK progressive brackets, Kıdem ceiling, 5510 4-point manufacturing vs 2-point service incentive) and target Tekdüzen accounts (`770`/`720`/`730` vs `335`/`360`/`361`). | 2025 statutory table seeded (`complete.tr.payroll.parameter`); configurable per year without code changes. | [ ] Pending |

---

## Automated Verification Scope

The full-year integration suite
`addons/complete_l10n_tr_edefter/tests/test_annual_fiscal_year.py` executes a 12-month
Turkish joint-stock company (`Anadolu Makine ve Yazilim A.S.`) across all nine modules in
a single database transaction and verifies:

- TCMB FX bulletin lookups (`l10n.tr.tcmb.rate._tr_lira_per_unit`)
- Monthly `KDV-1` VAT carry-forward (`101` / `108` / `109`) and `KDV-2` 5/10 withholding (`KDV1_45.xsd`, `KDV2_16.xsd`)
- Customer and issued cheque bordro lifecycles (`101001` -> `101002` -> `102`; `103000` -> `102`)
- May 2025 minimum-wage + standard-wage Bordro (7349 exemption, 5510 incentive) -> `MUHSGK_22.xsd` + GL accrual
- Contract stamp tax (`DAMGA_5.xsd`)
- Dec 31 VUK 280 foreign-currency revaluation of open USD receivables/payables (`646` / `656`)
- Six-step `7/A` year-end closing (`reflect` -> `result` -> `tax` -> `transfer` -> `closing` -> `opening`)
- Identical pre-closing and post-closing MSUGT Ayrıntılı Bilanço (`Aktif == Pasif`) and Ayrıntılı Gelir Tablosu
- Gapless `Yevmiye` / `Defter-i Kebir` / `Mizan` reconciliation for 2025 and zero-duplication 2026 opening Mizan
- Dec 2025 (including revaluation & closing moves) and Jan 2026 (opening move, `madde no = 1`) GİB `e-Defter` XBRL-GL packages validated offline against `edefter.xsd` and all four GİB Schematron rulesets

See also: [Accounting overview](../accounting.md) | [Roadmap](../../roadmap.md).
