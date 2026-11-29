# complete_l10n_tr_cheques: the cheque and note portfolio of Türkiye

The portfolio (Çek ve Senet Portföyü) of a Turkish company: cheques and notes (bono, emre
muharrer senet) received from customers and given to suppliers, each followed from state to
state with an entry for every move, on the uniform chart (Tekdüzen Hesap Planı) of the MSUGT and
the Community chart `tr` (six-digit codes: 101 becomes 101000 on a company). The cheque and the
note are those of the Turkish Commercial Code (TTK art. 776 ff. for the note, 780 ff. for the
cheque); a cheque is payable at sight, so a post-dated cheque is followed by its due date (vade)
as the trade does.

## What the regulation and the practice ask

| Document | Ledger (MSUGT) | Side |
|---|---|---|
| Cheque received | 101 Alınan Çekler | asset |
| Cheque issued (own, also post-dated) | 103 Verilen Çekler ve Ödeme Emirleri (-) | contra-asset, credit |
| Note received | 121 Alacak Senetleri | asset |
| Note issued | 321 Borç Senetleri | liability |

The trade follows each received document in sub-accounts by where it is: in the portfolio, at
a bank for collection (tahsile verilen), at a bank as collateral (teminata verilen), and, when
unpaid, as a doubtful receivable. Textbook MSUGT practice moves a cheque without funds
(karşılıksız) and a protested note (protestolu) to 128 Şüpheli Ticari Alacaklar; a provision
(129, 654) is set aside only once the conditions of VUK art. 323 are met (litigation), which this
module leaves to the accountant.

## Choices

- **Own model, not `account.payment` nor `l10n_latam_check`.** `l10n_latam_check` depends only
  on `account`, so it would be installable, but it follows a cheque by the journal of its last
  payment (a cash journal per place), knows no collateral, protest or note, creates its journals
  only for Argentina and validates the drawer by the company country's VAT rules. In Odoo 20 an
  `account.payment` posts no entry unless its method line has an outstanding account; making
  each state a journal with payments would put four journals per kind in the dashboard and
  still not give a state machine. The module therefore has its own documents
  (`complete.tr.cheque`), history lines and bordros, and posts ordinary journal entries.
- **Every operation is a bordro.** A bordro (`complete.tr.cheque.bordro`) applies one
  operation to one or more documents on one date and posts one entry; the buttons of a
  document's form open a bordro with that document. The history of a document lists every
  operation with its date, state before and after, bordro and entry; the chatter (mail.thread)
  tracks the state.
- **States and operations.** Received cheques and notes: draft, portfolio, sent for collection,
  given as collateral, endorsed, collected, unpaid, returned. Issued: draft, given, paid,
  returned. An operation the state does not allow is refused with a UserError naming the
  document, its state and the operation.

