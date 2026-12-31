# Turkish accounting terms

The Turkish translations of the accounting modules in `oca/` (see
[accounting.md](accounting.md)) use the terms below, so that one thing has one name across all
modules. They follow Community's own Turkish translation (`account/i18n/tr.po`, `l10n_tr`)
and the uniform chart of accounts (Tekdüzen Hesap Planı). Where Community's word is ambiguous,
the table says which word these modules use and why.

## Ledger and entries

| English | Türkçe |
|---|---|
| Journal | Yevmiye |
| Journal Entry / Entries | Yevmiye Kaydı / Yevmiye Kayıtları |
| Journal Item / Items | Yevmiye Kalemi / Yevmiye Kalemleri |
| Account / Accounts | Hesap / Hesaplar |
| Chart of Accounts | Hesap Planı |
| Account group (uniform chart class, group) | Hesap Grubu (sınıf, grup) |
| Ledger account (three-digit account) | Defteri Kebir Hesabı |
| Debit / Credit | Borç / Alacak |
| Balance | Bakiye |
| Initial Balance | Başlangıç Bakiyesi |
| Ending Balance | Kapanış Bakiyesi |
| Period Balance | Dönem Bakiyesi |
| Cumulative balance | Kümülatif Bakiye |
| Accounting Date | Muhasebe Tarihi |
| Posted / Draft / Cancelled | Onaylanmış / Taslak / İptal Edildi |
| Label | Etiket |
| Reference | Referans |
| Entry template (recurring entry) | Yevmiye Kaydı Şablonu |
| Unaffected earnings (current year result) | Dağıtılmamış Kâr/Zarar |
| Suspense Account | Geçici Hesap |

## Reports

| English | Türkçe |
|---|---|
| General Ledger | Defteri Kebir |
| Journal Ledger | Yevmiye Defteri |
| Trial Balance | Mizan |
| Open Items | Açık Kalemler |
| Aged Partner Balance | Yaşlandırılmış Cari Bakiye |
| Partner Ledger | Cari Hesap Defteri |
| Partner Statement / Statement of Account | Cari Hesap Ekstresi |
| Activity statement / Outstanding statement | Hareket Ekstresi / Açık Bakiye Ekstresi |
| Tax Report / VAT Report | Vergi Raporu / KDV Raporu |
| Taxes Balance | Vergi Bakiyeleri |
| Hierarchy level | Hiyerarşi Seviyesi |
| KPI | KPI (Temel Performans Göstergesi) |
| Budget | Bütçe |
| Report template | Rapor Şablonu |
| Print / Export | Yazdır / Dışa Aktar |

## Bank, receivables and payments

