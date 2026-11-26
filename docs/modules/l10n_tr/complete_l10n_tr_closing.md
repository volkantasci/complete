# complete_l10n_tr_closing: year-end closing entries of Türkiye

The entries an accountant posts at the end of a year under the uniform chart (Tekdüzen Hesap
Planı) of the Muhasebe Sistemi Uygulama Genel Tebliği (MSUGT), on the Community chart `tr`
(six-digit ledgers such as 690000, 590000). Each entry is generated as a draft for review and
posted by the user; nothing is posted silently. Built on the ported OCA module
`account_fiscal_year_closing` as a closing template for Türkiye.

## What the regulation asks, and the six steps

| # | Step (Turkish) | Entry | Date |
|---|---|---|---|
| 1 | Maliyet hesaplarının yansıtılması (7/A) | Each cost group 71 to 78 goes through its reflection account (711 ... 781) to the account the MSUGT names, then the cost and the reflection accounts are closed against each other | last day |
| 2 | Gelir tablosu hesaplarının kapatılması | Every account of the groups 60 to 68 is closed to 690 Dönem Kârı veya Zararı | last day |
| 3 | Vergi karşılığı ve dönem net kârı | 691 debit, 370 credit for the tax provision the user enters; 690 and 691 closed, the remainder to 692 Dönem Net Kârı veya Zararı | last day |
| 4 | Dönem net kârının bilançoya aktarılması | 692 to 590 Dönem Net Kârı (profit) or 591 Dönem Net Zararı (loss) | last day |
| 5 | Kapanış kaydı | Every balance sheet account closed with its cumulative balance, by partner on reconcilable accounts and by currency | last day |
| 6 | Açılış kaydı | The mirror of the posted closing entry; 591 opens as 580 Geçmiş Yıllar Zararları | first day of next year |

