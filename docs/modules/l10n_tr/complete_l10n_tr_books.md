# complete_l10n_tr_books: the legal books of Türkiye

The books a company on the balance-sheet basis keeps under the Tax Procedure Law (Vergi Usul
Kanunu, VUK, arts. 182 to 185): the journal (Yevmiye Defteri) and the general ledger (Defter-i
Kebir), and the trial balance (Mizan) of the uniform chart (MSUGT). Printed as PDF, exported to
Excel (report_xlsx) and shown on screen (HTML). Menu: **Invoicing > Reporting > Turkish Legal
Books** (a group of its own, beside "OCA accounting reports"), with one entry per book.

## What the regulation asks

- **Yevmiye Defteri**: every entry of the period in date order, as numbered articles (madde); the
  numbers follow each other without gap inside the fiscal year and start again at 1 each year.
  Each article shows its number, its date, the accounts debited and credited (code and name), the
  explanation and the amounts. In a bound or printed book the page totals are carried forward
  from page to page (nakli yekün).
- **Defter-i Kebir**: the same entries taken from the journal and distributed over the accounts;
  each line refers to the journal's article number.
- **Mizan** (MSUGT): for each account the total debit, the total credit, the debit balance and the
  credit balance; the total debit equals the total credit and the debit balances equal the credit
  balances. Shown at the ledger level (the three-digit accounts) and in detail (sub-accounts).
- Entries are recorded in time (VUK art. 219) and a recorded entry is not erased: an error is
  corrected by a new entry. A printed book must not change afterwards.

## Choices

- **Legal entity**: the books belong to the legal entity, the root company with its branches.
  Numbers, fiscal years, lock date and stored date are the root company's; branch entries are
  numbered, listed and stored with the root's. A user needs access to every company of the
  entity to make its books.
- **Entry number (madde no)**: posted entries of the legal entity, all journals, numbered per fiscal
  year in the order of date, then of posting. The fiscal year is the one of account_fiscal_year
  covering the date when defined, else the one from the company's fiscal year end
  (`compute_fiscalyear_dates`, which account_fiscal_year extends). The posting order is a counter
  the module gives each entry when it is posted (a reposted entry takes a new place). Entries
  posted before the module was installed get the counter in the order of their ids, and an entity
  already locked at install stores its numbers then. Numbers are computed in SQL (a window over
  the fiscal year, or a count for one entry); the posting order of a batch is set in one
  statement; a reset entry loses its place.
- **Live numbers until the period is locked**: while a period is open, numbers are computed when a
  book is made, so an entry posted later with an earlier date takes its place and the entries
  after it move up by one (renumbered). When the company's lock date moves forward, the numbers
  of every posted entry up to that date are **stored** on the entry and never recomputed. The
  lock date used is the **global lock date** (`fiscalyear_lock_date`) or the **hard lock date**,
  whichever is later, as Community applies them over the parent companies without user
  exceptions: they are the only Community lock dates that close every journal (the sales,
  purchase and tax lock dates close only part of the entries, so they do not freeze a book). The
  stored-until date of the company only moves forward; lowering the lock date later does not
  unstore numbers. Storing locks the company row (one storing at a time) and only fills empty
  numbers. The stored fields cannot be written from outside the module (nor set at creation).
- **Fiscal years after storing**: a change of fiscal years (account_fiscal_year: create, change,
  delete) is refused when it would move the fiscal year of a day that holds stored entries, since
  it would renumber printed books; one that leaves those years as they are (defining the calendar
  year the company already used) is allowed.
- **Limits**: storing runs in the transaction that moves the lock date. An entry dated inside the
  new lock that another transaction posts at the same moment, not yet committed, is not seen: it
  is numbered after the stored numbers of its year (its number stays unique, but out of date
  order). The lock date that counts is the root company's: a lock set only on a branch closes
  that branch for Community but stores nothing, as the books are the legal entity's.
- **A late entry in a locked period**: Community does not let an entry be dated in a locked period.
  It refuses to change the date of a posted entry into a locked period, to reset such an entry to
  draft, or to write a posted entry there (`_check_fiscal_lock_dates`); when an entry dated in a
  locked period is posted, Community 20 moves its accounting date to the first open day (it does
  not refuse the posting itself), so the entry is numbered in the open period after the stored
  ones. The module adds its own refusal on top: an entry whose date falls on or before the stored
  date may not be posted, reset to draft or redated, and an entry with a stored number may not
  change its date at all (also after the global lock date was lowered, or through a bank
  statement line, whose date Community writes past the read-only check of posted entries),
  even by a user who holds a lock-date
  exception (`account.lock_exception`) that lets Community through: an exception is a temporary
  permission to work in a closed period, but the numbers printed from that period are already
  final, and an entry slipped in there would either break the sequence of the printed book or
  have no number at all. Corrections go into the open period as new entries; a reversal of a
  locked entry, an exchange difference or a bank write-off made later land in the open period
  and are numbered there.
