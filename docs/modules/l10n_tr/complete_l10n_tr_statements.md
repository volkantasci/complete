# complete_l10n_tr_statements: the financial statements of Türkiye

The detailed balance sheet (Ayrıntılı Bilanço) and the detailed income statement (Ayrıntılı Gelir
Tablosu) of the Muhasebe Sistemi Uygulama Genel Tebliği (MSUGT), computed from the uniform chart
(Tekdüzen Hesap Planı) by account code. Built as two report templates (`mis.report`) of the
ported OCA module `mis_builder`; depends on `l10n_tr` and `mis_builder`.

## What the regulation asks

- **Bilanço**: AKTİF with I. Dönen Varlıklar and II. Duran Varlıklar, PASİF with III. Kısa Vadeli
  Yabancı Kaynaklar, IV. Uzun Vadeli Yabancı Kaynaklar and V. Öz Kaynaklar; under each class the
  lettered groups (A. Hazır Değerler ...) and the numbered lines, one per ledger account
  (1. Kasa = 100 ...). Contra accounts, marked (-), are deducted inside their group.
- **Gelir Tablosu**: A. Brüt Satışlar to K. Dönem Kârı Vergi ve Diğer Yasal Yükümlülük
  Karşılıkları, with the subtotals Net Satışlar, Brüt Satış Kârı veya Zararı, Faaliyet Kârı veya
  Zararı, Olağan Kâr veya Zarar, Dönem Kârı veya Zararı and Dönem Net Kârı veya Zararı.
- Two columns, the previous period (Önceki Dönem) and the current period (Cari Dönem), in that
  order as in the communiqué's formats.

## Choices

- **Lines by prefix**: each numbered line takes the accounts whose code begins with its
  three-digit ledger (`100%`), so the chart's six-digit accounts (102001 under 102) and a
  company's own sub-accounts count. `l10n_tr`'s own 123 Alıcılar (POS) counts on 1. Alıcılar.
  Codes the communiqué leaves empty (boş), inside a used group (125, 134, 154 ...) or as a whole
  group (14, 16, 20, 21 on the asset side; 41, 45, 46, 51, 53, 55, 56 on the other side), are on
  no line of the communiqué: they show on a line "Accounts outside the uniform chart" of their
  side, which appears only when it has an amount (a balance netted to zero is none), also with
  "Show All Lines". The same holds in the income statement for
  unused 6xx codes and for 697/698 (inflation adjustment) when not yet closed to 648/658.
- **Lines kept**: every line of the communiqué is listed, also those for accounts that `l10n_tr`
  lacks (17 Yıllara Yaygın İnşaat ve Onarım Maliyetleri, 502/503, 523, 480/481): a company may
  open them. A line with no amount is hidden unless "Show All Lines" is ticked in the dialog (as
  the printed form lists every line); the lettered and Roman rows always show, blank when they
  sum to nothing or to zero.
- **Signs**: assets are debit balances, liabilities and equity credit balances, income credit and
  expenses debit, each shown positive. A contra account therefore shows as a negative amount
  inside its group (label ending in "(-)"), as do the deductions of the income statement. The
  amounts carry a minus sign, not parentheses (mis_builder's number format).
- **By the side of the balance** (MSUGT's balance sheet principles):
  - 102 Bankalar: each bank account with a debit balance on I.A.3; a bank account with a credit
    balance (overdraft, kredili mevduat) on III.A.1 Banka Kredileri.
  - 120/123 Alıcılar: an account with a credit balance on III.D.1 Alınan Sipariş Avansları.
  - 320 Satıcılar: an account with a debit balance on I.E.7 Verilen Sipariş Avansları.
  - 131/331, 132/332, 133/333, 135/335, 136/336 (receivables from / payables to shareholders,
    participations, subsidiaries, personnel, others): each account on the side of its balance.
  - The split is by account (six digits and more), not by partner within an account.
  - 59 Dönem Net Kârı (Zararı): the year's result on V.F.1 Dönem Net Kârı (profit) or V.F.2
    Dönem Net Zararı (-) (loss); see below for 590/591 of earlier years.
  - 690 and 692 are closing accounts: they are never a line; their balance belongs to the
    period's result (below).
- **The year's result before the closing**: while the result accounts are not closed to 590/591,
  the balance sheet shows the year's result (the balance of classes 6 and 7 from the start of the
  fiscal year) on V.F.1 when it is a profit and on V.F.2 when it is a loss, as an interim balance
  sheet (geçici vergi dönemi) does. Once closed, the year's result is what this year's result
  closing (an entry with a 690/692 line) put on 590/591; the two are added, so a partly closed
  year still shows once.
- **Earlier years' results**: a 590/591 balance from an earlier year, still awaiting the general
  assembly's distribution (the closing module opens 590 as 590), is not summed with the year's own
  result: it shows on V.D Geçmiş Yıllar Kârları (profit) or V.E Geçmiş Yıllar Zararları (-)
  (loss), together with unclosed results of earlier years (classes 6 and 7 before the fiscal
  year) and the balance of Odoo's undistributed earnings account (`equity_unaffected` with a code
  in class 9, normally 999999). Total assets therefore equal total liabilities
  and equity whether or not the closing is done; a check row appears if they ever differ (only
  then, also with "Show All Lines").
