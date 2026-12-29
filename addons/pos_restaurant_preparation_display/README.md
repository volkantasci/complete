# PoS Preparation Display Restaurant

Kitchen Display bridge linking restaurant tables and courses with Complete's Preparation Display.

- **Dependencies:** `pos_restaurant`, `pos_enterprise`
- **Auto-Install:** Yes
- **License:** AGPL-3

## Scope

- Activates the **Kitchen Display** top-level menu entry after install.
- Groups preparation cards by table and course, showing guest counts and an amber **Pending** badge for unfired courses.
- Pairs multi-card tables with shared colour tints and tracks course firing, table transfer, split-bill stage inheritance and internal-note history. When a split empties a source preparation line, the source line is kept with its stage and last-stage links cleared (it leaves the open preparation list) while the new line inherits the source stage, last stage, done flag, last-stage-change time and displays.
- Seeds a default restaurant Kitchen Display (`To cook`, `Ready`, `Completed`) when the restaurant onboarding config already exists.

## Tests

```
make test MODULES=pos_restaurant_preparation_display
```
