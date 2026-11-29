# `complete_l10n_tr_declarations` — Türkiye Tax Declarations (e-Beyanname)

## Scope and Statutory Basis

This module generates Turkish tax declaration summaries, printable PDF reports, and
GİB e-Beyanname BDP-compatible ISO-8859-9 XML files directly from posted Odoo 20
`l10n_tr` journal entries, validated offline against the official GİB XSD schemas
(*e-Beyanname Uygulama Hazırlama Kılavuzu*, version 134.0, 2026-11-01):

| Declaration | Schema (`kodVer`) | Statutory Basis | Supported Period |
|---|---|---|---|
| **KDV-1** | `KDV1_45` (`KDV1_45.xsd`) | 3065 sayılı KDVK & KDV Genel Uygulama Tebliği | Monthly (`aylik`) |
| **KDV-2** | `KDV2_16` (`KDV2_16.xsd`) | 3065 sayılı KDVK m. 9 (Sorumlu Sıfatıyla KDV) | Monthly (`aylik`) |
| **MUHSGK** | `MUHSGK_22` (`MUHSGK_22.xsd`) | 193 sayılı GVK m. 94, 5520 sayılı KVK m. 15/30 | Monthly (`aylik`) or Quarterly (`3aylik`) |
| **Damga Vergisi** | `DAMGA_5` (`DAMGA_5.xsd`) | 488 sayılı Damga Vergisi Kanunu | Monthly (`aylik`) |

**Form Ba and Form Bs** are intentionally excluded because VUK General Communiqué No. 565
(Official Gazette 2024-09-25) abolished Ba/Bs filings starting with the September 2024
period.

## Data Sources and Mapping

- **Tax office code (`vdKodu`)**: derived from the company's `l10n_tr_tax_office_id`
  (handling both 3-digit `code` + 2-digit `state_code` → `0{state}{code:03d}` and
  5-digit `code` → `0{code}`), with an optional 6-digit override in Accounting Settings.
- **KDV-1**:
  - Sales by rate (`SAL_BASE_{1,10,20}` / `SAL_TAX_{1,10,20}`) map to
    `tevkifatUygulanmayanlar` (code `1100`), net of partial withholding sales
    (`SAL_20_BASE_*` / `SAL_20_TAX_*` → `kismiTevkifatUygulananlar`).
  - Zero-rated exports (`SAL_BASE_0`) map to `tamIstisnalar` (code `301`).
  - Input VAT deductions split cleanly into code `101` (prior-period carried-forward VAT,
    loaded from the previous confirmed KDV-1 or account `190*` balance), code `108`
    (domestic purchase VAT with rate breakdown in `indirilecekKDVODler`), and code `109`
    (withheld/reverse-charge purchase VAT declared on KDV-2), avoiding double-counting.
- **KDV-2**:
  - Purchase VAT withholding tags (`PUR_20_BASE_*` / `PUR_20_TAX_*`) populate partial
    (`tevkifatUygulananlar`) and full (`10/10` → `tevkifatUygulanmayanlar`) sections plus
    per-vendor `kesintiler` with partner VKN/TCKN. Empty periods generate `<beyanimYok/>`.
- **MUHSGK (Withholding)**:
  - Purchase income withholding taxes (`tr_pr_wh_20` or any tax with `tr_gib_muhsgk_code`)
    populate `matrahBildirimleri` (grouped by `turKodu`, default `022`) and itemized
    `odemeBildirimleri`. Empty periods set `beyanimVarYok=2`.
  - Payroll employee schedules (`calisanIsciler`, `sgkBildirgeleri`) are out of scope until
    the Türkiye payroll module lands in Phase 7.
- **Damga Vergisi**:
  - Stamp taxes (`1_T`..`6_T` or `tr_gib_damga_code`) populate `duzenlenenKagitlar` with
    codes `101` (0.948% contracts), `102` (0.759% commitments), and `104` (0.189% leases).

## Guards and Verification

- Every XML export is validated offline against the bundled `EBYN.xsd` + declaration XSD
  via `lxml.etree.XMLSchema`. Confirmation is blocked if XSD validation fails or if another
  confirmed declaration already exists for the same company and period.
- Confirmed declarations and their lines cannot be modified or deleted by regular users;
  resetting to draft requires `account.group_account_manager`.

## Open Questions for a Certified Accountant

1. For partial VAT withholding sales where CE `l10n_tr` only tags the fraction (`2/10`..`9/10`)
   without distinguishing the exact service code (`601`..`627`), is configuring `tr_gib_kdv1_code`
   and `tr_gib_kdv2_code` per custom tax sufficient alongside our default mapping?
2. Should KDV-1 `krediKarti` (POS/credit card collections) remain an editable input or be
   auto-derived from a designated POS clearing journal/account (`108*`)?
3. For MUHSGK `odemeBildirimleri`, should vendor bills default to `odemeTur=1` (S.M. Makbuz)
   for codes `021`/`022` and `4` (Fatura) for others, or require explicit document-type tagging?
4. In `complete_l10n_tr_declarations`, are sales-side and purchase-side stamp taxes both
   included in `DAMGA_5` (when the company is the continuous stamp tax obligor — Sürekli
   Damga Vergisi Mükellefiyeti), or should a company setting filter by tax scope?
