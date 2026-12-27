# Employee Referral (`hr_referral`)

Employee referral application on top of HR Recruitment: onboarding,
dashboard, tracked sharing, rewards, alerts, levels, friends and referral
analysis. Depends on `hr_recruitment_reports`, `website_hr_recruitment`,
`link_tracker` and `hr_recruitment`.

## Provides

- Referrals standalone app (`referrals` action path) with a welcome client
  action: onboarding carousel, hires waiting for a friend avatar, dashboard
  alerts, level progress ring and clean-room superhero lineup.
- Employee referral tracking on `hr.applicant`: referrer, referral state,
  privacy boundary for `REFERRAL_FIELDS`, stage points, notifications,
  hired-friend avatar selection and referee sharing.
- `hr.referral.points`, `hr.referral.level`, `hr.referral.friend`,
  `hr.referral.reward`, `hr.referral.alert` and `hr.referral.onboarding`
  models with six seeded levels, five seeded friends and four onboarding
  slides with original clean-room AGPL-3 SVG illustrations.
- Campaign, send-mail, send-SMS, share-link and alert-mail wizards; jobs
  Promote and Referral Campaign actions; tracked link utilities and website
  application attribution through the visitor session.
- Referral Analysis and Reward reports (graph, pivot, list, form) built on
  the composable recruitment report query layer.
- **Batch 044 delta:** the Settings **Referrals** app tile is visible to the
  recruitment-user group and the Referral Administrator group
  (`hr_referral.group_hr_referral_manager`); the job kanban **Share** menu's
  **Copy Link** row reads the job's `direct_clicks` counter and shows it next
  to the label; the dashboard and jobs kanban keep the normal web-client navbar
  and clip the background image below it; with debug mode on the dashboard
  shows the new icon-only **Restart Onboarding** control (tooltip and 180°
  hover rotation) that relaunches the onboarding flow.

## Dependencies

`hr_recruitment_reports`, `website_hr_recruitment`, `link_tracker`,
`hr_recruitment`. SMS wizards require the `sms` module when used.

## Screenshots

- [Referral Dashboard](../../docs/assets/hr_referral/referral_dashboard.png)
- [Referral Onboarding](../../docs/assets/hr_referral/referral_onboarding.png)
- [Referral Job Positions](../../docs/assets/hr_referral/referral_jobs_kanban.png)
- [Referral Job Positions Share Menu](../../docs/assets/hr_referral/referral_jobs_share_menu.png)
- [Mobile Referral Job Positions](../../docs/assets/hr_referral/referral_jobs_kanban.mobile.png)
- [Referral Settings](../../docs/assets/hr_referral/referral_settings.png)
- [My Referrals](../../docs/assets/hr_referral/referral_my_referrals.png)
- [Rewards Shop](../../docs/assets/hr_referral/referral_rewards_shop.png)
- [Referral Analysis](../../docs/assets/hr_referral/referral_analysis.png)
- [Mobile Referral Dashboard](../../docs/assets/hr_referral/referral_dashboard.mobile.png)

## Provenance

Clean-room implementation for slice 036-wave-d8-hr-referral-reports from the
slice specification (`complete-specs/slices/036-wave-d8-hr-referral-reports`).
All referral illustrations, level artwork and textures are original AGPL-3
SVGs; system typography is used instead of proprietary fonts.
