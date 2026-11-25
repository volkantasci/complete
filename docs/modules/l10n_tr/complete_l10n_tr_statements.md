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
  company's own sub-accounts count. Codes the communiqué leaves empty (boş) inside a used group
  count on that group's "Diğer ..." line (for example 125 on 6. Diğer Ticari Alacaklar);
  `l10n_tr`'s own 123 Alıcılar (POS) counts on 1. Alıcılar. Accounts of the empty groups
  (14, 16, 20, 21 on the asset side; 41, 45, 46, 51, 53, 55, 56 on the other side) show on a line
  "Accounts outside the uniform chart" that appears only when it has an amount.
- **Lines kept**: every line of the communiqué is listed, also those for accounts that `l10n_tr`
  lacks (17 Yıllara Yaygın İnşaat ve Onarım Maliyetleri, 502/503, 523, 480/481): a company may
  open them. A line with no entries is hidden; the lettered and Roman rows always show.
- **Signs**: assets are debit balances, liabilities and equity credit balances, income credit and
  expenses debit, each shown positive. A contra account therefore shows as a negative amount
  inside its group (label ending in "(-)"), as do the deductions of the income statement. The
  amounts carry a minus sign, not parentheses (mis_builder's number format).
- **By the side of the balance** (MSUGT's balance sheet principles):
  - 102 Bankalar: each bank account with a debit balance on I.A.3; a bank account with a credit
    balance (overdraft, kredili mevduat) on III.A.1 Banka Kredileri.
  - 59 Dönem Net Kârı (Zararı): 590 on V.F.1 Dönem Net Kârı, 591 on V.F.2 Dönem Net Zararı (-).
  - 690 and 692 are closing accounts: they are never a line; their balance belongs to the
    period's result (below).
- **The year's result before the closing**: while the result accounts are not closed to 590/591,
  the balance sheet shows the year's result (the balance of classes 6 and 7 from the start of the
  fiscal year) on V.F.1 when it is a profit and on V.F.2 when it is a loss, as an interim balance
  sheet (geçici vergi dönemi) does. Unclosed results of earlier years, and the balance of Odoo's
  undistributed earnings account (`equity_unaffected`, 999999), show on V.D Geçmiş Yıllar Kârları
  or V.E Geçmiş Yıllar Zararları (-) by their sign. Total assets therefore equal total liabilities
  and equity whether or not the closing is done; a check row appears if they ever differ.
- **The income statement** takes the period's journal items of the groups 60 to 68 and 691; the
  closing entries are left out: an entry with a line on 690 or 692 (closing of 6 to 690, of 690
  and 691 to 692, of 692 to 590/591). K. (691) counts all debits of 691 in the period, so a tax
  provision posted inside the closing entry still shows.
- **The closing entry (kapanış kaydı)**: the balance sheet is drawn up before it. When
  `account_fiscal_year_closing` is installed, an entry of closing type "Closing" dated on the
  chosen end date is left out of the balance sheet (no hard dependency; without that module the
  kapanış kaydı cannot be told from other entries).
- **Periods**: the user chooses the company and the end date. The balance sheet is as of the end
  date (balances up to it) and as of the same date one year earlier. The income statement covers
  the fiscal year up to the end date and the same span of the previous year (the company's
  fiscal year end, Settings).
- **Running it**: Invoicing > Reporting > Statements (Türkiye) > Balance Sheet / Income
  Statement opens a small dialog (company, end date, posted or all entries) with three buttons:
  Show (mis_builder preview with drill-down), PDF and Excel. Each run makes a temporary report
  instance, which mis_builder removes after a day; "Save" on the preview keeps it. The menu is
  for the accounting read-only group and for the billing administrator (Community's default
  administrator has no full accounting features); the instance is made as superuser, since
  mis_builder lets only managers create instances.
- **Language**: the labels are English in the data, with the communiqué's Turkish words in
  `i18n/tr.po` (KPI descriptions and report names are translatable fields); a Turkish-language
  user sees the Turkish statement.

## Left open

- Reverse balances other than banks (120 Alıcılar with a credit balance, 320 Satıcılar with a
  debit balance, 191/391 netting, 370 against 371) stay on their own line, netted per line.
- The balance sheet's previous column is the same date one year earlier, not the previous year
  end; for a year-end statement the two coincide.
- 697/698 (inflation adjustment) and class 7 balances not reflected to class 6 count in the
  balance sheet's result but have no line in the income statement.
- 7/B and the summary (Özet) formats, the notes (dipnotlar) and the other statements (Fon Akım,
  Nakit Akım, Kâr Dağıtım, Öz Kaynak Değişim) are not built.

## Differences from the dispatch

- Columns are in the communiqué's order, the previous period first.
- The dispatch's contra example 591 is shown on V.F.2 as a deduction (it is the period's loss).

## Screens

Turkish demo company, current year (the demo has no entries in the previous year):

| Screen | Light | Dark |
|---|---|---|
| Balance sheet | [light](../../assets/l10n_tr/01-balance-sheet.png) | [dark](../../assets/l10n_tr/01-balance-sheet-dark.png) |
| Income statement | [light](../../assets/l10n_tr/02-income-statement.png) | [dark](../../assets/l10n_tr/02-income-statement-dark.png) |
| Dialog | [light](../../assets/l10n_tr/03-statement-dialog.png) | [dark](../../assets/l10n_tr/03-statement-dialog-dark.png) |
