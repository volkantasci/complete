# complete_l10n_tr_revaluation

The valuation of foreign-currency balances at a period end (Kur Değerlemesi) for Türkiye.

## Scope

A valuation run values, at a date, every balance carried in a foreign currency on the valued
accounts (cash, cheques, banks, receivables, payables, notes, deposits, loans) at the TCMB buying
rate of `complete_l10n_tr_rates` (Döviz Alış; Efektif Alış for cash), by account, partner and
currency, and books the difference to 646 Kambiyo Kârları or 656 Kambiyo Zararları in a draft
entry for review. The valuation is matched with the open items, so a later payment's exchange
difference is counted from the valued amount. A posted run is reversed by a reversing entry.

## Use

Invoicing > Accounting > Currency Valuation (Türkiye). The valued account prefixes are in
Invoicing > Configuration > Settings, Currencies, "Currency valuation (Türkiye)". Design:
[docs/modules/l10n_tr/complete_l10n_tr_revaluation.md](../../docs/modules/l10n_tr/complete_l10n_tr_revaluation.md).

## Tests

```
make test MODULES=complete_l10n_tr_revaluation
```

In a guarded session use the podman command in
[docs/isolation.md](../../docs/isolation.md#containers) instead of `make test`.
