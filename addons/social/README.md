# Social Marketing (`social`)

Clean-room AGPL-3.0-only Social Marketing application for Odoo 20 Community.

## Capabilities

- **Feed Dashboard:** Multi-column horizontal stream board (`social_stream_post_kanban_view`)
  with a sticky horizontal KPI strip (Audience, Engagement, Stories, trends, Insights links,
  and `+ Add` trigger), `Refresh` synchronization with `New content available` banner, and
  empty-state onboarding when no accounts are connected.
- **Interactive Modals:** Connect a New Account / Add a Stream dialog, Stream Post Comments
  and nested Replies dialog (with live commenting, emoji picker, image upload, like toggles,
  and edit/delete controls), and full-height Media Carousel lightbox.
- **Multi-Account Post Composer:** Unified mode and `Show all options` split-per-network mode
  with live per-network previews, live remaining-character countdowns, Emoji Picker, `@`
  mention autocomplete, reorderable image strip, scheduled first comments, immediate or
  scheduled publishing, automatic `link_tracker` UTM URL shortening, and partial-failure retry.
- **Posts Views, Campaigns, Channels & Reporting:** Kanban, Calendar (status-colored pills,
  Post Card popovers, past-date guard), List, Pivot, UTM Campaign integration (`New Post`,
  `Posts` & `Engagement` smart buttons, `Social Media` tab), Digest `Social Media Clicks`
  KPI, and Live Chat social channel intake and Discuss routing.
- **Built-in Sandbox Channels:** Ships self-contained local sandbox media definitions and
  demo data so every workflow runs interactively without external OAuth keys or vendor IAP.
- **Messaging Menu & Mentions:** The Discuss livechat tab resolves the social waiting
  channels with one elevated identifier lookup and adds them to the tab as an identifier
  membership (no OR'ed search domain); the post composer passes the selected social
  account identifiers to the mention-suggestion search under
  `selected_social_account_ids`.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/social/`:

![Feed Streams (Dark)](../../docs/assets/social/01-feed-streams-dark.png)

![Feed Streams (Mobile)](../../docs/assets/social/01-feed-streams.mobile.png)

![Feed Streams](../../docs/assets/social/01-feed-streams.png)

![Post Composer (Dark)](../../docs/assets/social/02-post-composer-dark.png)

![Post Composer](../../docs/assets/social/02-post-composer.png)

![Posts Kanban](../../docs/assets/social/03-posts-kanban.png)

![Campaign Form](../../docs/assets/social/04-campaign-form.png)
