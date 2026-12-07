# Track A-UX Clean-Room Applications Guide (Wave B: `014`–`018`)

All five **Wave B** slices (10 AGPL-3.0-only modules) were built under the **Track A-UX (Pragmatic Visual & UX Parity Clean Room)** workflow documented in [process.md](../process.md). Each slice was specified by an isolated Analyst session, implemented blind against the approved behavioural spec and screenshots, verified side-by-side by an isolated Verifier session across desktop light (`1600×900`), desktop dark (`1600×900`), and mobile touch (`390×844`), and verified by `provenance_check` (`ratio <= 0.05`, `longest_run < 5`).

> Zero vendor upsell links, licensing banners, or proprietary IAP dependencies are shipped. External telephony, social, and messaging services include built-in local **Sandbox / Demo** modes alongside direct standard-protocol backends.

## Summary Matrix

| Slice | Module(s) | Scenarios | Overlap Ratio | Longest Run | Merge Commit | Provenance |
|---|---|---:|---:|---:|---|---|
| `014-appointment` | `appointment` | `12/12` PASS | `0.0464` | `3` | `1012db4` | [appointment.yaml](../../provenance/appointment.yaml) |
| `015-voip` | `voip` | `12/12` PASS | `0.0459` | `4` | `3e8f7ed` | [voip.yaml](../../provenance/voip.yaml) |
| `016-social` | `social` | `10/10` PASS | `0.0449` | `4` | `cc6c798` / `e748aae` | [social.yaml](../../provenance/social.yaml) |
| `017-frontdesk-whatsapp` | `frontdesk`, `whatsapp` | `26/26` PASS | `0.0382` / `0.0470` | `2` / `3` | `95f2a76` / `1657594` | [frontdesk.yaml](../../provenance/frontdesk.yaml), [whatsapp.yaml](../../provenance/whatsapp.yaml) |
| `018-consolidation-sepa` | `complete_consolidation`, `account_batch_payment`, `account_direct_debit`, `account_sepa_direct_debit`, `payment_sepa_direct_debit` | `22/22` PASS | `0.0300` / `0.0058` / `0.0100` / `0.0461` / `0.0190` | `3` / `1` / `1` / `3` / `1` | `ee86e67` | [complete_consolidation.yaml](../../provenance/complete_consolidation.yaml), [account_batch_payment.yaml](../../provenance/account_batch_payment.yaml), [account_direct_debit.yaml](../../provenance/account_direct_debit.yaml), [account_sepa_direct_debit.yaml](../../provenance/account_sepa_direct_debit.yaml), [payment_sepa_direct_debit.yaml](../../provenance/payment_sepa_direct_debit.yaml) |

---

## 1. Appointments (`appointment` — Slice `014-appointment`)

Online scheduling, staff/resource capacity booking, Calendar share links, and customer portal bookings ([module README](../../addons/appointment/README.md)).

- **Appointment Types:** Weekly recurring schedules, date-bounded schedules, one-shot flexible slots, and personal Calendar Links for users or physical resources.
- **Availability Engine:** Timezone-aware slot calculation, staff conflict detection, resource capacity/shareability, symmetric linked-resource combinations, arrival congestion caps, and auto-confirmation rules.
- **Calendar & Editor Integration:** Short links (`/book/<short_code>`), Calendar `Share` dropdown, `Booking Pages` sidebar, interactive drag-to-pick `Time Slots` mode, and `/Appointment` HTML editor command.
- **Public & Portal Routes:** `/appointment` directory, multi-step booking flow, `/calendar/view/<token>` reschedule/cancel/video view, and `/my/appointments`.
- **Views & Reporting:** Staff & Resource Gantt views with status popover (`Booked`, `Check In`, `No Show`), `Add Closing Day`, Bookings Pivot/Graph, Answer Breakdown, and Ratings.

## 2. Phone / VoIP (`voip` — Slice `015-voip`)

Floating browser softphone widget and backend telephony workspace ([module README](../../addons/voip/README.md)).

- **Systray Softphone:** `380px` floating desktop card and full-viewport mobile touch overlay toggled from the Systray button or `Shift+S`.
- **Tabs & Dialer:** **Recent** sticky-grouped calls with per-contact drill-down and Chatter logging, **Contacts** directory, **Keypad** with ITU E.161 T9 search, country prefix selector, voicemail/international long-press, and **Activities** call queue with overdue visual states.
- **Active Call Engine:** High-contrast dark active-call UI with built-in **Demo Mode** simulator and RFC 3261/7118 WebSocket SIP/WebRTC engine supporting Hold, Mute, DTMF, multi-session Add Call, Blind/Attended Transfer, browser recording with Call Debrief playback, and Picture-in-Picture.
- **Backend Views:** Calls (List, Kanban, Calendar, Graph, Pivot, Form), VoIP Providers, General Settings integration card, and User Preferences Phone tab.

## 3. Social Marketing (`social` — Slice `016-social`)

Multi-column live social stream board, multi-network post composer, and campaign analytics ([module README](../../addons/social/README.md)).

