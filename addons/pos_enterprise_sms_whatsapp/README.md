# POS Enterprise SMS Whatsapp

Order-received and order-ready customer notifications over SMS and WhatsApp from the Preparation Display.

- **Dependencies:** `pos_restaurant`, `pos_self_order`, `pos_sms`, `whatsapp`, `pos_enterprise`
- **Auto-Install:** Yes
- **License:** AGPL-3

## Scope

- Adds a **Communication** notebook tab on the Preparation Display form with **SMS Enabled** and **WhatsApp Enabled** toggles and **Order received** / **Order is ready** template selectors.
- Ships original clean-room default SMS and WhatsApp templates bound to `pos.order`.
- Dispatches once per order on preparation creation and once per order when a line enters the second-to-last (Ready) stage, skipping orders without a customer or phone number.

## Tests

```
make test MODULES=pos_enterprise_sms_whatsapp
```
