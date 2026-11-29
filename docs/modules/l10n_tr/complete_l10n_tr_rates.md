# complete_l10n_tr_rates: the indicative rates of the Central Bank of Türkiye (TCMB)

The daily bulletin of indicative exchange rates (gösterge niteliğindeki kurlar) of the Türkiye
Cumhuriyet Merkez Bankası, loaded into Odoo: every bulletin is kept as published, with the four
amounts of each currency, and one of them feeds the Community currency rates of each company. A
provider "Central Bank of the Republic of Türkiye (TCMB)" (key `TR_TCMB`) for the ported OCA
module `currency_rate_update`, extended from this module (oca/ untouched).

## What the regulation and the practice ask

- **The source.** The TCMB announces each working day at 15:30 the bulletin of indicative rates:
  for each currency the forex buying and selling rates (döviz alış, döviz satış) and the banknote
  buying and selling rates (efektif alış, efektif satış), each the price in liras of `Unit` units
  (100 for the yen). Days without a bulletin (weekends, public holidays) have no file.
- **Valuation of transactions.** Tax practice values a document in foreign currency at the TCMB
  forex buying rate (VAT on imports and foreign-currency invoices; VUK valuation of receivables
  and payables). Since the bulletin of a day is only known that afternoon, the bulletin dated D is
  applied to the transactions of D+1 and of the days until the next bulletin: a document is
  valued at the rate announced on the last working day before its date.
- **Year-end valuation (VUK art. 280).** Foreign currency balances are valued at the buying rate
  the TCMB announces on the valuation day; cash in foreign currency (banknotes) at the banknote
  buying rate. The valuation module (`complete_l10n_tr_revaluation`) reads the stored bulletins
  for that, so all four amounts are kept, not only the one that feeds Odoo's rates.

## Choices

- **Storage (the shared rates contract).** `l10n.tr.tcmb.bulletin`: one record per bulletin, not
  per company (the bulletin is public): date printed (`Tarih`), number (`Bulten_No`). Its lines
  `l10n.tr.tcmb.rate`: currency, unit, the four amounts exactly as published (digits 16, 6),
  0.0 where the bulletin gives none (XDR has no banknote rates). Currencies the database does
  not know are not stored. `_tr_lira_per_unit(currency, date, kind)` gives the price of one unit
  from the latest bulletin dated on or before the date (1.0 for the lira, 0.0 when nothing is
  published); it does not apply the day setting below.
- **Loading a day again** rewrites its bulletin as the file now publishes it: the number and the
  amounts are the file's, and the line of a currency the file no longer holds is removed. A
  Community rate written earlier from that line stays (as after a change of the settings below)
  and is deleted by hand.
- **Which amount feeds Odoo** (company field `tr_tcmb_rate_kind`): forex buying (Döviz Alış)
  by default, the rate the tax practice names; forex selling, banknote buying or banknote selling
  on request. A currency whose chosen amount is 0.0 gets no rate that day (it keeps the last).