Default targets of the reflection (editable per company, menu Configuration > Fiscal Year
Closing > Cost Reflection Rules (7/A)): 71, 72, 73 through 711, 721, 731 to 151 Yarı Mamuller -
Üretim; 74 through 741 to 622 Satılan Hizmet Maliyeti; 75 through 751 to 630; 76 through 761 to
631; 77 (and the chart's payroll accounts 702) through 771 to 632; 78 through 781 to 660 Kısa
Vadeli Borçlanma Giderleri; 700 and 701 (bağlantı and yansıtma of a separate cost ledger) close
against each other with no target. The amount reflected is the cost group's balance plus the
reflection account's balance, so reflections already posted during the year (monthly) are not
counted twice.

## Choices

- **Model**: the closing template "Türkiye year-end closing (7/A)" (chart `tr`) holds one move
  configuration per step. The module adds a step field and a step state to the OCA configuration
  and computes the lines itself; the OCA buttons Calculate, Recalculate and Confirm are hidden on
  a Turkish closing and each step row has Generate, Review, Post, Discard and Reverse. OCA hooks
  extended (by inheritance, oca/ untouched): `_prepare_config` (copies the step),
  `moves_create` (Turkish steps refuse the OCA path), `button_calculate`/`button_recalculate`/
  `button_post` (refused on a Turkish closing), `button_cancel` (only with no step left), an
  `ondelete` check (a closing with posted entries or reversals is never deleted), and
  `account.move._post`.
- **Posting anywhere**: the checks and follow-up of a step live in `account.move._post`, so a
  step's draft posted from the entry form or a bulk Post, and a step's reversal posted from the
  entry, get the same order checks, the opening's reconciliation and the closing's state.
  Ordinary entries are not looked at (no query unless the move, or the move it reverses, belongs
  to a fiscal year closing); the steps are looked up with sudo, and posting or reversing a
  Turkish step's entry is refused to anyone who is not an accounting administrator, the only
  group the OCA closing models allow (a superuser environment, such as a scheduled action, is
  let through). An entry of a step that is already reversed is not
  reversed a second time. The override calls `super()` first-hand and does not depend on the
  order of other `_post` overrides (complete_l10n_tr_books numbers entries after `super()`).
- **Order**: a step refuses to generate or post while an earlier step is not posted (or found
  nothing to close and still finds nothing). A step refuses to be reversed while a later step is
  generated; the closing and opening steps of a year also while a later year's Turkish closing
  has a step generated (decision: the next year's steps are built on this opening, so they are
  reversed first). For the same reason no step of a year generates or posts while the previous
  year's Turkish closing (not cancelled) has its opening entry unposted; the message names that
  entry and its date. A previous-year Turkish closing that was created but never run blocks the
  next year in the same way; cancel it if the year is not closed in Odoo. Cancelled closings and
  other companies' closings do not block. A step's posted entry is reset to draft from the entry
  form only when it could be reversed (same checks), so the drafts of two steps never exist at
  the same time and a bulk Post never meets an order it cannot resolve; like posting and
  reversing, resetting a step's entry to draft is refused to anyone who is not an accounting
  administrator.
- **Second run**: a step whose entry is generated or posted refuses to run again for the same
  year. After a reversal (a posted reversing entry on the same date) it may be generated again;
  the old entry and its reversal stay in the Yevmiye Defteri as the audit trail. A draft can be
  discarded and generated again. One closing per company and year (OCA constraint). The step
  row is locked (`FOR UPDATE NOWAIT`) while it runs, so two users cannot run it at once. A
  cancelled closing runs no step.
- **Stale drafts**: the lines a step generated are fingerprinted; at posting they are computed
  again and a draft whose balances changed meanwhile is refused (discard and generate again),
  to the precision of the company currency (and of the line currency for amounts in currency).
  Manual edits of the draft (labels, a split) do not count. The tax provision is read-only once
  the tax step is generated. With the template's draft check (on by default), posting a step's
  draft is refused, as its generation is, while another draft entry is dated in the year: posted
  later, that entry would change the balances the step closed.
- **Nothing to close**: a step that finds no balance creates no entry and counts as done.
- **Balances**: steps 1 to 4 use the posted lines of the year; step 5 uses the cumulative posted
  balances up to the last day and refuses when an account of classes 6 or 7 still has a balance,
  naming entries posted into the year after the earlier steps, or an earlier year not closed.
  Accounts are found by code prefix in the company (read `with_company`), so a company's own
  sub-accounts are included; a target is the lowest code of its prefix (690000). A foreign
  currency left on a partner with a zero balance in liras still gets a closing line (zero debit
  and credit, the amount in currency) and its mirror.
- **Reconciliation**: after the opening entry is posted, each closing line on a reconcilable
  account is reconciled with its opening mirror, so open items keep showing the original
  invoices. Reversing the opening entry undoes that first, and is refused when an opening line
  is reconciled with any other entry.
- **Menu**: Invoicing > Accounting > Year-end Closing (Türkiye), beside the OCA "Fiscal year
  closings" menu; it opens the same closings, filtered on the Turkish template.

## Differences from the dispatch

- **590 at the opening**: the MSUGT moves the period's net loss (591) to 580 in the following
  period, but the net profit (590) is distributed or left to 570 Geçmiş Yıllar Kârları only by
  the general assembly's decision. The opening entry therefore opens 590 as 590 by default; a
  checkbox on the closing ("Move last year's profit to 570 at the opening") does the transfer for
  a company whose practice is to do it at once.
- **Six steps**: the closing entry and the opening entry are separate steps.

## Left open

- 7/B (groups 790 to 799): not supported; a balance on them stops step 1 with a message that
  says so, whatever the reflection rules (a rule made for 79 does not let them through).
- 697 and 698 (inflation adjustment): closed by their own rules first; a balance stops step 2.
- Off-balance (class 9, nazım hesaplar): Odoo keeps them out of mixed entries; not in steps 5, 6.
- Netting of 370 against 371 (prepaid tax), the profit distribution, and the first opening entry
  of a company coming from another ledger are not built.
- One target per reflection rule: a split (for example 730 partly to 152 or 620) is posted by
  hand through the reflection account before step 1, which then reflects only the rest.

## Screens

The Turkish demo company, current year, steps run on the demo data in the test's transaction
(`TR1_SCREENS=1`, tag `complete_l10n_tr_closing_screens`).

| Screen | Light | Dark |
|---|---|---|
| The closing of the year with its steps | [light](../../assets/l10n_tr/20-closing-steps.png) | [dark](../../assets/l10n_tr/20-closing-steps-dark.png) |
| A generated draft entry (tax step) for review | [light](../../assets/l10n_tr/21-draft-entry.png) | [dark](../../assets/l10n_tr/21-draft-entry-dark.png) |
| The cost reflection rules (7/A) | [light](../../assets/l10n_tr/22-reflection-rules.png) | [dark](../../assets/l10n_tr/22-reflection-rules-dark.png) |