| English | Türkçe |
|---|---|
| Bank / Cash | Banka / Kasa |
| Bank Account | Banka Hesabı |
| Bank Statement / Statements | Banka Hesap Ekstresi / Ekstreleri |
| Statement line | Ekstre Satırı |
| Import a Statement File | Hesap Ekstresi Dosyası İçe Aktar |
| Reconcile / Reconciliation | Mutabakat Yap / Mutabakat |
| Reconciliation model | Mutabakat Modeli |
| To Check / Checked | Kontrol Edilecek / Kontrol Edildi |
| Write-off | Kayıttan Düşme |
| Matching | Eşleştirme |
| Customer / Vendor | Müşteri / Tedarikçi |
| Partner | Cari (İş Ortağı in Community's base texts) |
| Receivable / Payable | Alacak / Borç |
| Invoice / Bill / Credit Note | Fatura / Tedarikçi Faturası / İade Faturası |

> Owner decision 2026-12-31: `Credit Note` = **İade Faturası** on accounting/helpdesk
> surfaces; the `hr_payroll` credit-note payslip flag keeps **Alacak Notu** (a separate payroll
> concept). Applied in commit `0d6b270d`.
| Due Date | Vade Tarihi |
| Residual / Outstanding amount | Kalan Tutar / Açık Tutar |
| Payment | Ödeme |
| Collection (inbound payment) | Tahsilat |
| Payment Order | Ödeme Emri |
| Debit Order (collection order) | Tahsilat Emri |
| Payment Mode / Payment Method | Ödeme Şekli / Ödeme Yöntemi |
| Credit Control / Dunning | Alacak Takibi / İhtar |
| Dunning level / policy | İhtar Seviyesi / Alacak Takip Politikası |
| Balance confirmation | Mutabakat Mektubu |

## Assets, closing and controls

| English | Türkçe |
|---|---|
| Fixed Asset / Assets | Duran Varlık / Duran Varlıklar |
| Asset Profile | Duran Varlık Profili |
| Depreciation | Amortisman |
| Depreciation Board | Amortisman Tablosu |
| Salvage value | Hurda Değeri |
| Disposal | Elden Çıkarma |
| Fiscal Year / Years | Mali Yıl / Mali Yıllar |
| Defined Fiscal Years | Tanımlı Mali Yıllar |
| Fiscal year closing | Mali Yıl Kapanışı |
| Opening / Closing entry | Açılış / Kapanış Kaydı |
| Lock Date | Kilit Tarihi |
| Date Range | Tarih Aralığı |
| Period | Dönem |
| Currency | Para Birimi (Community uses Kur; these modules keep Kur for rates only) |
| Currency Rate / Exchange rate | Döviz Kuru |
| Exchange Difference | Kur Farkı |
| Rate provider | Kur Sağlayıcı |
| Tax / Taxes | Vergi / Vergiler |
| Company | Firma (as in Community) |

## Groups and menus

| English | Türkçe |
|---|---|
| Accounting | Muhasebe |
| Invoicing | Faturalama |
| Auditor | Denetçi |
| Billing and Bank Journals | Faturalama ve Banka Yevmiyeleri |
| Full Accounting | Tam Muhasebe |
| Accounting Tags | Muhasebe Etiketleri |
| Settings / Configuration | Ayarlar / Yapılandırma |

## Further terms

Chosen while translating; the same word is used in every module.

| English | Türkçe |
|---|---|
| Fiscal Position | Mali Koşul (Community's plural is Mali Koşullar) |
| Tax base / Base amount | Matrah / Matrah Tutarı |
| Tax Return | Vergi Beyannamesi |
| Accumulated depreciation | Birikmiş Amortisman |
| Degressive / Linear | Azalan / Doğrusal |
| Prorata temporis | Kıst Amortisman (Prorata Temporis) |
| Credit control run / line / communication | Alacak Takibi Çalıştırması / Satırı / Yazışması |
| Reminder | Hatırlatma |
| Overdue | Vadesi Geçmiş |
| Payment promise | Ödeme Taahhüdü |
| Payment communication | Açıklama |
| Execution date (payment) | Ödeme Gerçekleştirme Tarihi |
| Sheet mapping / Mapping | Sayfa Eşlemesi / Eşleme |
| Hard lock date | Kesin Kilit Tarihi |
| Adviser | Danışman |
| Current year earnings | Dönem Kâr/Zararı |
| Equity | Özkaynaklar |
| Dashboard | Pano |
| Aging bucket | Vade Grubu |
| Un-reconciled | Mutabakatsız |
| Manual / Manually | Manuel / Manuel Olarak (as in Community) |
| Contact | Kontak (as in Community) |
| Purchase | Satınalma (as in Community) |
| Not reconciled | Mutabakatsız |
| Revert / Reset reconciliation | Mutabakatı Geri Al |
| Amount in currency | Dövizli Tutar |
| Target moves (all / posted) | Hedef Kayıtlar |
| Cash register | Kasa |
| Base Debit / Base Credit / Base Balance | Borç Matrahı / Alacak Matrahı / Matrah Bakiyesi |
| Credit Lines (credit control) | Alacak Takibi Satırları |
| Entries (journal entries, plain) | Yevmiye Kayıtları |
| Anglo-Saxon accounting | Anglo-Sakson Muhasebe |
| Domain (record filter) | Filtre (Koşul where the text already says Filter, e.g. Filter Type Domain = Filtre Türü Koşulu) |
| Due date | Vade Tarihi |
| Start date / End date | Başlangıç Tarihi / Bitiş Tarihi |
| Balance in currency (Ending / Initial / Cumulative) | Kapanış / Başlangıç / Kümülatif Bakiyesi (Döviz) |

## Framework texts

Texts that come from Community's own modules (fields every record has, the activity and message
fields) use Community's Turkish word for word, looked up by the exact English text in
`mail/i18n/tr.po` and `base/i18n/tr.po`, so one English text has one Turkish text in all modules:
ID is `ID`; Display Name is `İsim Göster`; Created by is `Tarafından oluşturuldu`; Created on is
`Oluşturuldu`; Last Updated on is `Son Güncelleme`; Active is `Etkin`; Archived is `Arşivlendi`;
None is `Hiçbiri`; View is `Görüntüle`; Number is `Numara`; Action Needed is `Aksiyon Gerekiyor`;
Activity Exception Decoration is `Etkinlik İstisna Dekorasyonu`; Message Delivery error is
`Mesaj Teslim hatası`. Where Community's text translates a product name (Material Symbols), the
name stays. The overdue status text uses the glossary's `Vadesi Geçmiş`.

## Rules

- Placeholders (`%s`, `%(name)s`, `{name}`), HTML tags and line breaks stay as in the source.
- Technical names (model names, codes, field names in code) are not translated.
- Translate; do not transliterate.
- Write words in full: no cut words such as `bak.` or `tut.` (column headings included).
