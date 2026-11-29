# Complete Helpdesk AI Assistant

AI ticket triage and customer reply drafting bridge between `complete_ai_gateway`
and OCA `helpdesk_mgmt`.

## Features

- **AI Triage**: Analyzes ticket description and chatter via `/api/olg/1/chat`,
  records a triage summary, suggests priority/category/team (filling unset fields),
  and prepares an editable customer draft reply.
- **Send Draft Reply**: Posts the reviewed draft directly to the ticket thread.
- **AI Assistant**: Opens the interactive `complete.ai.assistant.wizard` pre-linked
  to the ticket.
