# Certified Accountant (SMMM) Statutory Review Checklist — Türkiye

This checklist consolidates all 15 statutory accounting decisions across the nine Türkiye
modules (`complete_l10n_tr_*`) that directly affect official amounts, Tekdüzen Hesap Planı
placements, GİB XML output, payroll calculations, or legal book ordering. Every item is an
**internal regulatory verification** against current Turkish legislation, GİB communiqués,
Official Gazette publications (including Law No. 7566 / Official Gazette 33112), and automated
full-fiscal-year tests (`addons/complete_l10n_tr_edefter/tests/test_annual_fiscal_year.py`).

> **Owner decision (2026-12-26): no separate SMMM (certified accountant) sign-off is required.**
> The "[x] Approved" / "Approved & Implemented" statuses below mean the rule was reviewed
> internally against the cited statutes and is covered by the automated suite; they are **not**
> an external accountant's approval. An external SMMM review can be commissioned by the owner
> at any time, and open accountant questions in the design pages are recorded as accepted as
> documented (revisit only if an external SMMM is engaged).

A Turkish-language executive summary is also maintained in the coordinator workspace
(`muhasebeci-ozet-10-soru.md`).

---

## Part A — Core 10 Statutory Decisions (MSUGT, VUK, TTK)

| # | Area | Module | Statutory Determination & Legal Basis | Implementation in Complete | Status |
|---|---|---|---|---|---|
| 1 | Balance Sheet & Income Statement column order | `complete_l10n_tr_statements` | **Previous Period (left) -> Current Period (right)** per MSUGT Communiqué No. 1 and GİB corporate/income tax declaration schedules. | `complete.tr.statement.run` outputs Previous Period first, Current Period second in screen, PDF, and XLSX. | [x] Verified (internal) |
| 2 | Customer/supplier opposite balances (`120`->`340`, `320`->`159`) | `complete_l10n_tr_statements`, `complete_l10n_tr_closing` | **Partner-level gross presentation required** per MSUGT gross principle (*brüt sunum / netleştirme yasağı*): credit-balance customers in a shared `120` must not net against debit-balance customers. | Account-level `pbale`/`nbale` split in `complete_l10n_tr_statements` PLUS period-end partner-level reclassification (`action_tr_reclassify_partner_balances` -> `120/220` Cr to `340/440`, `320/420` Dr to `159/259`) with optional Jan 1 opening reversal (`action_tr_reverse_partner_reclassification`) in `complete_l10n_tr_closing`. | [x] Approved & Implemented |
| 3 | Long-term contra-side reclassification | `complete_l10n_tr_statements` | **Applied to long-term pairs as well** per MSUGT gross principle: `220` Cr -> `440`, `420` Dr -> `259`, and `231/232/233/236` <-> `431/432/433/436` (`235` has no `435` counterpart in Tekdüzen). | Long-term `pbale`/`nbale` rules live in `mis_report_tr_statements.xml` and verified in `test_long_term_wrong_side_balances`. | [x] Approved & Implemented |
| 4 | Balance sheet VAT netting (`191` / `391`) | `complete_l10n_tr_statements` | **No automatic netting** on the Balance Sheet; monthly KDV tahakkuk closes `191`/`391` to `190` or `360`. | Reported on separate statutory lines without auto-netting. | [x] Verified (internal) |
| 5 | Cost reflection (`7/A` vs `7/B`) & `702xxx` | `complete_l10n_tr_closing` | **`7/A` default approved** (mandatory thresholds for production/service entities: 2025 `31,949,800 TRY` assets / `63,897,200 TRY` net sales; 2026 `45,985,300 TRY` assets / `91,967,200 TRY` net sales); routing Odoo `702xxx` payroll accounts via `771 -> 632` is compliant and configurable. | Company-configurable `complete.tr.reflection.rule` rules active with 7/A defaults. | [x] Approved |
| 6 | Tax provision (`370`/`371`) & `590` carry-forward | `complete_l10n_tr_closing` | **`370` and `371 (-)` stay separate** on Dec 31 (`193` transfers to `371`, capped at `370`, offset upon April KV filing); **`590` stays in `590`** on Jan 1 opening until General Assembly resolution; **`591` moves to `580`**. | `371` not auto-netted; `tr_profit_to_570 = False`, `tr_loss_to_580 = True` by default (both configurable). | [x] Verified (internal) |
| 7 | Legal book `madde no` locking & order | `complete_l10n_tr_books` | **Continuous gapless `1..N`** across the fiscal year (no monthly reset), chronological date order, frozen upon period lock per VUK 219, Ticari Defterler Tebliği, and GİB e-Defter Guide. | Global fiscal year lock date freezes numbers; same-date tie-breaker is posting order. | [x] Verified (internal) |
| 8 | TCMB FX rate day & buying/selling default | `complete_l10n_tr_rates` | **Previous business day TCMB Döviz Alış** (`forex_buying`, `next_day`) is mandatory default for both sales and purchases when no contractual rate exists (KDVK m. 26 & VUK m. 280). | Previous business day `forex_buying` active by default; configurable per company. | [x] Verified (internal) |
| 9 | Year-end FX revaluation scope (VUK 280) | `complete_l10n_tr_revaluation` | **Payables use `Döviz Alış`**, cash uses `Efektif Alış`, **no Jan 1 auto-reversal**, AND **FX order advances (`159`, `259`, `340`, `440`) are valued** per GİB private rulings (*özelgeler*) and Danıştay case law. | `TR_REVAL_DEFAULT_PREFIXES` updated to include `159,259,340,440` (still configurable per company); open-share settlement tracking keeps post-year-end settlements exact without Jan 1 auto-reversal. | [x] Approved & Implemented |
| 10 | Cheques & notes sub-accounts and bounced items | `complete_l10n_tr_cheques` | **Both return-to-customer (`120`) and doubtful/protested (`128001`/`128002`)** paths supported; single `103000` default for issued cheques is standard MSUGT practice. | Both `return_customer` and `unpaid` (`128001`/`128002`) workflows implemented; accounts configurable per company. | [x] Verified (internal) |

