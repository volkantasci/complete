# Contract - Signature (`hr_sign`)

Auto-installed bridge (`auto_install: True`) linking **Employees** (`hr`) with **Sign** (`sign`).

- **Dependencies:** `hr`, `sign`
- **License:** AGPL-3

## Capabilities

- Grants HR Administrators (`hr.group_hr_manager`) implied Sign User (`sign.group_sign_user`) permissions and links deduplicated `sign.request` records across `hr.employee`, `hr.employee.public`, and `hr.version`.
- Exposes the **Signature Requests** smart button (with restricted read-only employee kanban fallback) and blocks deletion of contract versions while active or completed signature requests remain linked.
- Provides the contextual **Signature Request** wizard (`hr.contract.sign.document.wizard`) supporting single- and two-role templates, live Work/Private email resolution preview, missing-email danger toast notifications without orphan requests, single-signer HR Responsible **Sign Now** direct flow with automatic employee work-contact CC linking, and automated sending for HR Activity Plan signature steps.

## Screenshots

![Employee form with Signature Requests smart button](../../docs/assets/hr_sign/05-hr-sign-employee-form.png)

![Employee Signature Request modal with Work and Private email preview](../../docs/assets/hr_sign/06-hr-sign-wizard.png)

![Employee Signature Requests kanban view](../../docs/assets/hr_sign/07-hr-sign-requests-kanban.png)
