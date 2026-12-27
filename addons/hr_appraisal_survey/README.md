# Appraisal - Survey (`hr_appraisal_survey`)

Auto-installed bridge (`auto_install: True`) linking **Appraisals** (`hr_appraisal`) with **Surveys** (`survey`).

- **Dependencies:** `hr_appraisal`, `survey`
- **License:** AGPL-3

## Capabilities

- Adds **Ask Feedback** header and inline guidance triggers, the **Feedbacks** (`completed / total`) smart button, and appraisal template scoping for `survey_type = 'appraisal'` questionnaires, together with seeded `360 Feedback` and `Employee Appraisal Form` templates.
- Provides the **Ask Feedback** wizard (`appraisal.ask.feedback`) with past-deadline validation, idempotent resend support, automatic internal officer To-Do activity scheduling, and **Choose Survey** (`appraisal.select.survey`) picker when multiple feedback surveys exist on an appraisal.
- Displays a dedicated simplified **360 Feedback** kanban/form management view, a **Feedback Surveys** inputs list (`See results`, `Resend`, `See Answers`), chatter completion notes (`mt_360_feedback`), and the confidentiality-enforced `/appraisal/<id>/results` summary page (blocking the appraisee with HTTP `403 Forbidden` while permitting assigned managers to inspect past-deadline responses).
- **Privacy and selector guarantees (batch 044):** the appraisee never reads the feedback survey answers or answer lines about their own appraisal, whatever appraisal group they hold (officer and manager record rules exclude the appraisee user); the **Ask Feedback** survey selector only offers active appraisal surveys that contain at least one non-page question (both the configured template path and the fallback path); `Send` validates the chosen survey first and refuses an empty survey without creating records; the officer To-Do activity is assigned to the user of the recipient's employee record (no To-Do when the recipient has no employee record or its employee has no user).

## Screenshots

![Appraisal form with Ask Feedback trigger and Feedbacks smart button](../../docs/assets/hr_appraisal_survey/15-hr-appraisal-survey-form.png)

![Ask Feedback modal wizard](../../docs/assets/hr_appraisal_survey/16-hr-appraisal-survey-ask-wizard.png)

![360 Feedback simplified surveys kanban](../../docs/assets/hr_appraisal_survey/17-hr-appraisal-survey-360-list.png)

![Feedback Surveys participation inputs list](../../docs/assets/hr_appraisal_survey/18-hr-appraisal-survey-inputs.png)

![Appraisal 360 feedback results and statistics page](../../docs/assets/hr_appraisal_survey/19-hr-appraisal-survey-results-page.png)

![Ask Feedback modal wizard on mobile touch viewport](../../docs/assets/hr_appraisal_survey/26-hr-appraisal-survey-ask-wizard.mobile.png)