- **Which day** (company field `tr_tcmb_rate_day`): default **next day**: a document of date X
  is valued at the bulletin of the last working day before X, so Monday's documents use Friday's
  bulletin and a holiday's documents the bulletin of the last working day before it. **Same day**
  values the documents of D at the bulletin dated D, for a company that books the day's documents
  after 15:30. Odoo 20 converts a document of date X at the latest rate dated strictly before X
  (`res.currency._get_rates`), so "next day" writes the Community rate under the bulletin's own
  date D and "same day" under D-1 (the rate list then shows Monday's bulletin on Sunday).
- **Community rate.** `res.currency.rate.rate` is the number of units of the currency per one
  unit of the company currency. A lira company: rate = unit / amount (1 USD = 50.5531 TRY gives
  1 / 50.5531; 100 JPY = 31.6512 TRY gives 1 / 0.316512). A company in another currency gets its
  rates through the lira: with C its currency, rate(X) = (TRY per C) / (TRY per X) and
  rate(TRY) = TRY per C, all at the chosen kind; when the bulletin has no amount for C the
  bulletin gives that company nothing.
- **Fetching.** The day's file `https://www.tcmb.gov.tr/kurlar/YYYYMM/DDMMYYYY.xml` for each day
  of the range, `today.xml` for today, today being the date in Türkiye (Europe/Istanbul), not
  the user's timezone; the file is stored under the date it prints. A 404 is a day without a
  bulletin: skipped, the last rates carry. A file answered with 200 that is not a bulletin (an
  error page, a non-finite or negative amount) is reported on the provider's chatter and
  skipped; the other days of the range still load. Other HTTP errors stop the run and are
  posted on the provider's chatter by the OCA mechanism, as is a bulletin without an amount of
  the chosen kind for the company currency. A range is fetched day by day within the one
  request, one download per day, so a long range takes as long. Parsing with `lxml` without
  entity expansion or network access.
- **Changing the settings.** Changing the rate kind or the day does not rewrite the rates
  already written: earlier Community rates stay until their range is loaded again with "Update
  Rates Now" (the bulletins are stored, so a reload gives the same amounts). A reload after
  switching to "same day" writes under D-1, so a rate written earlier under D stays and is
  deleted by hand.
- **Companies and branches.** Odoo keeps rates on the root company: a provider's rates are
  written for its company, and a branch converts with its parent's rates.
- **Access.** Every user reads the bulletins; accountants cannot change them. The screens are
  read-only for everyone, administrators included: a published amount is corrected by loading
  the day again, never typed in. The access rules let administrators create, change and delete
  bulletins through the server (the provider writes with superuser rights), and an
  administrator may delete a bulletin from the list.
- **Ranges.** The OCA "Update Rates Now" wizard on the provider (from date, to date) loads the
  bulletins of a range of days; the dates of the wizard are bulletin dates. The scheduled update
  (OCA cron) remembers the last bulletin date loaded, so with "same day" the following run starts
  the day after that bulletin, not after the rate date.
- **Screens.** Invoicing > Configuration > Accounting > TCMB Bulletins (list, form with the
  rates, search by date and currency) and > TCMB Rates (one line per currency and day), next to
  the OCA "Currency Rates Providers". The rate kind and the day are in Invoicing > Configuration >
  Settings > Currencies, under the OCA automatic rates setting, and on the provider form when the
  provider is TCMB.

## Test fixtures

`tests/data/tcmb_25112026.xml` is the bulletin of 25.11.2026 as read by the coordinator (USD,
EUR, JPY) with XDR added in the real file's form (empty banknote elements). The files for 20, 23
and 24 November 2026 are **made-up test fixtures** with invented amounts, marked so in a comment;
21 and 22 November answer 404 in the tests as they do at the TCMB. The files carry the project's
licence header in place of the XML declaration (the header check needs it on the first lines); a
test reads the 25 November file with the declaration put back, as the TCMB serves it.

## Left open

- The Community rate of the half-day bulletins before a religious holiday follows the same rule;
  nothing special is done.
- Cross rates of the bulletin (`CrossRateUSD`, `CrossRateOther`) are not stored.
- XDR is not a Community currency: its rates are stored only where the user created it.

## Questions for an accountant

1. Is a document valued at the forex buying rate of the last working day before its date (the
   default "next day")?
2. Is the forex buying rate (Döviz Alış) the right default for every document, sales and purchases
   alike?
3. Should purchases in foreign currency use the forex selling rate (Döviz Satış) instead?
4. Is cash in foreign currency valued at the year end at the banknote buying rate (Efektif Alış)?
5. Should a document dated on a working day after 15:30 still use the previous day's bulletin?
6. Should a company whose currency is not the lira take its rates from the TCMB at all?

## Screens

Taken on demand by `tests/test_screens.py` (`TR2_SCREENS=1`, tag
`complete_l10n_tr_rates_screens`): the Turkish demo company, the recorded bulletins of 20 to 25
November 2026 loaded through the provider with the fetch patched, inside the test's transaction.
Screen `30-tcmb-rates`: Invoicing > Configuration > Accounting > TCMB Rates.
