# Phone (`voip`)

Clean-room AGPL-3.0-only browser softphone and telephony management module for Complete (Odoo 20 Community).

## Capabilities

- Floating bottom-left softphone (`380px` desktop card, full-viewport touch overlay on mobile) accessible via Systray Phone button or `Shift+S`.
- **Recent** calls list with sticky date grouping, inline correspondence details, per-contact history drill-down, Chatter logging wizard, and prioritized **Contacts** search directory.
- **Keypad** dialer with ITU E.161 T9 matching, country flag & prefix switching, long-press `1` voicemail dialing, long-press `0` (`+`), and active-form phone auto-prefill.
- **Activities** tab displaying daily/overdue phone-call queue with red/amber urgency borders and inline `Done` / `Edit` / `Cancel` controls.
- High-contrast obsidian (`#090C13`) active-call UI with interactive **Demo Mode** simulator and RFC 3261/7118 WebSocket SIP/WebRTC Production engine, supporting Hold, Mute, DTMF Keypad, Add Call multi-session switching, Blind & Attended Transfer, browser call recording with Call Debrief playback, and Picture-in-Picture controls.
- Full **Phone** backend workspace (Calls List, Kanban, Calendar, Graph, Pivot, Form), VoIP Providers configuration, General Settings integration card, and User Preferences Phone tab.

## Scope and non-goals

Complete's Phone app is a browser softphone and telephony workspace on a **softphone-only baseline**: Demo Mode and generic RFC 3261/7118 SIP/WebSocket providers, calls, activities, recording/debrief, logging and analytics. It intentionally does **not** include Odoo's proprietary hosted Phone Service / IAP cloud PBX (paid DID numbers, Wazo hosted PBX sync, hosted IVR/queues/sounds/voicemail, Linphone QR provisioning, cloud TTS) or vendor-branded presets. Those remain out of scope by owner decision (2026-12-30), consistent with the no-IAP/no-proprietary-aggregator policy; 048 rules R45–R55, R57–R61, R63 and R64 target that hosted layer and stay out of scope, while R56/R62 shipped on this baseline. A self-hosted/open-source PBX integration would require a separate specification and owner decision.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/voip/`:

![Softphone Recent (Dark)](../../docs/assets/voip/01-softphone-recent-dark.png)

![Softphone Recent (Mobile)](../../docs/assets/voip/01-softphone-recent.mobile.png)

![Softphone Recent](../../docs/assets/voip/01-softphone-recent.png)

![Softphone Keypad](../../docs/assets/voip/02-softphone-keypad.png)

![Softphone Active Call (Dark)](../../docs/assets/voip/03-softphone-active-call-dark.png)

![Softphone Active Call (Mobile)](../../docs/assets/voip/03-softphone-active-call.mobile.png)

![Softphone Active Call](../../docs/assets/voip/03-softphone-active-call.png)

![VOIP Calls List](../../docs/assets/voip/04-voip-calls-list.png)
