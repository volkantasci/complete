# Studio (`web_studio`)

Complete's clean-room AGPL-3 visual application builder and customization suite for Odoo 20 Community.

Includes:
- Desktop-only Systray Studio toggle, fullscreen Studio Home Menu (`+ New App`, icon designer, custom company wallpaper), and 4-step App Creator wizard with 14-feature model scaffolding.
- Interactive visual View Editors (**Form**, **List**, **Kanban**, **Search**, **Views Overview**, plus sidebar-driven **Calendar**, **Pivot**, **Graph**, **Map**, **Gantt**, **Cohort**, and **Activity**), Undo/Redo stack, keyed XPath diff normalization, and Developer Mode XML editor.
- Multi-step Button **Approval Rules** (Studio configuration, server-side method interception, exclusive-approver enforcement, desktop Approval popover, and mobile fullscreen Approval dialog).
- Visual PDF **Report Editor** (3-layout creation, dark resizable sidebar, paper-format WYSIWYG preview, QWeb backup/diff persistence).
- **Edit Menu** hierarchy dialog and dependency-sorted `studio_customization` ZIP **Export / Import**.

Behaviour notes (Wave R1 delta):
- **Customization export (R23):** text message templates (`sms.template`) are Studio-tracked and exported with their body, language, model and name (`data/sms_template.xml`); server actions export their activity fields, due date range/type, activity user type/field name, mail-post autofollow flag and email/text-message template links by external identifier, while the activity user and partner relations are excluded.
- **Report gallery blacklist (R23):** stock, label, reception and delivery reports (including the shipping-label and shipping-docs reports of the delivery module) are kept out of the Studio report gallery.
- **Approval check (R24):** an operation with no governing approval rule is approved immediately without a write-access check; when a rule exists the write-access check on the record runs before evaluating rule domains.
- **View editor (R25):** the show-invisible marker is only applied to nodes that render an element (never to template-only `t` wrappers); the chatter tracking option for manual HTML fields only appears when the field is already tracked; field labels use a shared per-proxy accessor.
- **Report editor (R26):** elements inside the header/footer blocks or inside a standard `web.*` layout template are resolved in the shared layout context, so inserted dynamic fields and tables use the company model/path; the editor iframe hides the decorative inline SVG shapes of the external layout lines header/footer while keeping raster images.
- **Interactive editor and tours (R27):** a pending auto-click is cleared before locating its node after a view remount (a missing/ambiguous node is never replayed); report editor language buttons are matched and checked by the bilingual language name, and the report editor tours cover the language switch and inserting company/report fields.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/web_studio/`:

![Studio Home (Dark)](../../docs/assets/web_studio/01-studio-home-dark.png)

![Studio Home](../../docs/assets/web_studio/01-studio-home.png)

![Studio Form Editor (Dark)](../../docs/assets/web_studio/02-studio-form-editor-dark.png)

![Studio Form Editor](../../docs/assets/web_studio/02-studio-form-editor.png)

![Studio Views Overview](../../docs/assets/web_studio/03-studio-views-overview.png)

![Studio List Editor](../../docs/assets/web_studio/04-studio-list-editor.png)