| Operation | From | To | Entry (received: debit new place, credit old place) |
|---|---|---|---|
| Received from a customer | draft | portfolio | 101/121 portfolio / 120 customer |
| Returned to the customer | portfolio, unpaid | returned | 120 customer / state account |
| Endorsed to a supplier (ciro) | portfolio | endorsed | 320 supplier / portfolio |
| Sent to a bank for collection | portfolio | sent for collection | collection / portfolio |
| Given to a bank as collateral | portfolio | collateral | collateral / portfolio |
| Taken back from the bank | collection, collateral | portfolio (at no bank any more) | portfolio / collection or collateral |
| Collected in cash | portfolio, unpaid | collected | cash journal account / state account |
| Collected at the bank | portfolio, collection, collateral, unpaid | collected | bank account / state account |
| Unpaid (karşılıksız, protestolu) | portfolio, collection, collateral, endorsed | unpaid | 128 sub-account / state account (endorsed: the supplier's payable, who hands it back) |
| Own document given to a supplier | draft | given | 320 supplier / 103 or 321 |
| Own document paid | given | paid | 103 or 321 / bank or cash account |
| Own document returned to us | given | returned | 103 or 321 / 320 supplier |

  The customer and supplier lines use the partner's receivable and payable accounts. The two
  returns post to the document's own partner; a partner chosen on their bordro must be that
  partner (its company), else the bordro is refused. Collected
  and paid post straight to the chosen journal's own account (102, 100), as Turkish
  accountants expect from the bank's slip (dekont). A company option ("Cheques Straight to the
  Bank Account", on by default) can be turned off: collections and payments then post to the
  journal's outstanding account (its payment method line, as `account.payment` does) when it
  has one, so imported bank statements are matched against it instead of counted twice.
- **Accounts of each state** are company settings (Invoicing > Configuration > Settings,
  block Cheques and Notes (Türkiye)), with defaults made at install, and when the chart `tr` is
  loaded later, for every company on that chart. Accounts are created only where the code is
  missing in the company:

| Setting | Default | Why |
|---|---|---|
| Cheques in portfolio | 101001 Portföydeki Çekler | sub-account of 101 by place, the trade's usual split |
| Cheques sent for collection | 101002 Tahsile Verilen Çekler | idem |
| Cheques given as collateral | 101003 Teminata Verilen Çekler | idem |
| Unpaid cheques | 128001 Karşılıksız Çekler | MSUGT: doubtful trade receivables |
| Notes in portfolio | 121001 Portföydeki Senetler | sub-account of 121 by place |
| Notes sent for collection | 121002 Tahsile Verilen Senetler | idem |
| Notes given as collateral | 121003 Teminata Verilen Senetler | idem |
| Unpaid notes | 128002 Protestolu Senetler | MSUGT: doubtful trade receivables |
| Issued cheques | 103000 (the chart's 103) | one account; the history keeps each cheque |
| Issued notes | 321000 (the chart's 321) | idem |
| Journal | Çek ve Senet İşlemleri (CSI, miscellaneous) | all entries of the portfolio in one journal |

  The new accounts take the parent of their ledger account (101000's parent for 101001 ...),
  type current assets, not reconcilable. An existing account with the code (archived ones
  included) is adopted only when its type fits (current assets; current liabilities for 321);
  an archived one is reactivated; one of another type is left alone, a warning is logged and the
  setting stays empty, so posting asks for it. The journal adopts code CSI only when it is a
  miscellaneous journal; otherwise it uses CSI2.
- **Foreign currency.** A document has a currency; each line carries the amount in that
  currency. A line on a third party (customer, supplier, bank, cash) is valued at the Community
  rate of the operation date; a state account is credited with the lira value at which the
  document entered it (its carrying value, kept on the document), so no lira balance stays on a
  sub-account after the document left it. The difference goes to the company's exchange gain or
  loss account (646 Kambiyo Kârları, 656 Kambiyo Zararları). Moves between two state accounts
  keep the carrying value. "The rate of the operation date" is what the Community returns for
  that date (`res.currency._convert`); in Odoo 20 a rate record dated D applies to the days
  after D, so the rates module decides which bulletin feeds which day.
- **Bordro.** Operation, date, partner (receiving, endorsing, giving; on a return only a check),
  journal
  (collected, paid; the bank for collection and collateral), documents. Totals by currency and
  the average due date (ortalama vade):
  `days = round_half_up(sum(w_i × (due_i − bordro date)) / sum(w_i))`, the average due date is
  the bordro date plus `days`; `w_i` is the amount when all documents share a currency, else the
  amount converted to the company currency at the bordro date. A due date before the bordro
  date counts negative; half a day rounds away from the bordro date (10.5 days gives 11,
  −5.5 gives −6). The bordro prints as a PDF (QWeb) with its documents, totals and average.
  A bordro may mix cheques and notes, and currencies: each line keeps its document's currency.
- **Dates and rates.** A bordro may not be dated before the last (not reversed) operation of
  any of its documents; the last operation is the last one created. A document in a foreign
  currency is refused when the currency has no rate for the company on or before the bordro
  date (the Community would convert at its earliest later rate, or at 1.0 without any rate).
  A rate dated on the bordro date alone is enough: with no earlier rate the Community converts
  at its earliest rate, which is that one. The states are checked again after the
  documents are locked.
- **Uniqueness.** A received document is unique per company, kind, bank, branch, account
  number and number.
- **Reversal.** Only the last operation of its documents is reversed, by an accountant
  (`account.group_account_user`), in a small dialog that asks the reversal date (by default the
  bordro's date, never earlier): the bordro's entry is reversed and every
  document returns to its earlier state, place and carrying value. A bordro of several
  documents is reversed as a whole; it is refused when any of its documents had a later
  operation.
- **Companies.** Documents, bordros, history lines and accounts carry a company; record rules
  keep companies apart and a bordro takes only its company's documents.
- **Access.** Billing users (Invoicing) create documents and post bordros; accounting readers
  read; accountants also reverse; configuration needs the accounting administrator. The state,
  place, carrying value and history are written only by posting and reversal (in superuser
  mode, after the user's own access was checked): users read the history and cannot write it,
  cannot set a document's state, and cannot change a posted bordro except its remarks (a free
  text that is not part of the entry). A document's number, kind,
  side, partner, bank, due date, amount, currency and company are locked once it has an
  operation that is not reversed; leaving the endorsed state clears the endorsee.

## Turkish

User texts are English in the source with a complete `i18n/tr.po`. The default accounts and the
journal are created with their English names and the Turkish ones of the table above for
`tr_TR`, at setup when Turkish is installed, and when Turkish is installed later (a name the
user changed or already translated is kept). The description page (`static/description/
index.html`, the only one Odoo 20.0 reads) carries an English and a Turkish part.

## Menus

Invoicing > Cheques and Notes (Türkiye) > Portfolio, Bordros, Due Calendar, Analysis;
Invoicing > Configuration > Cheques and Notes (Türkiye) opens the Invoicing settings, block
"Cheques and Notes (Türkiye)" (accounts, journal, a button that creates the defaults). The
portfolio opens as a list grouped by state (open documents), with kanban by state, calendar of
due dates (coloured by state), pivot (state by currency) and graph (due month by currency)
views. The list does not sum amounts of mixed currencies; the pivot gives the totals by
currency.

## Differences from the dispatch

- **Exchange differences at each operation.** The dispatch asks for lira at the rate of the
  operation date on every line. VUK art. 280 values foreign currency at the rate of the
  transaction for a transaction with a third party, but a sub-account must not keep a lira
  balance once the document has left it; so the line leaving a state account takes the carrying
  value and the difference goes to 646/656 (question 3, 4).
- **Taken back from the bank** is an operation of its own (collection or collateral back to the
  portfolio), and an endorsed cheque can come back unpaid from the supplier: both are needed in
  practice and were not listed.

## Screens

On demand (`TR2_SCREENS=1`, tag `complete_l10n_tr_cheques_screens`), in the Turkish demo
company: 32 a receiving bordro with two cheques, 33 the portfolio grouped by state.

## Left open (later)

- Year-end rediscount (reeskont) of notes, 122 and 322 (VUK art. 281, 285).
- Valuation of foreign-currency documents at the period end (another module does period-end
  valuation).
- Bank charges and commission on collection, discounting (iskonto) of notes at a bank, partial
  collection, the provision for doubtful receivables (129, 654), and the reconciliation of the
  customer and supplier lines with invoices (done by hand from the partner's open items).
- A separate own-cheque account per bank (103 sub-accounts by bank journal).

## Questions for an accountant

1. Should an unpaid cheque or note go to 128 at once (yes), rather than to a 101/121 sub-account
   until legal action starts (no)?
2. Should a returned unpaid cheque be credited back to the customer's 120 (yes), rather than kept
   on 128 until settled (no)?
3. Should foreign-currency differences on collection be booked to 646/656 at each operation
   (yes), rather than left to the period-end valuation (no)?
4. Should moves between portfolio, collection and collateral keep the carrying lira value (yes)
   rather than be revalued at the operation date (no)?
5. Should issued cheques be kept in one 103 account (yes) or in sub-accounts by bank (no)?
6. Should collections and payments of cheques post straight to 102 or 100 (yes, the default),
   rather than to the bank journal's outstanding account (no)?
7. Should the average due date round half days up (yes), rather than down (no)?
8. Should a bordro of several currencies weigh its average due date by lira value at the bordro
   date (yes)?
9. Should a cheque given as collateral be collectable by the bank directly (yes)?
10. Should the sub-account codes 101001 to 101003, 121001 to 121003, 128001 and 128002 be kept
    (yes)?
11. When the average due date falls before the bordro date, should half a day round to the
    earlier day, away from the bordro date (yes, as now), rather than to the later day (no)?