- **Data**: the module reads posted journal items itself in SQL (one query per book, after the
  check of the right to read journal items): the OCA journal
  ledger groups entries by journal and numbers nothing, which does not fit an article-numbered
  book. It reuses the OCA report framework: its abstract wizard (company, label length, the View,
  PDF and Excel buttons), its paper format, its HTML container and its internal layout, and the
  report_xlsx engine. account_financial_report is not changed.
- **Opening balance**: by default the books cover the fiscal year from its first day, so the
  opening entry (açılış maddesi) the company posts is article 1 and the totals match. The Defter-i
  Kebir and the Mizan offer an opening balance before the start date: of the fiscal year so far
  (default), or of all earlier entries (balance-sheet accounts carried forward, earlier years'
  profit and loss on the unaffected earnings account), for companies that keep no opening entry.
- **Mizan totals**: by Turkish practice the debit and credit totals are cumulative from the first
  day of the fiscal year (opening entry included) to the end date; this is the default, and
  balances brought forward from earlier years (opening "all") count in them like an opening
  entry; the profit and loss of earlier years goes to the company's "Current Year Earnings"
  account, and without one the book stops with a clear message. The option "period only" gives the totals of the chosen period with the balance before
  it in opening columns. For a year from its first day the journal's totals equal the Mizan's.
  When balances are brought forward into the cumulative totals, those totals exceed the
  journal's by exactly those balances, and the book's note gives the amount. After a closing by
  complete_l10n_tr_closing (closing entry on the last day, opening entry on the first), the
  opening "all" finds every earlier account at zero and prints the same as "fiscal year": nothing
  is counted twice. At the level "ledger accounts and their accounts" the Total row adds the
  accounts only (the three-digit rows are subtotals), as a note under the head says; it equals
  the journal's total.
- **Currency**: the books are made in the legal entity's currency. When it is not the Turkish
  lira, the wizard and the head of each book say so (VUK art. 215 asks for Turkish lira unless
  the company is allowed otherwise); the books are not refused. Every amount, in the PDF and
  the spreadsheet, the brought-forward note's amount included, has the decimals of that
  currency. In the spreadsheet the notes above the Mizan each have their own cell in column D:
  "Cumulative totals from" on the third row, the brought-forward note on the fourth.
  With "hide accounts without amounts" unticked, every active account of the entity is listed.
- **Three-digit level**: an account belongs to the ledger account of its first three code
  characters, read in the report company (so 1200001, a seventh-digit sub-account, is under 120).
  The ledger row takes the name of the account whose code is the prefix (padded with zeros), else
  the chart's bank or cash name for those prefixes, else its first account's name.
- **Nakli yekün**: the PDF of the journal is laid out by the module in pages of a set number of
  lines (wizard option, 45 by default); each page ends with the page total and the running total
  (nakli yekün) and the next page begins with the total brought forward. An entry that does not
  fit on what is left of a page starts the next one; an entry longer than a page goes on with its
  heading repeated, marked "(continued)". The spreadsheet has the entry totals; its texts are
  written as text, never as formulas.
- **Who**: the users who see Invoicing > Reporting (Community's Invoicing and read-only accounting
  groups); the menu and the wizard carry both groups.

## Screens

As administrator of l10n_tr's demo company, current year, light and dark:
[journal](../../assets/l10n_tr/10-journal-book.png)
([dark](../../assets/l10n_tr/10-journal-book-dark.png)),
[general ledger](../../assets/l10n_tr/11-general-ledger-book.png)
([dark](../../assets/l10n_tr/11-general-ledger-book-dark.png)),
[trial balance](../../assets/l10n_tr/12-trial-balance-book.png)
([dark](../../assets/l10n_tr/12-trial-balance-book-dark.png)),
[wizard](../../assets/l10n_tr/13-book-wizard.png)
([dark](../../assets/l10n_tr/13-book-wizard-dark.png)). The report page stays white in the dark
scheme, like the OCA reports.

## Left open

- The closing certification of the journal (kapanış tasdiki) and the notary's opening
  certification: not part of the software.
- e-Defter (the XBRL GL books of the Revenue Administration) is out of scope; the entry number is
  the one the e-Defter would use if the company keeps the same order.
- Separate legal entities (companies without a common root) keep separate books.
