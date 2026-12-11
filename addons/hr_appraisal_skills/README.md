# Appraisal - Skills (`hr_appraisal_skills`)

Auto-installed bridge (`auto_install: True`) linking **Appraisals** (`hr_appraisal`) with **Skills Management** (`hr_skills`).

- **Dependencies:** `hr_appraisal`, `hr_skills`
- **Post-init hook:** `_populate_skills_for_confirmed`
- **License:** AGPL-3

## Capabilities

- Snapshots active employee skills onto `hr.appraisal.skill` records when an appraisal enters **Ongoing** state (preserving `previous_skill_level_id` and backfilling already-ongoing appraisals via `_populate_skills_for_confirmed`).
- Adds **Target Job** (`target_job_id`) gap generation with grouped Owl list rendering (`appraisal_skills_one2many`), tabular green/red **Job Target** progress comparisons, interactive **Current Goals** completion bars (`goal_progressbar`), and **Recommend Goals** links launching matching goal templates.
- Synchronizes rated changes back to the employee profile with a structured chatter diff upon marking the appraisal **Done**, and provides the company-scoped **Skills Evolution** SQL report (`hr.appraisal.skill.evolution.report`) in list, line graph, and pivot views.

## Screenshots

![Appraisal Skills tab with Target Job gaps, grouped skills, and Recommend Goals](../../docs/assets/hr_appraisal_skills/13-hr-appraisal-skills-tab.png)

![Skills Evolution grouped report](../../docs/assets/hr_appraisal_skills/14-hr-appraisal-skills-evolution-report.png)

![Appraisal Skills tab in dark mode](../../docs/assets/hr_appraisal_skills/22-hr-appraisal-skills-tab.dark.png)

![Appraisal Skills tab on mobile touch viewport](../../docs/assets/hr_appraisal_skills/25-hr-appraisal-skills-tab.mobile.png)
