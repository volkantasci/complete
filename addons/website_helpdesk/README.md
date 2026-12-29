# Website Helpdesk

Auto-installed bridge pairing `helpdesk` with `website`. Provides the public
multi-team directory (`/helpdesk`), per-team cloned submission forms and
uncached confirmation page (`/your-ticket-has-been-submitted`), shared **Help**
navigation menu lifecycle with reserved-URL guard, Help Center landing and
unified search framework (`/helpdesk/<team>/knowledgebase`), live autocomplete,
and public ticket partner/attachment resolution.

The post-install team hook selects a portal-visibility team from the current
company (ordered by sequence, name, id) before provisioning a default team, and
the public ticket form strictly normalises submitted emails (rejecting invalid
addresses before any partner/ticket is created) while stripping visitor phone
and company-name values from non-internal ticket submissions.

## License

`AGPL-3.0-only`

## Screenshots

![All published support teams landing page (Desktop Light)](../../docs/assets/website_helpdesk/01-helpdesk-all-teams.png)

![Help Center landing with Articles, Community, and Courses cards](../../docs/assets/website_helpdesk/02-help-center-landing.png)

![Help Center live debounced autocomplete dropdown](../../docs/assets/website_helpdesk/03-help-center-autocomplete.png)

![Unified Help Center search results with Date, Type, and Tag filters](../../docs/assets/website_helpdesk/04-help-center-search-results.png)

![Clean empty search state with return link and fallback CTAs](../../docs/assets/website_helpdesk/05-help-center-empty-search.png)

![Public ticket submission form](../../docs/assets/website_helpdesk/06-ticket-submit-form.png)

![Uncached ticket submission confirmation page](../../docs/assets/website_helpdesk/07-ticket-submitted-thankyou.png)

![Helpdesk Team Channels and Help Center settings (Light)](../../docs/assets/website_helpdesk/08-helpdesk-team-website-settings.png)

![Helpdesk Team Channels and Help Center settings (Dark)](../../docs/assets/website_helpdesk/18-helpdesk-team-website-settings.dark.png)

![Help Center landing (Mobile 390x844)](../../docs/assets/website_helpdesk/20-help-center-landing.mobile.png)

![Help Center search results (Mobile 390x844)](../../docs/assets/website_helpdesk/21-help-center-search-results.mobile.png)

![Public ticket submission form (Mobile 390x844)](../../docs/assets/website_helpdesk/22-ticket-submit-form.mobile.png)