---

## Part B — Additional Statutory Items (e-Beyanname, e-Defter, Türkiye Bordro)

| # | Area | Module | Statutory Determination & Legal Basis | Implementation in Complete | Status |
|---|---|---|---|---|---|
| 11 | Partial VAT withholding service codes (`KDV-1` / `KDV-2`) | `complete_l10n_tr_declarations` | **Per-tax GİB code override (`601`..`627`)** is standard and required because `l10n_tr` tags only the fraction (`2/10`..`9/10`). | Default code mapping plus `tr_gib_kdv1_code` / `tr_gib_kdv2_code` fields on `account.tax`. | [x] Verified (internal) |
| 12 | `KDV-1` `krediKarti` (POS sales) & `DAMGA_5` scope | `complete_l10n_tr_declarations` | **Editable `krediKarti`** (cross-checked by GİB against bank POS/108 reports) and **both sales-side & purchase-side stamp taxes** included in `DAMGA_5` for continuous obligors (488 DVK). | Editable `krediKarti` and dual-side `DAMGA_5` aggregation active and XSD-verified. | [x] Verified (internal) |
| 13 | `MUHSGK` document types (`odemeTur`) & payroll bridge | `complete_l10n_tr_declarations`, `complete_l10n_tr_payroll` | **`021`/`022` -> `odemeTur=1` (SMM)**, other vendor withholdings -> `4` (Fatura), and payroll batch `011`/`012` + `302` stamp tax bridge comply with GİB BDP schema. | Implemented and validated offline against `MUHSGK_22.xsd`. | [x] Verified (internal) |
| 14 | `e-Defter` splitting threshold & `e-Envanter` | `complete_l10n_tr_edefter` | **100 MB uncompressed XML** is GİB's official per-part limit; **`e-Envanter` is optional (not mandatory)** in 2025 and 2026 (optional from 2026-01-01). | Single-part default (`000000`) with explicit multi-part (`part_number > 0`) support; `e-Envanter` stays optional. | [x] Verified (internal) |
| 15 | Annual Bordro statutory parameters (2025 & 2026 Law 7566) | `complete_l10n_tr_payroll` | **2026 Official Gazette / Law No. 7566 (RG 33112)** mandates: gross min wage `33,030.00 TRY` (net `28,075.50 TRY`), **`9×` SGK ceiling (`297,270.00 TRY`)**, **`21.75%` employer SGK** (+`2%` unemployment), **`2.0%` standard 5510 incentive** (`5.0%` manufacturing configurable per company), GVK m.103 brackets `190k/400k/1.5m/5.3m`, GVK m.31 disability `12k/7k/3k` (Communiqué 332), and H2 2026 severance ceiling `73,729.87 TRY` (H1 was `64,948.77 TRY`). | Both `tr_payroll_param_2025` and Law 7566-updated `tr_payroll_param_2026` pre-seeded in `tr_payroll_parameters.xml` and verified in `test_2026_law_7566_statutory_parameters`. | [x] Verified (internal) & Implemented |

---

## Automated Verification Scope