- **The income statement** takes the period's journal items of the groups 60 to 68 and 691; the
  result closing entries are left out: an entry with a line on 690 or 692 (closing of 6 to 690,
  of 690 and 691 to 692, of 692 to 590/591). The module keeps a stored, indexed flag on each
  journal entry ("Result Closing Entry (Türkiye)"), computed from its lines' accounts in the
  entry's company, so the statement filters on one column. K. (691) counts all debits of 691 in the period, so a tax
  provision posted inside the closing entry still shows.
- **The closing entry (kapanış kaydı)**: the balance sheet is drawn up before it. When
  `account_fiscal_year_closing` is installed, an entry of closing type "Closing" dated on a
  column's end date is left out of that column (no hard dependency; without that module the
  kapanış kaydı cannot be told from other entries). Later columns keep it: the opening entry
  (type "Opening") that mirrors it follows on the next day. The closed-year tests run in every
  run; the books with a kapanış kaydı, and the test that it is left out
  (`test_s1_closing_entry_left_out`), only where `account_fiscal_year_closing` is installed:
  `--test-tags /complete_l10n_tr_statements` on a database with both modules runs them, and the
  full run of the module installs both.
- **Periods**: the user chooses the company and the end date. The balance sheet is as of the end
  date (balances up to it); its previous column is by default the closing balance sheet of the
  previous fiscal year (the day before the current fiscal year starts), or, as an option in the
  dialog, the same date one year earlier. The income statement covers the fiscal year up to the
  end date and the same span of the previous year (the company's fiscal year end, Settings). One
  year back keeps the last day of a month the last day (28.02.2029 goes back to 29.02.2028).
- **Running it**: Invoicing > Reporting > Statements (Türkiye) > Balance Sheet / Income
  Statement opens a small dialog (company, end date, posted or all entries) with three buttons:
  Show (mis_builder preview with drill-down), PDF and Excel. Each run makes a temporary report
  instance, which mis_builder removes after a day; "Save" on the preview keeps it. The menu is
  for the accounting read-only group and for the billing administrator (Community's default
  administrator has no full accounting features); the instance is made as superuser, since
  mis_builder lets only managers create instances, after checking that the chosen company is one
  of the user's companies.
- **Language**: the labels are English in the data, with the communiqué's Turkish words in
  `i18n/tr.po` (KPI descriptions and report names are translatable fields); a Turkish-language
  user sees the Turkish statement.

## Left open

- Splitting by partner inside one account (a customer with a credit balance on a shared 120000)
  is not done; 191/391 VAT and 370/371 are not netted; long-term counterparts (220/420, 23x/43x)
  are not split.
- Class 7 balances not reflected to class 6 count in the balance sheet's result but are on no
  line of the income statement.
- 7/B and the summary (Özet) formats, the notes (dipnotlar) and the other statements (Fon Akım,
  Nakit Akım, Kâr Dağıtım, Öz Kaynak Değişim) are not built.

## Differences from the dispatch

- Columns are in the communiqué's order, the previous period first.
- The dispatch's contra example 591 is shown on V.F.2 as a deduction (it is the period's loss).

## OCA hook extended

`mis.report.instance._compute_matrix` (inherited, `oca/` untouched): with "Show All Lines" the
rows lose their hide-when-empty style for that instance, except the rows that are no line of the
communiqué (accounts outside the uniform chart, the check row).

## Screens

Turkish demo company, current year (the demo has no entries in the previous year):

| Screen | Light | Dark |
|---|---|---|
| Balance sheet | [light](../../assets/l10n_tr/01-balance-sheet.png) | [dark](../../assets/l10n_tr/01-balance-sheet-dark.png) |
| Income statement | [light](../../assets/l10n_tr/02-income-statement.png) | [dark](../../assets/l10n_tr/02-income-statement-dark.png) |
| Dialog | [light](../../assets/l10n_tr/03-statement-dialog.png) | [dark](../../assets/l10n_tr/03-statement-dialog-dark.png) |
