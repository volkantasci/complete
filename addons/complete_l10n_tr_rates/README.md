# complete_l10n_tr_rates

The daily indicative exchange rates of the Central Bank of the Republic of Türkiye (TCMB).

## Scope

A rate provider "Central Bank of the Republic of Türkiye (TCMB)" for the OCA currency rate
update. Every bulletin is stored with the four amounts of each currency (forex buying and
selling, banknote buying and selling); the amount the company chooses feeds the Community
currency rates, dated the bulletin's day or the day after, through the lira for a company in
another currency.

## Use

Invoicing > Configuration > Accounting > Currency Rates Providers: add the TCMB provider and use
"Update Rates Now" for a range of days. The bulletins and their rates are under Invoicing >
Configuration > Accounting > TCMB Bulletins and TCMB Rates; the rate kind and the day are in the
Invoicing settings (Currencies). Design:
[docs/modules/l10n_tr/complete_l10n_tr_rates.md](../../docs/modules/l10n_tr/complete_l10n_tr_rates.md).

## Tests

```
make test MODULES=complete_l10n_tr_rates
```

In a guarded session use the podman command in
[docs/isolation.md](../../docs/isolation.md#containers) instead of `make test`.
