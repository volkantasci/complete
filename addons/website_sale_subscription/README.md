# eCommerce Subscription (`website_sale_subscription`)

Auto-installed bridge linking **Website eCommerce** (`website_sale`) and **Subscriptions** (`sale_subscription`).

## Capabilities

- Replaces the default product price header on recurring products with a responsive multi-plan radio table (normalizing service rates to the shortest billing period with floored integer savings badges), a single-plan inline heading, or a **Buy Once** plus recurring delivery-schedule selector (`Deliver every ...`) for `allow_one_time_sale` consumables.
- Enforces single-plan cart locking (`sale.order.plan_id`), isolates one-time purchases of recurring-capable products from recurring-only items, suppresses quick reorder on recurring order lines, hides the Add to Cart button with a warning notice when a visitor opens an incompatible plan, and validates that recurring optional products share at least one billing plan.
- Propagates the cart's locked `plan_id` on `/shop`, `/shop/cart/add`, product configurator payloads (`locked_plan_id`), and `CartService` requests; appends billing-cycle phrasing across catalog cards, autocomplete results, dynamic filter snippets, cart lines, and checkout summaries; exposes `is_subscription` in payment view values; and includes client QWeb templates (`SubscriptionPricingTableSelect`, `donation.recurrenceSelect`).
- Seeds the unpublished, tax-exempt `website_sale_subscription.product_recurring_donation` template with generic Monthly and Yearly pricings exposed through `/shop/donation/info` and the patched `DonationSnippet` selector, preserving custom donation unit prices on cart lines.
- Switches `/my/subscriptions/<order_id>` portal requests to the subscription's `assigned_website_id`, extends partner fiscal-position recomputation domains to active website subscriptions, refreshes fiscal positions and taxes when reopening churned subscriptions via `set_open()`, adds an optional **Website** column to `sale_subscription.sale_subscription_view_list`, and appends optional subscription status badge, recurring total, recurring plan, and MRR columns to `website_sale.sale_order_list_view_ecommerce`.

## Wave R1 batch 045 delta

- **R46 recurring donation helper:** the seeded donation product's pricelist rules are created by the idempotent `_create_recurring_donation_rules` / `_ensure_recurring_donation_pricings` helper called from data; the monthly and yearly fixed 1.0 rules target one product without a pricelist and record no-update data keys; company-bound plans are skipped.
- **R47 daily plan option:** the plan table accepts a `day` billing unit (365 days per year and the `day` unit label) while the plan selection still offers week, month and year.
- **R48 template compile regression:** the one-time sale server template compiles with no warning under the template-warning logger; no production template change.

No new screenshots were added for this delta; baseline captures remain.

## Screenshots

![Multi-plan service subscription product page with normalized unit rate and savings badge](../../docs/assets/website_sale_subscription/07-product-subscription-plans.png)

![Consumable subscription product page offering Buy Once alongside recurring deliveries](../../docs/assets/website_sale_subscription/08-product-subscription-one-time.png)

![Shopping cart line displaying active subscription billing cycle](../../docs/assets/website_sale_subscription/09-cart-subscription-summary.png)

![Incompatible recurring product hiding Add to Cart behind a warning alert](../../docs/assets/website_sale_subscription/10-product-subscription-incompatible.png)

![Mobile view of the multi-plan subscription selector table](../../docs/assets/website_sale_subscription/20-product-subscription-plans.mobile.png)
