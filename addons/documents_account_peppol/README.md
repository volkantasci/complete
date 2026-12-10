# Documents - Import from Peppol (`documents_account_peppol`)

Auto-installed bridge linking **Documents** (`documents`) and **PEPPOL Electronic Invoicing** (`account_peppol`).

## Capabilities

- Adds **Peppol Reception Mode** (`Receive as Bills` vs `Receive as Documents`) inside **Settings -> Invoicing -> Electronic Invoicing**, hiding the incoming purchase journal requirement when routing into Documents and revealing **Document Folder** and **Document Tags** pickers.
- Intercepts offline/proxy PEPPOL invoice imports when set to `documents`, storing incoming XML documents inside the configured Documents folder and tags with a chatter note recording the PEPPOL UUID instead of creating draft vendor bills.

## Screenshots

![Invoicing Settings displaying Peppol Reception Mode configured to Receive as Documents](../../docs/assets/documents_account_peppol/08-documents-account-peppol-settings.png)
