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
  notes, deposits and guarantees in a currency, loans. Advances given or received (159 Verilen
  Sipariş Avansları, 340 Alınan Sipariş Avansları) are not money items in practice: they settle
  in goods, not in money, so they are left out by default (question 1 below).

## Choices

- **Model**: a valuation run of its own (`complete.tr.revaluation`: date, company, state
  draft / posted / reversed, the generated entry and the reversal) with one line per account,
  partner and currency (`complete.tr.revaluation.line`: amount in currency, book balance in
  liras, rate kind, rate, revalued liras, difference). "Compute" fills the lines; the rate of
  each line is editable while no entry exists, and changing it recomputes the revalued amount
  and the difference. "Create Entry" makes the draft entry in the company's exchange difference
  journal, dated on the valuation date; posting it (from the run or from the entry) posts the
  run. Groups whose difference rounds to zero are not proposed.
- **Rates**: Döviz Alış (`forex_buying`) for every valued account, Efektif Alış
  (`banknote_buying`) for the cash prefixes (default 100), from the latest TCMB bulletin dated on
  or before the valuation date (`_tr_lira_per_unit`). No bulletin or no published amount gives a
  zero rate, which the user must fill before an entry is made.
- **Valued accounts** (company setting, comma-separated prefixes; the chart pads codes to six
  digits, so prefix 120 matches 120000 and a company's own 1200001): 100, 101, 102, 103, 108;
  120, 121, 126, 127, 131, 132, 133, 135, 136; 220, 221, 226, 231, 232, 233, 235, 236; 300, 301,
  303, 304, 309; 320, 321, 326, 329, 331, 332, 333, 335, 336; 400, 401, 405, 409, 420, 421, 426,
  429, 431, 432, 433, 436. Left out: 110-118 securities (valued under VUK 279, not 280), 122,
  137, 222, 237, 322, 337, 422, 437 (rediscounts, in liras), 128, 129, 138, 139 (doubtful items
  and their provisions, question 2), 159, 340, 349 (advances), 302, 402 (deferred leasing
  costs). Cash prefixes (Efektif Alış): 100. Only lines whose currency is not the company
  currency are valued.
- **Book balance**: on an account that is not reconcilable (bank, cash, notes, loans) the sum
  of the posted lines up to the date, by account, partner and currency (balance and amount in
  currency). On a reconcilable account (120, 320, 102997, 103 ...) the open amounts (residual in
  liras and in currency) of the posted lines up to the date, so a USD invoice paid by a payment
  in liras is not valued twice.
- **Later payments come out right.** The Community books the exchange difference of a payment
  against the rate between the open item's amount in currency and its amount in liras. The run
  therefore splits each line's difference over the open items it covers (shares, kept on
  `complete.tr.revaluation.share`):
  - a share that lowers the open item's lira amount (a loss on a receivable, a gain on a
    payable) is reconciled with the item when the entry is posted (a partial in liras only, as
    the Community's own exchange difference lines are), so the item's lira residual is the
    valued amount;
  - a share that raises it (a gain on a receivable, a loss on a payable) cannot be reconciled
    with an item of the same side; it stays open with the item's currency and zero amount in
    currency, and when the item is later reconciled (payment, credit note, statement) the module
    first reconciles the share with the counterpart, in proportion to the part of the item that
    is settled. The Community then books only the difference since the valuation.
  Example (the test): 100 USD invoiced at 30.00, valued at 32.00 (gain 200 on 646), paid at
  33.00: the payment books a further gain of 100, 300 in all, and every receivable line ends at
  zero in liras and in USD.
  The valuation line on the account carries the partner, the currency, no amount in currency and
  the lira difference; a run line with shares in both directions (two invoices of one partner at
  rates on both sides of the valuation rate) gives two entry lines, one each way, so that each
  can be matched; the gain or loss goes net to 646 or 656, one line per currency and side.
- **Second run** on the same date: the posted run's lines are in the book balance (and its open
  shares in the open items' amounts), so only what changed is proposed; with no change there is
  nothing to post.
- **Reversal**: a posted run is reversed by a reversing entry (Community reversal with cancel:
  the run's partials are undone, its lines reconciled with their reversal), dated on the run's
  date by default; the run is then reversed. A run whose valued items have been reconciled since
  (paid) is not reversed: reverse the payment's reconciliation first. Reversing the run's entry
  from the entry form goes the same way.
- **Guards**: an entry is refused while a valued open item dated on or before the date has been
  reconciled with an entry dated after it (valued in January for December after a January
  payment: unreconcile the payment, post the valuation, reconcile again, so the payment's
  exchange difference is computed from the valued amount). The Community's exchange difference
  entries, which it dates at the end of the month of a past-dated payment, do not count. The draft is checked again at
  posting; a run whose balances changed meanwhile must be computed again. A posted run's entry
  is not reset to draft (reverse the run).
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

## Questions for an accountant

1. Are advances given and received (159, 340) left out of the valuation? (yes = as built)
2. Are doubtful receivables in a currency (128, 138) valued? (no = as built)
3. Is cash in a currency (100) valued at Efektif Alış rather than Döviz Alış? (yes = as built)
4. Are payables valued at Döviz Alış too, not at Döviz Satış? (yes = as built, VUK 280)
5. Is the valuation rate the bulletin dated on the valuation day (31 December), not the
   bulletin of the previous working day? (yes = as built)
6. Are loans (300, 303, 400) valued with their partner (the bank) kept on the line? (yes)
7. Should the gain and the loss of one account be shown gross (646 and 656 both) rather than
   net per account, partner and currency? (no = net, as built)
8. Are deposits and guarantees given and taken (126, 226, 326, 426) valued? (yes = as built)
9. Should a run reverse itself automatically on the first day of the next period? (no)
10. Are long-term receivables and payables (220-236, 400-436) valued like short-term ones? (yes)
