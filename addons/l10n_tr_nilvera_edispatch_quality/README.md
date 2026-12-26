# Türkiye - e-Irsaliye Receipt Response (`l10n_tr_nilvera_edispatch_quality`)

Clean-room Odoo 20.0 AGPL-3 auto-install bridge connecting `l10n_tr_nilvera_edispatch` with `quality_control`.

## Features

- Seeds the **e-Response - Unit Count** (`unit_count`) quality test type restricted to Turkish incoming Receipt control points evaluated per Operation.
- Adds shared counted-quantity models (`l10n_tr.edispatch.count.mixin`, `l10n_tr.edispatch.response.line`, and transient `l10n_tr.edispatch.count.line`) with live accepted/missing/excess calculation, over-rejection and mandatory rejection-reason guards, demand snapshotting frozen once inspected, and move quantity synchronization on pass/fail.
- Extends the Quality Control Point form, Quality Check form (**e-Response - Unit Count** tab), Quality Check Wizard modal (inline count table plus **Pass** / **Fail** footer controls), and Turkish Stock Picking form (**Send Dispatch Response**, **Nilvera Response Status** with inline sync button, and **e-Response Number** under **e-Dispatch**).
- Generates 16-character GİB response serial numbers in `Europe/Istanbul` time, builds full-acceptance (`AcceptAll`) or detailed `DespatchAnswerLines` JSON payloads, registers missing 3-letter series automatically on Nilvera code `3009` with one retry, handles HTTP `409` idempotently, and archives JSON/XML/PDF response documents on the transfer and chatter.
- **Per-line settlement of document-answered responses:** when a status poll reports the document-answered code, the module downloads the answer XML on the same purchase or sale channel and compares it with the e-Dispatch XML. Shipped despatch lines contribute their line id, delivered quantity and unit code; answer receipt lines contribute rejected plus short quantities per referenced line (received quantities are ignored). An answer is accepted when there are no shipped lines, when the referenced line-id set differs from the shipped set, when a refused quantity uses a different unit code, or when any shipped line's refused total is below its delivered quantity at **Product Unit** precision; only a fully refused answer with matching line ids and units is rejected. If the e-Dispatch XML is absent or the answer cannot be fetched, the status is left unchanged and the next poll retries; settled responses fetch and attach the signed documents once.
- **Waiting responses can be sent again:** besides not-supplied, unknown and error, a Turkish incoming transfer whose Unit Count checks are all completed and that otherwise satisfies the readiness rules is eligible to resend while its response is waiting. Payload, serial and duplicate-submission handling are unchanged.
- **Response status presentation:** on Turkish transfers, the **Nilvera Response Status** row sits in the left form column directly below **Operation Type** with the refresh icon inline. Incoming transfers hide the row only while the status is not supplied *and* the transfer is not ready; outgoing transfers show it once their Nilvera send status succeeded. The form badge maps not supplied to muted, sent to informational, waiting/unknown to warning, accepted/accepted-automatically to success, and error/rejected to danger. The Transfers list gains an optional, hidden-by-default **Nilvera Response Status** badge column after the Nilvera send-status column, shown only for Turkish records: success for accepted/accepted-automatically, danger for rejected/error, warning for sent/waiting/unknown, and muted for not supplied. The status field stays read-only.
- Includes two 12-hour scheduled jobs polling Nilvera status for incoming receipts and succeeded outgoing deliveries.

## Screenshots

| View | Capture |
| --- | --- |
| Quality Control Point (**e-Response - Unit Count**) | ![Quality Control Point](../../docs/assets/l10n_tr_nilvera_edispatch_quality/01-quality-point-unit-count.png) |
| Quality Check (**e-Response - Unit Count** tab) | ![Quality Check Unit Count Tab](../../docs/assets/l10n_tr_nilvera_edispatch_quality/02-quality-check-unit-count-tab.png) |
| Quality Check Wizard modal | ![Quality Check Wizard](../../docs/assets/l10n_tr_nilvera_edispatch_quality/03-quality-check-wizard-unit-count.png) |
| Ready receipt with **Send Dispatch Response**; the ready not-supplied row is now shown | ![Receipt Ready to Send Response](../../docs/assets/l10n_tr_nilvera_edispatch_quality/04-picking-ready-send-response.png) |
| Waiting receipt with left-column response row, sync icon and **e-Response Number** | ![Receipt Response Status and Serial](../../docs/assets/l10n_tr_nilvera_edispatch_quality/05-picking-response-status-and-serial.png) |
| Wait-ready receipt: **Response Waiting** badge plus **Send Dispatch Response** | ![Receipt Waiting Ready](../../docs/assets/l10n_tr_nilvera_edispatch_quality/06-picking-waiting-ready.png) |
| Same wait-ready receipt on mobile | ![Receipt Waiting Ready Mobile](../../docs/assets/l10n_tr_nilvera_edispatch_quality/06-picking-waiting-ready.mobile.png) |
| Same wait-ready receipt in dark mode | ![Receipt Waiting Ready Dark](../../docs/assets/l10n_tr_nilvera_edispatch_quality/06-picking-waiting-ready.dark.png) |
| Turkish Transfers list with the response-status column hidden by default | ![Transfers List](../../docs/assets/l10n_tr_nilvera_edispatch_quality/07-transfers-list.png) |
| Transfers list on mobile | ![Transfers List Mobile](../../docs/assets/l10n_tr_nilvera_edispatch_quality/07-transfers-list.mobile.png) |
| Transfers list in dark mode | ![Transfers List Dark](../../docs/assets/l10n_tr_nilvera_edispatch_quality/07-transfers-list.dark.png) |
| Transfers list with the optional **Nilvera Response Status** column enabled | ![Transfers List Response Column](../../docs/assets/l10n_tr_nilvera_edispatch_quality/07-transfers-list-response-column.png) |

The Nilvera captures are produced on demand by the guarded `tests/test_screens.py` suite; the normal test run skips it. Run it against a database with `web_enterprise` for the dark scheme and mount a writable shots folder (the Odoo container user must be able to write it):

```bash
podman compose -f docker/compose.yaml run --rm -e R1042_SCREENS=1 \
    -v /tmp/nilvera-shots:/mnt/shots odoo \
    odoo -d test_042_shots -i l10n_tr_nilvera_edispatch_quality,web_enterprise \
    --test-tags l10n_tr_nilvera_edispatch_quality_screens \
    --screenshots /mnt/shots --stop-after-init
```

Copy the generated `*.png` files from the shots folder into `docs/assets/l10n_tr_nilvera_edispatch_quality/`.

## License

`AGPL-3.0-only`
