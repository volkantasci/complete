# `complete_l10n_tr_edefter` — Türkiye GİB e-Defter (XBRL-GL)

## Purpose

Generates Turkish Revenue Administration (Gelir İdaresi Başkanlığı — GİB) e-Defter XBRL-GL
monthly packages from Odoo 20 Community posted journal entries, building on
`complete_l10n_tr_books` gapless legal-book numbering and period locks.

## Public Legal and Technical Sources

- **VUK / TTK e-Defter 1 Sıra No'lu Elektronik Defter Genel Tebliği** and subsequent amendments
- **GİB e-Defter Paketi** (`https://edefter.gov.tr/dosyalar/paketler/e-Defter_Paketi.zip`):
  - `xsd/edefter.xsd`, `xsd/edefter_ek.xsd`, `xsd/XAdES.xsd`, `xsd/XAdESv141.xsd`,
    `xsd/xmldsig-core-schema.xsd`, `xsd/xbrl-instance-2003-12-31.xsd`, and the XBRL-GL
    `2006-10-25` taxonomy schemas
  - Schematron rules: `edefter_yevmiye.sch`, `edefter_kebir.sch`, `edefter_berat.sch`,
    `edefter_rapor.sch`
  - Technical guides: Teknik Kılavuz, Yevmiye Defteri Kılavuzu, Büyük Defter Kılavuzu,
    Berat Kılavuzu, Defter Raporu Beratı Kılavuzu

## Scope

All five GİB monthly statutory documents are generated, hashed (canonical SHA-256), packed into
GİB-compliant single-XML `.zip` archives, and validated offline against both `edefter.xsd` and
GİB Schematron business rules:

| Code | Document | Root Element | `entriesType` | `uniqueID` |
|---|---|---|---|---|
| `Y` | Yevmiye Defteri | `edefter:defter` | `journal` | `YEV{YYYYMM}{PART:06d}` |
| `K` | Büyük Defter (Kebir) | `edefter:defter` | `ledger` | `KEB{YYYYMM}{PART:06d}` |
| `YB` | Yevmiye Beratı | `edefter:berat` | `journal` | `YEV{YYYYMM}{PART:06d}` |
| `KB` | Kebir Beratı | `edefter:berat` | `ledger` | `KEB{YYYYMM}{PART:06d}` |
| `DR` | Defter Raporu Beratı | `edefter:defterraporu` | `trialbalance` | `EDR{YYYYMM}{PART:06d}` |

### Key Statutory Rules Implemented

- **Gapless numbering (`complete_l10n_tr_books`):** `entryNumberCounter` and `lineNumber`
  continue without gaps across months of the same fiscal year; locking an e-Defter package
  advances `fiscalyear_lock_date` and freezes stored legal-book entry numbers.
- **Kebir net-balance convention (`edefter_kebir.sch`):** Entries are grouped per
  `(accountMainID, accountSubID)` in lexicographical order; each header reports net balance with
  `totalDebit = 0` or `totalCredit = 0` satisfying `totalDebit - totalCredit == sum(D) - sum(C)`.
- **Berat tax detail (`edefter_berat.sch`):** Standard Turkish Uniform Chart taxpayers emit the
  mandatory 10-line `391 / 191 / 600 / 601 / 602` (`D`/`C`, `period_change`) detail block;
  special taxpayers lacking those accounts can opt into `VERGI_DETAYSIZ`.
- **Taxpayer & branch headers:** 10-digit VKN emits `Kurum Unvanı`; 11-digit TCKN emits
  `Adı Soyadı`; optional 4-digit `Şube No` + `Şube Adı` pair is validated together.
- **External signing boundary:** Unsigned XBRL-GL XMLs carry canonical `<HashValue>` digests
  ready for Mali Mühür / e-İmza (XAdES-BES/T) signing via GİB e-Defter desktop signer or any
  special integrator (Nilvera, QNB, Uyumsoft, İzibiz, etc.).

## Open Questions for Certified Accountant Review

1. **Part splitting threshold (`part_number > 0`):** Confirm whether large high-volume months
   should auto-split by GİB uncompressed XML byte limit (default 100 MB) or by fixed entry count.
2. **Electronic Inventory Ledger (`e-Envanter`, `-E-` / `-EB-`):** Introduced as optional in
   late 2025/2026; confirm whether clients require `envanter.xsd` export in a follow-up slice.
