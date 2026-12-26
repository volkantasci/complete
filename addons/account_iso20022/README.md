# SEPA Credit Transfer / ISO20022 (`account_iso20022`)

Clean-room ISO 20022 (`pain.001.001.09` and `pain.001.001.03`) and SEPA Credit Transfer outbound batch payment engine for Complete Accounting.

- **Dependencies:** `account_batch_payment`
- **Auto-Install:** No (`application: False`)
- **License:** AGPL-3

## Capabilities

- Registers five outbound bank payment methods: **SEPA Credit Transfer** (`sepa_ct`), generic **ISO20022** (`iso20022`), **Swedish ISO20022** (`iso20022_se`), **Swiss ISO20022** (`iso20022_ch`), and **U.S. ISO20022** (`iso20022_us`) with automatic currency-aware method assignment.
- Generates authentic UTF-8 ISO 20022 XML files (`SCT-<CODE>-*.xml` / `PAIN-<CODE>-*.xml`) validated offline against the bundled official ISO 20022 `pain.001.001.09.xsd` and `pain.001.001.03.xsd` schemas, supporting `PmtInf` grouping, UUID4 `UETR`, and EPC Latin sanitization.
- SEPA Credit Transfer with pain version 09 keeps its dedicated structured postal elements (`StrtNm`, `BldgNb`, `PstCd`, `TwnNm`, `Ctry` with `XI -> GB`). Every other variant, including pain version 03 SEPA files, uses the shared generic address builder that emits `PstCd` (when a postal code exists), `TwnNm`, `Ctry` and one `AdrLine` joining street and second street line; source lengths are capped before EPC sanitisation so transliterated text can exceed those caps.
- For Swedish ISO 20022 (`iso20022_se`), only addresses with both country and city qualify for creditor or debtor postal blocks; an employee address still wins when it qualifies. When no address qualifies for a party, its postal address block is omitted and payment file generation still succeeds, and a Swedish party with no country configured raises the missing-country validation error instead of being skipped.
- Supports structured creditor references (Belgian `SCOR`/`BBA`, Swiss 27-character zero-padded `QRR`, ISO 11649 `RF` `SCOR`/`ISO`, and Nordic `SCOR`), Belgian third-party beneficiary substitution, and regional profiles (German `NOTPROVIDED`, Austrian issuer omission, Swiss debtor ID strip, Swedish `BANK`/`CUST`, and U.S. `CCD` / `CHID` / `USABA` / character stripping).
- Enforces batch validation guards (journal debtor IBAN, creditor IBAN, 8/11-character BIC check, EUR currency for SEPA, single-payment amount caps, uniform XML version/method line) and surfaces a live missing-address creditor warning banner with direct drill-down.

## Screenshots

![Accounting Settings ISO 20022 company identification](../../docs/assets/account_iso20022/01-iso20022-settings.png)

![Bank Journal Outgoing Payments and Credit Transfer settings](../../docs/assets/account_iso20022/02-iso20022-journal-outgoing.png)

![Outbound ISO 20022 Payment form](../../docs/assets/account_iso20022/03-iso20022-payment-form.png)

![Draft SEPA Batch Payment with missing creditor address banner](../../docs/assets/account_iso20022/04-iso20022-batch-draft-warning.png)

![Sent SEPA Batch Payment with attached pain.001 XML](../../docs/assets/account_iso20022/05-iso20022-batch-sent-xml.png)

![Partner Bank Account with Belgian Third-Party Beneficiary](../../docs/assets/account_iso20022/06-iso20022-partner-bank-third-party.png)

![Vendor Batch Payments list](../../docs/assets/account_iso20022/07-iso20022-vendor-batches-list.png)

![Sent SEPA Batch Payment in Dark Mode](../../docs/assets/account_iso20022/24-dark-iso20022-batch-sent.png)

![Sent SEPA Batch Payment on Mobile](../../docs/assets/account_iso20022/27-mobile-iso20022-batch.png)
