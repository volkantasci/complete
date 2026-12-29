# Documents - Project - Sale (`documents_project_sale`)

Auto-installed bridge linking **Documents - Project** (`documents_project`) and **Sales - Project** (`sale_project`).

## Capabilities

- Deep-clones the project template's Documents folder subtree when sales order lines instantiate a new project from `project_template_id`, and assigns the sales order customer (`partner_id`) onto the provisioned project folder.
- Ships demo data whose sale order is confirmed through the Community `_action_confirm_demo` helper so the template folder clone is exercised without sending emails.

## Screenshots

![Project form Settings tab linked to its dedicated cloned Documents workspace](../../docs/assets/documents_project/16-documents-project-form-settings.png)
