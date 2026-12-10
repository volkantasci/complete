# Event Social (`event_social`)

Auto-installed bridge linking **Events** (`event`) and **Social Marketing** (`social`).

## Capabilities

- Extends `event.mail` and `event.type.mail` with the `social_post` notification channel (`Social Post`) and a `social.post.template` target on `template_ref` with cascade deletion when a social post template is removed.
- Rejects per-registration (`after_sub`) scheduling on social post communications via constraint validation, permitting event-relative triggers only.
- Skips and logs a warning for social post schedulers referencing templates without linked social accounts, and executes eligible schedulers via elevated privileges using `_prepare_social_post_values` and `_action_post`, updating `mail_done`, `mail_count_done`, and any linked `mail_slot_ids`.
- Grants read-only access to `social.post.template` for Event Registration Desk and Event Users (plus `social.account` read access for Event Users) through `security/ir.access.csv` so non-social event staff can view communication schedules without `AccessError`.
- Extends `event.mailTemplateReferenceField` to render a filled Material Symbol `thumb_up` icon (`.event_template_reference_social`) next to social post scheduler lines.

## Screenshots

![Event Communication tab displaying a Social Post row with filled thumb_up icon for a non-social event user](../../docs/assets/event_social/15-backend-event-social-communication.png)

![Event Communication tab displaying a Social Post row in dark mode](../../docs/assets/event_social/17-backend-event-social-communication.dark.png)
