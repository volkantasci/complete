# complete_l10n_tr_cheques

The cheque and note portfolio (Çek ve Senet Portföyü) of Türkiye on the uniform chart.

## Scope

Cheques and notes received from customers and given to suppliers, each followed from state to
state: received, endorsed, sent to a bank for collection or as collateral, collected in cash or
at the bank, unpaid (without funds, protested), returned; own cheques and notes given, paid and
returned. Every operation is a bordro of one or more documents that posts one entry on the
accounts of each state (101, 103, 121, 321 and 128 sub-accounts, set per company). A bordro
shows its totals by currency and its average due date and prints as a PDF; the last operation
can be reversed.

## Use

Invoicing > Cheques and Notes (Türkiye) > Portfolio, Bordros, Due Calendar, Analysis. The
accounts are under Invoicing > Configuration > Cheques and Notes (Türkiye) (the Invoicing
settings). Design:
[docs/modules/l10n_tr/complete_l10n_tr_cheques.md](../../docs/modules/l10n_tr/complete_l10n_tr_cheques.md).

## Tests

```
make test MODULES=complete_l10n_tr_cheques
```

In a guarded session use the podman command in
[docs/isolation.md](../../docs/isolation.md#containers) instead of `make test`.