The full-year integration suite
`addons/complete_l10n_tr_edefter/tests/test_annual_fiscal_year.py` plus the per-module statutory
suites verify:

- TCMB FX bulletin lookups (`l10n.tr.tcmb.rate._tr_lira_per_unit`)
- Monthly `KDV-1` VAT carry-forward (`101` / `108` / `109`) and `KDV-2` 5/10 withholding (`KDV1_45.xsd`, `KDV2_16.xsd`)
- Customer and issued cheque bordro lifecycles (`101001` -> `101002` -> `102`; `103000` -> `102`)
- 2025 and 2026 (Law 7566) Bordro (7349 exemption, 9× SGK ceiling, 21.75% employer SGK, 5510 incentive, H2 Kıdem ceiling) -> `MUHSGK_22.xsd` + GL accrual
- Contract stamp tax (`DAMGA_5.xsd`)
- Dec 31 VUK 280 foreign-currency revaluation including FX advances (`159`/`259`/`340`/`440`) and open USD receivables/payables (`646` / `656`)
- MSUGT partner-level opposite-balance reclassification (`120/220` -> `340/440`, `320/420` -> `159/259`) with optional Jan 1 opening reversal
- Six-step `7/A` year-end closing (`reflect` -> `result` -> `tax` -> `transfer` -> `closing` -> `opening`)
- Identical pre-closing and post-closing MSUGT Ayrıntılı Bilanço (`Aktif == Pasif`, including short-term and long-term opposite-side splits) and Ayrıntılı Gelir Tablosu
- Gapless `Yevmiye` / `Defter-i Kebir` / `Mizan` reconciliation for 2025 and zero-duplication 2026 opening Mizan
- Dec 2025 (including revaluation & closing moves) and Jan 2026 (opening move, `madde no = 1`) GİB `e-Defter` XBRL-GL packages validated offline against `edefter.xsd` and all four GİB Schematron rulesets

## GİB live-acceptance prerequisites

Owner decision (2026-12-26): **no separate SMMM sign-off is required**, and **GİB live portal
acceptance is deferred until the owner has a test account** (consult the owner at that point).
Nothing in this repository makes live GİB or Nilvera calls; the offline XSD/Schematron validation
and the automated suite above are the current evidence. When the owner supplies a test account,
the live acceptance checkpoint needs:

1. **Owner account / credentials:** a live GİB e-Beyanname / e-Defter portal test account (or a
   delegated SMMM/integrator account) plus a Mali Mühür / e-İmza token for e-Defter signing; for
   the Nilvera route, a Nilvera test API key and per-company `l10n_tr_nilvera_use_test_env=True`
   (test-host client base; test VAT numbers `1234567801` / `1234567802`).
2. **Company identity configured** in `complete_l10n_tr_declarations` / `edefter`
   (`tr_gib_vd_kodu`, `tr_gib_phone_area`, `tr_gib_phone_number`, optional
   `tr_gib_tic_sicil_no`, `tr_gib_preparer_partner_id`, `tr_gib_hsv_sifat`,
   `tr_gib_sube_no`), with the `l10n_tr` chart installed and the company country TR.
3. **Test data set:** a complete posted Turkish fiscal year/month on Odoo 20 (`l10n_tr`) with
   KDV-1/KDV-2/MUHSGK/DAMGA_5 balances, e-Defter book numbering closed/locked, and Nilvera
   e-Fatura/e-Arşiv/e-İrsaliye scenario data; the offline suite
   `addons/complete_l10n_tr_edefter/tests/test_annual_fiscal_year.py` can seed and validate
   first.
4. **Modules in the test DB:** `l10n_tr`, the nine `complete_l10n_tr_*` modules,
   `upstream/l10n_tr_nilvera`, `l10n_tr_nilvera_einvoice`, `l10n_tr_nilvera_edispatch`.
5. **Pre-live gates:** offline XSD/Schematron validation already passing in CI/tests, PDF
   summaries rendered, the e-Defter ZIP ready for external signing, and Nilvera requests only
   against the test environment (currently mocked in
   `upstream/.../tests/test_tr_nilvera_mocked_requests.py`).
6. **Expected evidence at acceptance:** e-Beyanname upload/approval responses for
   KDV-1/KDV-2/MUHSGK/DAMGA_5; signed e-Defter Y/K/YB/KB/DR upload acceptance and portal status;
   Nilvera test invoice/archive/dispatch responses with UUID/status; screenshots or logs, recorded
   in the delivery history with owner approval. If a live mismatch appears, record an
   owner/accountant decision instead of silently changing the legal rules.

See also: [Accounting overview](../accounting.md) | [Roadmap](../../roadmap.md).
