# complete_l10n_tr_revaluation: valuation of foreign-currency balances (Kur Değerlemesi)

At a date the accountant chooses (usually the last day of a period), every balance carried in a
foreign currency is valued at the Central Bank's rate. The difference between the amount in the
currency at that rate and the amount in liras on the books goes to 646 Kambiyo Kârları (gain)
or 656 Kambiyo Zararları (loss), against the account that carries the balance, by partner and
by currency. The entry is generated as a draft for review and posted by the user. Built on the
rates of `complete_l10n_tr_rates` (the TCMB bulletins) and the Community chart `tr`.

## What the regulation asks

- **VUK article 280** (Tax Procedure Law, valuation of foreign currency): foreign currency is
  valued at the buying rate determined by the Ministry of Treasury and Finance ("Hazine ve
  Maliye Bakanlığınca belirlenen kur"). The Ministry's general communiqués point to the
  indicative rates of the Central Bank (TCMB): the forex buying rate (Döviz Alış) for
  receivables, payables and deposits in a currency, the banknote buying rate (Efektif Alış) for
  banknotes in the till. Receivables and payables in a currency (VUK 280 by reference from
  articles 281 and 285) and debts in a currency are valued the same way.
- **MSUGT** (uniform chart): exchange gains of the period go to 646 Kambiyo Kârları, exchange
  losses to 656 Kambiyo Zararları (class 6, "olağan gelir ve kârlar" / "olağan gider ve
  zararlar"). The Community chart creates them as 646000 and 656000 and sets them as the
  company's exchange gain and loss accounts.
- **Which balances** are money items: cash, cheques, bank deposits, receivables and payables,
  notes, deposits and guarantees in a currency, loans, and foreign-currency order advances
  (159 Verilen Sipariş Avansları, 259 Verilen Avanslar, 340 Alınan Sipariş Avansları,
  440 Alınan Sipariş Avansları), which GİB private rulings (*özelgeler*) and Danıştay case
  law treat as monetary FX receivables/obligations under VUK 280. Companies with fixed-price
  non-monetary advances may remove those prefixes per company.

## Choices

- **Model**: a valuation run of its own (`complete.tr.revaluation`: date, company, state
  draft / posted / reversed, the generated entry and the reversal) with one line per account,
  partner and currency (`complete.tr.revaluation.line`: amount in currency, book balance in
  liras, rate kind, rate, revalued liras, difference). "Compute" fills the lines; the rate of
  each line is editable while no entry exists, and changing it recomputes the revalued amount
  and the difference. "Create Entry" makes the draft entry in the run's journal (the company's
  exchange difference journal by default; any general journal of the company, and only a
  general one, may be chosen instead, and the corrections later use the journal the entry was made in), dated on the
  valuation date; posting it (from the run or from the entry) posts the run. "Post" needs that
  draft: an entry is always made for review first. Groups whose difference rounds to zero are not
  proposed, except on a reconcilable account whose open items differ from the rate in both
  directions (an invoice at 31 and one at 33 valued at 32): the line shows a difference of 0 and
  the entry books each item's own valuation, a debit and a credit, so that their later payments
  come out right. The run's totals are what the entry books to 646 and 656, gross; before the
  entry is made, the sum of the lines' gains and of their losses.
- **Rates**: Döviz Alış (`forex_buying`) for every valued account, Efektif Alış
  (`banknote_buying`) for the cash prefixes (default 100), from the latest TCMB bulletin dated on
  or before the valuation date (`_tr_lira_per_unit`). No bulletin or no published amount gives a
  zero rate, which the user must fill before an entry is made.
- **Valued accounts** (company setting, comma-separated prefixes; the chart pads codes to six
  digits, so prefix 120 matches 120000 and a company's own 1200001): 100, 101, 102, 103, 108;
  120, 121, 126, 127, 131, 132, 133, 135, 136, 159; 220, 221, 226, 231, 232, 233, 235, 236,
  259; 300, 301, 303, 304, 309; 320, 321, 326, 329, 331, 332, 333, 335, 336, 340; 400, 401,
  405, 409, 420, 421, 426, 429, 431, 432, 433, 436, 440. Left out: 110-118 securities (valued
  under VUK 279, not 280), 122, 137, 222, 237, 322, 337, 422, 437 (rediscounts, in liras),
  128, 129, 138, 139 (doubtful items and their provisions), 349 (other advances unless added),
  302, 402 (deferred leasing costs). Cash prefixes (Efektif Alış): 100. Only lines whose
  currency is not the company currency are valued.
- **Book balance at the date**: on an account that is not reconcilable (bank, cash, notes,
  loans) the sum of the posted lines up to the date, by account, partner and currency. On a
  reconcilable account (120, 320, 102997, 103 ...) the amounts open at the end of the date:
  each line's balance less the partials with entries dated on or before the date (an exchange
  difference entry, which the Community dates at the end of the month, and a correction below
  count from the date of the reconciliation they belong to). Items paid after the date are
  therefore valued as they stood at the date, so a December valuation can be prepared in
  January after January payments. A USD invoice paid in liras is not valued twice. The entries
  of a reversed run (valuation, corrections and reversals) are left out whatever the reversal's
  date: a reversed run counts as never posted.
- **Later settlements come out right.** The Community books the exchange difference of a
  settlement from the rate between the open item's amount in currency and in liras. The run
  splits each line's difference over the open items (shares, `complete.tr.revaluation.share`):
  - a share that lowers the item's lira amount (a loss on a receivable, a gain on a payable) is
    matched with the item when the run is posted (a partial in liras only, as the Community's
    own exchange difference lines are), so the item carries the valued amount;
  - a share that raises it (a gain on a receivable, a loss on a payable) cannot be matched with
    an item of the same side and stays open. After every reconciliation the module looks at the
    new partials of each valued item and, in proportion to the amount in currency each partial
    took from the item, takes that part of the share back with a correction entry ("Settled
    since the valuation"), matched with the valuation line and dated with the settlement (the
    date of the Community's exchange difference entry). Measuring what each item actually
    received, rather than predicting it, keeps a payment for several invoices, a credit note, a
    payment in liras or in a third currency, and a credit note that cancels the invoice exact.
    The correction's profit or loss first offsets the Community's exchange difference of the
    same partial, so a payment shows only the difference since the valuation; what is left goes
    by side, a debit to 656 and a credit to 646.
  - when the run is posted after settlements dated after its date (the year-end prepared in
    January), the same correction is made at posting for each such partial: the year gets the
    valuation at the date, the following period only the difference since it.
  - a payment dated on or before the valuation date but entered after the run was posted gets
    its correction dated with the settlement, so in the valued period: that period's result
    changes after the fact, as it does for the Community's own exchange difference. Lock the
    period once the valuation is final.
  - a correction uses the run's journal and the 646 and 656 accounts recorded on the run when
    its entry was made (the entry is refused while the journal or either account is missing),
    so a later change of the company settings never makes a payment fail. When a settlement is
    undone, the correction is reversed in its own period or, past a lock date, on the day after
    it, as the Community reverses its exchange difference.
  Example (the test): 100 USD invoiced at 30.00, valued at 32.00 (gain 200 on 646), paid at
  33.00: the Community books 300 and the correction takes back 200, so the payment's period
  shows a gain of 100, 300 in all, and every receivable line ends at zero in liras and in USD.
  The valuation line carries the partner, the currency, no amount in currency and the lira
  difference; a group with differences of both signs (an invoice and a credit note, or invoices
  at rates on both sides of the valuation rate) gives one debit and one credit entry line.
  Gains and losses are booked gross: 646 and 656 lines by currency, rate and side, never netted
  between partners.
- **Undoing a settlement**: when a partial of a valued item is removed (unreconcile, by any user
  who may do so), its corrections are reversed and the share is open again; a lowering share's
  matching with the item is restored, since undoing a payment does not undo the valuation.
- **Second run** on the same date: the posted run's lines are in the book balance (and its open
  shares in the open items' amounts), so only what changed is proposed. A run is refused while a
  posted run dated after it exists (it would be counted twice).
- **Reversal**: a posted run is reversed by a reversing entry (Community reversal with cancel),
  dated on the run's date or on the reversal date given; the corrections made at posting are
  reversed with it. A run whose items were settled after it was posted is not reversed: undo
  that reconciliation first. Corrections are not reversed by hand.
- **Guards**: the draft is checked again at posting; a run whose balances changed meanwhile
  must be computed again, and a draft that is not the one the run would make now (its date,
  journal, accounts, partners, currencies or amounts, the 646 and 656 lines included) is refused:
  discard it and create it again. A posted run's entries are not reset to draft (reverse the
  run), nor is a valued invoice. On the server as in the screens, a run's status, entries and
  646/656 accounts are set by its actions only; once a run has an entry, neither the run (but
  its reversal date, while posted) nor its lines are changed, and no line is deleted. Only a
  posted run is reversed. The run and the settings warn when the company's exchange gain and loss
  accounts are not 646 and 656.
- **Menus and groups**: Invoicing > Accounting > Currency Valuation (Türkiye) lists the runs;
  the prefixes are in Invoicing > Configuration > Settings, section "Currency valuation
  (Türkiye)". Accountants (`account.group_account_user`) create, compute, post and reverse runs;
  only draft runs without a posted entry are deleted. Runs are kept per company (record rule on
  the allowed companies).

## Left open

- 7/B, inflation adjustment (VUK 298), and the valuation of securities (VUK 279) are not here.
- The automatic reversal of last period's valuation on the first day of the next period (a
  practice of some companies, ters kayıt) is not built: the open shares already make payments
  come out right.
