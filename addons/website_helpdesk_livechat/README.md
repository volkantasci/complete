# Website IM Livechat Helpdesk

Auto-installed bridge pairing `website_helpdesk` with `website_livechat`.
Auto-creates Live Chat channels for enabled Helpdesk teams, syncs the **Use Live
Chat** group and **Chatbots** configuration submenu, registers Discuss `/ticket`
and `/search_tickets` commands with paginated **Load More** support, adds a
**Create Ticket** conversation header action and visitor **Open tickets**
sidebar section, supplies the `create_ticket` chatbot step and seeded **Helpdesk
Bot**, and extends `im_livechat.report.channel` with `tickets_created`.
Chatbot script saves validate every conversation path reaching **Create Ticket**
passes a **Question Email** step first (path-based, branch-aware, sequence
independent), and the ticket origin-channel read guard runs from create-values
preparation so context-provided default channels are checked too.

## License

`AGPL-3.0-only`

## Screenshots

![Discuss Live Chat floating Create Ticket popover with visitor Open tickets sidebar](../../docs/assets/website_helpdesk_livechat/11-livechat-create-ticket-popover.png)

![Seeded Helpdesk Bot script Create Ticket step modal](../../docs/assets/website_helpdesk_livechat/12-chatbot-create-ticket-step.png)
