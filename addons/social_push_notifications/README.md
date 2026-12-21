# Social Push Notifications (`social_push_notifications`)

Standards-based browser Web Push (RFC 8291 / RFC 8292 VAPID) for Complete
`social` and Community `website`, with zero proprietary push accounts.

## Provides

- Website push prompt settings with live permission preview, browser
  Service Worker, public VAPID/subscription endpoints and visitor push
  subscriptions.
- Social post push composer fields with live desktop notification preview,
  UTM campaign push tab/smart button and Website Visitor push filters.
- Batched scheduled delivery with resumable pagination and 404/410
  subscription pruning; inactive-visitor exclusion and merge preservation.
- Frontend assets loaded via deferred `web.assets_frontend` bundles; no
  synchronous custom bundle in the website layout.

## Dependencies

`social`, `website` (auto-install).

## Screenshots

- [Push Settings](../../docs/assets/social_push_notifications/social_push_settings.png)
- [Push Post Form](../../docs/assets/social_push_notifications/social_push_post.png)
- [Push Visitors](../../docs/assets/social_push_notifications/social_push_visitors.png)
- [Push Post Mobile](../../docs/assets/social_push_notifications/social_push_post_mobile.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
from the locked slice specification.
