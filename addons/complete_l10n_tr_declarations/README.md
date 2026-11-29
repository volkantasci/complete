# Türkiye - Tax Declarations (e-Beyanname)

Computes Turkish tax declarations from posted accounting entries (`l10n_tr`) and exports
GİB e-Beyanname BDP-compatible ISO-8859-9 XML files validated offline against the official
GİB v134.0 XSD schemas (`EBYN.xsd`, `KDV1_45.xsd`, `KDV2_16.xsd`, `MUHSGK_22.xsd`, `DAMGA_5.xsd`):

- **KDV-1 (`KDV1_45`)**: domestic sales by rate (1%, 10%, 20%), partial withholding sales,
  full exemptions (exports, code 301), prior-period carried-forward VAT (code 101), domestic
  input VAT (code 108) with rate breakdown (`indirilecekKDVODler`), reverse-charge input VAT
  (code 109), payable vs carried-forward VAT, monthly and cumulative YTD deliveries.
- **KDV-2 (`KDV2_16`)**: reverse-charge / withheld purchase VAT (partial and full withholding),
  per-vendor `kesintiler` breakdown with VKN/TCKN, and nil declaration (`<beyanimYok/>`).
- **MUHSGK (`MUHSGK_22`)**: income tax withholding summary (`matrahBildirimleri`) and itemized
  payee declarations (`odemeBildirimleri`) in monthly or quarterly periods, plus nil declaration
  (`beyanimVarYok=2`). Payroll SGK employee schedules will integrate with Phase 7 Payroll.
- **Damga Vergisi (`DAMGA_5`)**: itemized stamp tax papers (`duzenlenenKagitlar`) from
  `l10n_tr` stamp taxes (0.948%, 0.759%, 0.189%).

Form Ba and Form Bs are omitted by design because VUK General Communiqué No. 565 abolished
them from the September 2024 period onward.

See [docs/modules/l10n_tr/complete_l10n_tr_declarations.md](../../docs/modules/l10n_tr/complete_l10n_tr_declarations.md)
for full design notes and open questions for a certified accountant.
