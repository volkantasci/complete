# Documents - Product (`documents_product`)

Auto-installed bridge linking **Documents** (`documents`) and **Products** (`product`).

## Capabilities

- Deduplicates and aliases `documents_product.document_product_folder` onto the single shared **Products** root folder, seeds structured product category tags, and exposes a company-scoped centralization toggle (disabled by default) in **Settings -> Documents**.
- Centralizes `product.template` and `product.product` attachments, adds **Product** and **Product Variant** searchable fields to the Documents search autocomplete dropdown, propagates replaced attachment revisions onto `product.document` records, and builds product templates (using the first image as `image_1920`) via `create_product_template()`.

## Screenshots

![Products folder displaying centralized datasheet and Product search autocomplete rows](../../docs/assets/documents_product/20-documents-product-folder-search.png)
