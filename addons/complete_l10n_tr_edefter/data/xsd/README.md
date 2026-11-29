# Official GİB e-Defter XSD Schemas

These 17 XML Schema files (`edefter.xsd`, `edefter_ek.xsd`, `XAdES.xsd`, `XAdESv141.xsd`,
`xmldsig-core-schema.xsd`, `xbrl-instance-2003-12-31.xsd`, `xbrl-linkbase-2003-12-31.xsd`,
`xl-2003-12-31.xsd`, `xlink-2003-12-31.xsd`, and the XBRL-GL `2006-10-25` taxonomy schemas)
are official public definitions published by the Turkish Revenue Administration
(Gelir İdaresi Başkanlığı — GİB) in the *e-Defter Paketi*
(`https://edefter.gov.tr/dosyalar/paketler/e-Defter_Paketi.zip`).

They are bundled unmodified for offline XML Schema validation of generated Yevmiye (`Y`),
Büyük Defter / Kebir (`K`), Yevmiye Beratı (`YB`), Kebir Beratı (`KB`), and Defter Raporu
Beratı (`DR`) documents via `lxml.etree.XMLSchema`.
