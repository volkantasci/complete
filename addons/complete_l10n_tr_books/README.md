# complete_l10n_tr_books

The legal books of Türkiye under the Tax Procedure Law (VUK): the journal (Yevmiye Defteri) with
consecutive entry numbers (madde no) per fiscal year and page totals carried forward (nakli
yekün), the general ledger (Defter-i Kebir) referring to those numbers, and the trial balance
(Mizan) with total debit, total credit, debit balance and credit balance at the three-digit level
and in detail. On screen, in PDF and in Excel.

Menu: Invoicing > Reporting > Turkish Legal Books. The entry number also shows on a posted journal
entry of a Turkish company.

The numbers are computed in the order of date and then of posting until the period is locked
(global or hard lock date); they are then stored on the entries and never change. An entry may
not be posted, reset or redated into a stored period. The design is in
[docs/modules/l10n_tr/complete_l10n_tr_books.md](../../docs/modules/l10n_tr/complete_l10n_tr_books.md).

Builds on `l10n_tr`, `account_fiscal_year` (fiscal years), `account_financial_report` (its
abstract wizard, paper format and report layout) and `report_xlsx`.

## Tests

```
make test MODULES=complete_l10n_tr_books
```

In a guarded session use the podman command in
[docs/isolation.md](../../docs/isolation.md#containers) instead of `make test`. The screenshots
test (`complete_l10n_tr_books_screens`, with `TR1_SCREENS=1`) is described in
`tests/test_screens.py`.
