# Documents - Recruitment (`documents_hr_recruitment`)

Auto-installed bridge linking **Documents - HR** (`documents_hr`) and **Recruitment** (`hr_recruitment`).

## Capabilities

- Seeds the **Recruitment** folder with status tags (**Recruitment Reserve**, **Cancelled**) and exposes company-scoped centralization toggle, folder, and tags inside **Settings -> Documents**.
- Centralizes `hr.job` and `hr.applicant` attachments, dynamically granting and revoking `view` access as recruiters and interviewers change, and shows an aggregated **Documents** smart button on Job Position forms.
- Pins **Create an Applicant** on **Recruitment** to turn binary file documents into `hr.applicant` records (copying already-linked attachments and guarding against folders or shortcuts).

## Screenshots

![Recruitment folder CV preview exposing Create an Applicant and overflow Sign actions](../../docs/assets/documents_hr_recruitment/14-documents-hr-recruitment-folder-actions.png)

![Job Position form showing aggregated Documents smart button](../../docs/assets/documents_hr_recruitment/15-documents-hr-recruitment-job-form.png)
