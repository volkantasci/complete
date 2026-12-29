# Recruitment - Signature (`hr_recruitment_sign`)

Auto-installed bridge (`auto_install: True`) linking **Recruitment** (`hr_recruitment`) with **Contract - Signature** (`hr_sign`).

- **Dependencies:** `hr_recruitment`, `hr_sign`
- **License:** AGPL-3

## Capabilities

- Implies `sign.group_sign_user` for recruitment users, displays the **Signature Requests** smart button on applicant forms, and posts structured signatory summary notes in the applicant chatter.
- Adds the **Signature Request** contextual list action and wizard (`hr.recruitment.sign.document.wizard`) supporting single- and two-role templates and automatic applicant partner contact resolution.
- Pre-fills the applicant contact inside the generic **Send Signature Request** wizard via `_get_default_signer()` and transfers applicant signature requests onto the newly created Employee upon hiring.

## Screenshots

![Applicant form with Signature Requests smart button](../../docs/assets/hr_recruitment_sign/08-hr-recruitment-sign-applicant.png)

![Recruitment Signature Request modal opened from the Applicants list](../../docs/assets/hr_recruitment_sign/09-hr-recruitment-sign-wizard.png)

- The applicant **Signature Requests** smart button requires Sign User **or** Recruitment User rights (comma-separated view groups), keeps its count field and hides itself when the count is zero.