- Partner-level netting across accounts is not done; each account is valued on its own.
- When one reconciliation settles two valued items against the same Community exchange
  difference entry, both corrections offset that entry; the result is right, only the split
  between 646 and 656 may differ from a manual entry.

## Questions for an accountant

1. Are FX advances given and received (159, 259, 340, 440) included in the valuation? (yes = as
   built, per GİB VUK 280 private rulings and Danıştay case law; configurable per company)
2. Are doubtful receivables in a currency (128, 138) valued? (no = as built)
3. Is cash in a currency (100) valued at Efektif Alış rather than Döviz Alış? (yes = as built)
4. Are payables valued at Döviz Alış too, not at Döviz Satış? (yes = as built, VUK 280)
5. Is the valuation rate the bulletin dated on the valuation day (31 December), not the
   bulletin of the previous working day? (yes = as built)
6. Are loans (300, 303, 400) valued with their partner (the bank) kept on the line? (yes)
7. When a valued item is settled, may the correction of the valuation offset the
   Community's exchange difference on 646 or 656 rather than be shown separately? (yes = as
   built)
8. Are deposits and guarantees given and taken (126, 226, 326, 426) valued? (yes = as built)
9. Should a run reverse itself automatically on the first day of the next period? (no)
10. Are long-term receivables and payables (220-236, 400-436) valued like short-term ones? (yes)
