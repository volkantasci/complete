# complete_l10n_tr_statements

Detailed balance sheet and income statement of Türkiye (MSUGT) on MIS Builder.

## Scope

The detailed balance sheet (Ayrıntılı Bilanço) and the detailed income statement (Ayrıntılı Gelir
Tablosu) in the order, headings and numbering of the MSUGT, computed from the uniform chart by
account code prefix, as two MIS Builder report templates. Invoicing > Reporting > Financial
Statements (Türkiye) opens a dialog (end date, company, posted or all entries) that shows the
statement on the screen, as PDF or as a spreadsheet, with the previous and the current period
side by side. Design: [docs/modules/l10n_tr/complete_l10n_tr_statements.md](../../docs/modules/l10n_tr/complete_l10n_tr_statements.md).

The report data `data/mis_report_tr_statements.xml` is written from the line tables of the
MSUGT formats; edit the lines there and keep `i18n/tr.po` in step.

## Tests

```
make test MODULES=complete_l10n_tr_statements
```

In a guarded session use the podman command in
[docs/isolation.md](../../docs/isolation.md#containers) instead of `make test`. The screenshots
test runs only with `TR1_SCREENS=1` and the tag `complete_l10n_tr_statements_screens`.
Install `account_fiscal_year_closing` too for the full run: the test that the closing entry
(kapanış kaydı) is left out of the balance sheet of its date needs its closing types and is
skipped without it:

```
odoo -d <db> -i l10n_tr,account_fiscal_year_closing,complete_l10n_tr_statements \
    --test-tags /complete_l10n_tr_statements --stop-after-init --without-demo=all
```
