# eCommerce Rental (`website_sale_renting`)

Auto-installed bridge linking **Website eCommerce** (`website_sale`) and **Rental** (`sale_renting`).

## Capabilities

- Adds stored website IANA timezone configuration (`website.tz` and writable `res.config.settings.tz` placed beside Shared Customer Accounts) and injects `website_tz` into frontend session metadata.
- Filters `/shop` to rentable items when `start_date`/`end_date` or `rent_only=true` is supplied, preserves date bounds across catalog pagination links, and aggregates multi-period prices (controlled by system parameter `website_sale_renting.shop_compute_rental_price`, enabled by default).
- Renders inline `/ <duration> <unit>` pricing badges on shop cards, product pages, search autocomplete results, suggested accessories, and dynamic product filter snippets; suppresses generic base-unit lines for rentals.
- Provides daily date-range inputs and hourly pickup/return clock dropdowns (preventing same-day inverted windows), UTC offset guidance when visitor and website timezones differ, minimum-quantity end-date extension, single-period cart locking with informational tooltips, and non-hourly clock snapping into website timezone before persisting naive UTC dates.
- Exposes JSON-RPC endpoints `/rental/product/constraints` (working calendar days/hours and minimum duration), `/rental/product/availabilities` (extension hook), and `/shop/cart/update_renting` (in-place cart period editing with rollback and warning messages), plus rental date normalization on product and combo configurator routes.
- Validates rental orders prior to checkout (missing/inverted bounds, minimum quantity per line, 15-minute past-pickup grace period, and company `rental_resource_calendar_id` working alignment), restricts delivery day selection to the rental start date, ships the dynamic `s_rental_search` Website Builder snippet and shop top-bar toggle (`rental_top_opt`), and adds an optional multi-website **Website** column before **Company** on `sale_renting.rental_order_view_list`.

## Wave R1 batch 045 delta

- **R43 default dates with offset:** `/website_sale/get_combination_info` serializes default pickup and return datetimes with their UTC offset (`+00:00`) so the browser date-range picker reads the default in the visitor's timezone.
- **R44 minimum duration and message:** the minimum extra duration is `(ceil(min_qty / qty) - 1)` rental periods, taking the maximum over cart lines; the picker disables return dates on or before the minimum return date; the validation message names affected products and says the selected period is too short for the ordered quantity.
- **R45 regression coverage:** the default end already extends by `(minimum_quantity - 1)` periods; A38 covers the default period and the shorter-period error.

No new screenshots were added for this delta; baseline captures remain.

## Screenshots

![Storefront catalog displaying rental and subscription suffixes with header date filter](../../docs/assets/website_sale_renting/01-shop-rental-sub-catalog.png)

![Filtered catalog restricted to rentable items with aggregated multi-day pricing](../../docs/assets/website_sale_renting/02-shop-rental-filtered.png)

![Daily rental product page with Rental Period date selector and UTC offset hint](../../docs/assets/website_sale_renting/03-product-rental-daily.png)

![Hourly rental product page with Pickup time and Return time dropdowns](../../docs/assets/website_sale_renting/04-product-rental-hourly.png)

![Shopping cart with editable Rental period panel and live subtotal calculation](../../docs/assets/website_sale_renting/05-cart-rental-period.png)

![Checkout summary showing read-only rental period range](../../docs/assets/website_sale_renting/06-checkout-rental-summary.png)

![Website settings showing the Timezone selector left of Shared Customer Accounts](../../docs/assets/website_sale_renting/11-backend-website-timezone-setting.png)

![Mobile storefront catalog with full-width rental date bar](../../docs/assets/website_sale_renting/18-shop-rental-sub-catalog.mobile.png)

![Mobile daily rental product page with stacked date inputs](../../docs/assets/website_sale_renting/19-product-rental-daily.mobile.png)

![Mobile shopping cart with stacked rental period controls](../../docs/assets/website_sale_renting/21-cart-rental-period.mobile.png)
