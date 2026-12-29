# Knowledge

Clean-room AGPL-3 collaborative wiki, hierarchical knowledge base, and structured Item database application for Odoo 20 Community.

## Capabilities
- Split-pane workspace with resizable/collapsible left article tree (**Favorites**, **Workspace**, **Shared**, **Private**, **Templates**, **Trash**), drag-and-drop reorganization, and right-hand collapsible side panels (**Properties**, **Table of Contents**, **Inline Comments**, **Discussions/Chatter**).
- Hierarchical permission inheritance, desynchronization, sharing popover, invite wizard with HMAC guest links, and standalone Portal Knowledge webclient (`/knowledge/home`, `/knowledge/article/<id>`).
- "Visible by everyone" is a Workspace-only flag: Shared/Private articles always keep it off (including after moves), and the category-aware sidebar lists only Workspace articles to non-members while published Shared/Private articles remain readable.
- Covers are access-controlled: a user can link only a readable cover to an article (create, write, or context default), covers are readable/editable according to their linked articles or creator, and writing a cover refreshes its attachment access token.
- Rich `html_editor` extensions: `/article` global link command, **Clipboard**, **Foldable Section**, **Index**, and embedded **Item Kanban / Cards / List / Calendar** & external Odoo views, plus cross-app Form Knowledge search and Cog Menu view insertion.
- PostgreSQL full-text search configuration (`knowledge_config`) with GIN indexing, Command Palette (`?` / `$`), Version History, built-in & shared Templates Gallery, browser print PDF export, dark theme, and responsive mobile layout.
- Options dropdown "Add/Remove from Shared Templates" saves the article form before writing the gallery flag; the embedded Article Index validates its `articles` prop; the read-only embedded view opens record forms from the action's form view entry; the title plugin declares the base-container dependency for first-line editing.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/knowledge/`:

![Workspace (Dark)](../../docs/assets/knowledge/01-workspace-dark.png)

![Workspace (Mobile)](../../docs/assets/knowledge/01-workspace.mobile.png)

![Workspace](../../docs/assets/knowledge/01-workspace.png)

![TOC And Blocks](../../docs/assets/knowledge/02-toc-and-blocks.png)

![Command Powerbox](../../docs/assets/knowledge/03-command-powerbox.png)

![Template Picker](../../docs/assets/knowledge/04-template-picker.png)

![Share Popover (Dark)](../../docs/assets/knowledge/05-share-popover-dark.png)

![Sidebar (Mobile)](../../docs/assets/knowledge/06-sidebar.mobile.png)
