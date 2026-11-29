# Türkiye - e-Defter (XBRL-GL) (`complete_l10n_tr_edefter`)

Generates Turkish Revenue Administration (GİB) e-Defter XBRL-GL 2006-10-25 monthly packages
directly from Odoo 20 Community posted journal entries, integrating with
`complete_l10n_tr_books` gapless legal-book numbering and period locking.

## Generated Statutory Files

1. **Yevmiye Defteri (`Y`)** — `{VKN}-{YYYYMM}-Y-{PART}.xml` (`<edefter:defter>`, `entriesType=journal`)
2. **Büyük Defter / Kebir (`K`)** — `{VKN}-{YYYYMM}-K-{PART}.xml` (`<edefter:defter>`, `entriesType=ledger`)
3. **Yevmiye Beratı (`YB`)** — `{VKN}-{YYYYMM}-YB-{PART}.xml` (`<edefter:berat>`, `entriesType=journal`, 10-line 391/191/600/601/602 tax detail or `VERGI_DETAYSIZ`)
4. **Kebir Beratı (`KB`)** — `{VKN}-{YYYYMM}-KB-{PART}.xml` (`<edefter:berat>`, `entriesType=ledger`)
5. **Defter Raporu Beratı (`DR`)** — `{VKN}-{YYYYMM}-DR-{PART}.xml` (`<edefter:defterraporu>`, `entriesType=trialbalance`)
6. **GİB ZIP Bundle** — package containing all five single-XML `.zip` archives with matching filenames ready for Mali Mühür / e-İmza signing and upload to GİB Portal or any special integrator.

## Offline Verification

All five XML files are validated offline against the bundled official GİB `edefter.xsd` and
XBRL-GL 2006-10-25 schemas (`lxml.etree.XMLSchema`) as well as GİB Schematron business rules
(`edefter_yevmiye.sch`, `edefter_kebir.sch`, `edefter_berat.sch`, `edefter_rapor.sch`).
