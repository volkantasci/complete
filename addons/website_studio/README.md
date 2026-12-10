# Website Studio (`website_studio`)

Auto-installed hidden bridge connecting **Studio** and **Website**.

## Capabilities

- Adds the **Model Pages** tab to the Studio editor menu, disabled with explanatory tooltips for abstract, transient, and SQL-view models.
- Extends `website.controller.page` creation (when `website_studio.create_page` context is active) to provision `x_studio_website_description`, generate adaptive listing and optional single-record QWeb templates with `<studio_placeholder>` substitution, optionally link a website menu entry under `/model/<slug>`, and create a read access rule for `website.website_page_controller_expose`.
- Supplies Studio JSON-RPC endpoints `/website_studio/create_form`, `/website_studio/get_forms`, `/website_studio/get_website_pages`, and `/website_studio/get_model_flags`.
- Extends the Website Form Builder sidebar with **More models...** and a **Form Access** toggle persisted on page save.

## Screenshots

![Website Studio Model Page configuration form with Published ribbon](../../docs/assets/website_studio/16-studio-model-pages-form.png)

![Public adaptive Model Page Grid/List listing](../../docs/assets/website_studio/17-studio-public-model-listing.png)