- **Feed Dashboard:** Horizontal stream board (`social_stream_post_kanban_view`) with sticky KPI strip (Audience, Engagement, Stories), live `Refresh` with new-content notice, and onboarding state.
- **Interactive Modals:** Account/Stream connection dialog, nested Comments & Replies modal (comment, emoji picker, image attach, like, edit/delete), and full-height Media Carousel lightbox.
- **Post Composer:** Unified and split-per-network editing modes, live previews, remaining-character counters, emoji picker, `@` mention autocomplete, reorderable image strip, scheduled first comment, UTM link shortening via `link_tracker`, and partial-failure retry.
- **Built-in Sandbox Channels:** Ships self-contained local sandbox media definitions and demo streams requiring no external OAuth keys.

## 4. Frontdesk & WhatsApp (`frontdesk`, `whatsapp` — Slice `017-frontdesk-whatsapp`)

### Frontdesk (`frontdesk`)
Reception station management and public self-check-in kiosk ([module README](../../addons/frontdesk/README.md)).

- **Backend & Views:** Station configuration, visitor check-in tracking across 7 views (List, Form, Kanban, Graph, Pivot, Calendar, Gantt), printable PDF visitor badges, automatic checkout, and host Discuss/Email alerts with Time Off leave checks.
- **Kiosk & Mobile QR:** Standalone public kiosk and mobile QR self-check-in flow supporting both light and dark themes.

### WhatsApp Messaging (`whatsapp`)
WhatsApp Business integration supporting both direct Meta Cloud Graph API v23.0 and built-in local Sandbox mode ([module README](../../addons/whatsapp/README.md)).

- **Templates & Previews:** Positional and named variables, interactive templates, live chat-bubble preview dialog, approval workflow, and relative-URL warning banner.
- **Messaging & Discuss:** Single and batch record composers, HMAC-SHA256 webhook verification, opt-out blocklist, Server Actions, Chatter integration, and dedicated Discuss `WhatsApp` tab with green avatar badges, last-message excerpts, double-tick read indicators, and `MEMBERS` (`WHATSAPP USER`) sidebar category.

## 5. Multi-Company Consolidation & SEPA Direct Debit (Slice `018-consolidation-sepa`)

Delivered as five modular AGPL-3.0-only addons built directly on Odoo 20 Community primitives (with four manifest compatibility names in `tools/check_manifests.py`):

| Addon | Key Models / Routes | README |
|---|---|---|
| `complete_consolidation` | Owl 3 `account_report` client action (Balance Sheet, P&L, Trial Balance, General Ledger), `account.report.horizontal.group` + `.rule` (`By Company`, `Ledger`), SQL `account.move.line.cta_value`, loop-free inter-company invoice-to-bill mirror automation, `/complete_consolidation/export/{xlsx,pdf}` | [README](../../addons/complete_consolidation/README.md) |
| `account_batch_payment` | `account.batch.payment`, `account.batch.error.wizard(.line)`, `account.create.batch.error.wizard`, `BATCH/IN/` & `BATCH/OUT/` sequences, QWeb summary PDF, `is_matched` bank-statement reconciliation tracking | [README](../../addons/account_batch_payment/README.md) |
| `account_direct_debit` | `account.direct.debit.mandate` (`draft`/`active`/`cancelled`/`revoked`/`closed`), `account.mandate.send.wizard` (rendered Jinja/QWeb + QWeb PDF), multi-company trusted bank `RedirectWarning`, one-off auto-close, 30-day deduplicated expiry cron, Register Payment banners | [README](../../addons/account_direct_debit/README.md) |
| `account_sepa_direct_debit` | Pure-Python EPC AT-02 Mod 97-10 Creditor ID validator, ISO 20022 `pain.008.001.08` & `pain.008.001.02` XML builder with EPC Latin transliteration, `CORE` (8-week refund) & `B2B` (company-only) PDFs, 36-month dormancy expiry, 5-day first-collection amber banner, automated customer pre-notifications, journal dashboard pending counter | [README](../../addons/account_sepa_direct_debit/README.md) |
| `payment_sepa_direct_debit` | Replaces Community `to_buy=True` stub `payment.payment_provider_sepa_direct_debit`, EUR-only & SEPA-zone guards, Live Creditor ID + IBAN journal checks, `POST /payment/sepa_direct_debit/set_mandate` JSON-RPC endpoint, inline IBAN portal checkout, saved formatted-IBAN `payment.token`, token auto-archival on close/revoke, statement-line confirmation cron | [README](../../addons/payment_sepa_direct_debit/README.md) |

### Testing Locally

```bash
# Static gates (ruff, pytest, headers, manifests, sources, provenance, docs links)
make gate

# Fast test run against the local complete_tpl_tr template DB
make test-fast MODULES=complete_consolidation,account_batch_payment,account_direct_debit,account_sepa_direct_debit,payment_sepa_direct_debit

# Refresh template DB after updating base/OCA modules
.venv/bin/python -m tools.dev_runner template-tr --rebuild
```

Back to the [roadmap](../roadmap.md) or [README](../../README.md).
