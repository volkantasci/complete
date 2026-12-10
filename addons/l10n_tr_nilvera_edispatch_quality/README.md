# Türkiye - e-Irsaliye Receipt Response (`l10n_tr_nilvera_edispatch_quality`)

Clean-room Odoo 20.0 AGPL-3 auto-install bridge connecting `l10n_tr_nilvera_edispatch` with `quality_control`.

## Features

- Seeds the **e-Response - Unit Count** (`unit_count`) quality test type restricted to Turkish incoming Receipt control points evaluated per Operation.
- Adds shared counted-quantity models (`l10n_tr.edispatch.count.mixin`, `l10n_tr.edispatch.response.line`, and transient `l10n_tr.edispatch.count.line`) with live accepted/missing/excess calculation, over-rejection and mandatory rejection-reason guards, demand snapshotting frozen once inspected, and move quantity synchronization on pass/fail.
- Extends the Quality Control Point form, Quality Check form (**e-Response - Unit Count** tab), Quality Check Wizard modal (inline count table plus **Pass** / **Fail** footer controls), and Turkish Stock Picking form (**Send Dispatch Response**, **Nilvera Response Status** with inline sync button, and **e-Response Number** under **e-Dispatch**).
- Generates 16-character GİB response serial numbers in `Europe/Istanbul` time, builds full-acceptance (`AcceptAll`) or detailed `DespatchAnswerLines` JSON payloads, registers missing 3-letter series automatically on Nilvera code `3009` with one retry, handles HTTP `409` idempotently, and archives JSON/XML/PDF response documents on the transfer and chatter.
- Includes two 12-hour scheduled jobs polling Nilvera status for incoming receipts and succeeded outgoing deliveries.

## License

`AGPL-3.0-only`
