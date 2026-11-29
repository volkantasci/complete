# complete_l10n_tr_closing

The year-end entries of Türkiye on the uniform chart, step by step.

## Scope

A closing template for the Turkish chart on the OCA fiscal year closing, with six steps that
each make a draft entry for review: reflection of the cost accounts (7/A), closing of the
income statement to 690, tax provision and net result, transfer to 590 or 591, the closing
entry and the opening entry. Each step is posted, discarded or reversed on its own.

## Use

Invoicing > Accounting > Year-end Closing (Türkiye). The cost reflection rules are under
Invoicing > Configuration > Fiscal Year Closing > Cost Reflection Rules (7/A). Design:
[docs/modules/l10n_tr/complete_l10n_tr_closing.md](../../docs/modules/l10n_tr/complete_l10n_tr_closing.md).

## Tests

```
make test MODULES=complete_l10n_tr_closing
```

In a guarded session use the podman command in
[docs/isolation.md](../../docs/isolation.md#containers) instead of `make test`.
