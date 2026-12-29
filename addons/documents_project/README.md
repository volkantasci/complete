# Documents - Project (`documents_project`)

Auto-installed bridge linking **Documents** (`documents`) and **Project** (`project`).

## Capabilities

- Seeds and protects the cross-company **Projects** root folder (blocking deletion, archival, and company assignment), adds **Default Project Folder** configuration in **Settings -> Documents**, and provisions dedicated child folders inheriting pinned actions for both newly created and pre-existing (active and archived) projects.
- Centralizes project and task attachments, exposes aggregated **Documents** smart buttons on `project.project` (with a **Documents Folder** field on the Settings tab) and `project.task`, registers embedded project actions, mirrors project privacy visibility and invited internal users onto folder access grants, propagates single-project customer contacts onto moved files, deep-clones folder trees when projects are copied, and archives orphaned folders upon project deletion. Folder creation on project creation can be disabled through the **Documents: disable project folder creation** setting or the `no_create_folder` context; the form smart button and card menu entry points stay hidden while the project folder is not reachable or the project has no documents.

## Screenshots

![Project form Settings tab with aggregated Documents smart button and Documents Folder selector](../../docs/assets/documents_project/16-documents-project-form-settings.png)

![Project Task form displaying Documents smart button](../../docs/assets/documents_project/17-documents-project-task-form.png)

![Dark mode Project form Settings tab with Documents smart button and Visibility controls](../../docs/assets/documents_project/23-documents-project-form.dark.png)
