# Documents - Approvals (`documents_approvals`)

Auto-installed bridge linking **Documents** (`documents`) and **Approvals** (`approvals`).

## Capabilities

- Adds a company-scoped **Approvals** centralization toggle, target folder (defaulting to **Approvals**), and default tags inside **Settings -> Documents**, restoring the seeded folder when re-enabled.
- Centralizes `approval.request` attachments with restricted access (`access_internal="none"`, `access_via_link="view"`, requester `view` grant) while preserving Approvals' post-approval attachment deletion lock.
- Replaces the raw attachment counter with the centralized **Documents** smart button on approval requests when centralization is active.

## Screenshots

![Approval Request form displaying centralized Documents smart button and split PDF preview](../../docs/assets/documents_approvals/09-documents-approvals-request-form.png)
