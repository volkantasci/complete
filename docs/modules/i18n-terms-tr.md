# Turkish i18n terms

One Turkish word for one English term across the Complete modules, so a user who
sees "İş Merkezi" in the Manufacturing menu sees the same word on the Shop Floor
card and in the Operations report. The accounting terms live in
[accounting-terms-tr.md](accounting-terms-tr.md) and are linked from here rather
than duplicated.

## Alignment with Odoo Community

The base vocabulary follows Odoo Community's own Turkish translation
(`mrp/i18n/tr.po`, `stock/i18n/tr.po`, `hr/i18n/tr.po`, `web/i18n/tr.po`,
`base/i18n/tr.po` and `mail/i18n/tr.po` in Odoo 20 CE) and, for accounting,
[accounting-terms-tr.md](accounting-terms-tr.md). Where Community has a word,
Complete uses it; a Community typo is corrected only in Complete text and noted
below where it affects a reused term.

Complete's clean-room modules carry their own English msgids. Turkish strings in
a `tr.po` are authored from those msgids; Odoo Community's Turkish translation is
used for terminology consistency only. No Enterprise translation text is used.

## Manufacturing and Shop Floor

| English | Türkçe | Note |
|---|---|---|
| Manufacturing | Üretim | Community `mrp` |
| Manufacturing Order (MO) | Üretim Emri | Community `mrp`; the MO/WO abbreviations stay as MO/WO in filters and chips |
| Work Order (WO) | İş Emri | Community `mrp` writes "İş Emre" in the singular (a typo) and "İş Emirleri" in the plural; Complete uses the correct "İş Emri" everywhere; "My WO" = "İş Emirlerim" |
| Work Center | İş Merkezi | Community `mrp`; the colloquial shop term *tezgah* is **not** used in the UI |
| Workcenter | İş Merkezi | One word in English code, two words in Turkish |
| Bill of Materials / Bill of Material | Ürün Reçetesi / Ürün Reçeteleri | Community `mrp` singular "Ürün Reçetesi" |
| Operation | Operasyon | Community `mrp` |
| Operations | Operasyonlar | |
| Operation Type | Operasyon Türü | Community `stock` |
| Routing | Rota | "Modify Routing" = "Rotayı Değiştir" |
| Shop Floor | Üretim Alanı | Community `mrp`; used for the menu, action, group and card labels |
| Shop Floor Application | Üretim Alanı Uygulaması | security group |
| Step | Adım | Community `web` |
| Instruction / Instructions | Talimat / Talimatlar | Step instruction text; "Instructions" field on a work order is "Talimatlar" |
| Operation Steps | Operasyon Adımları | |
| Step Template | Adım Şablonu | |
| Component | Bileşen | Community `mrp`/`stock` uses "Komponent" in some legacy strings; Complete uses the plain Turkish "Bileşen" for product components |
| Component Unit | Bileşen Birimi | |
| Consumed Materials | Tüketilen Malzemeler | |
| By-product | Yan Ürün | Community `mrp` writes "Yan ürün"; Complete capitalises the noun |
| Scrap | Hurda | Community `mrp` |
| Quantity | Miktar | |
| Unit / Units | Birim / Adet | Community `base`/`uom`: "Units" = "Adet" |
| Lot/Serial Number (Lot/SN) | Lot/Seri Numarası | Community `stock` |
| Lot/Serial | Lot/Seri | |
| Tracking Method | İzleme Yöntemi | |
| Packaging | Paketleme | Community `stock` |
| Product Label | Ürün Etiketi | |
| Lot/SN Label | Lot/Seri Etiketi | |
| Label Layout | Etiket Düzeni | |
| Barcode | Barkod | Community |
| Time Clock | Zaman Saati | timer entry on Shop Floor |
| Timer | Zamanlayıcı | |
| Duration | Süre | Community `mrp` |
| Expected Duration | Öngörülen Süre | Community `mrp` |
| Employee | Çalışan | Community `hr` |
| Operator / Operators | Operatör / Operatörler | Shop Floor user; not "kullanıcı" |
| Employee Capacity | Çalışan Kapasitesi | number of concurrent operators (help text explains it) |
| Employee Hourly Cost | Çalışan Saatlik Maliyeti | |
| Total Labor Cost | Toplam İşçilik Maliyeti | |
| Quality Check | Kalite Kontrolü | |
| Quality Control | Kalite Kontrol | Community `mrp` / module name |
| Quality Inspection Record | Kalite Denetim Kaydı | `quality.check` model description |
| Quality Inspection Control Point | Kalite Denetim Kontrol Noktası | `quality.point` model description |
| Register Production | Üretim Kaydet | step type |
| Register Consumed Materials | Tüketilen Malzemeleri Kaydet | step type |
| Take a Picture | Fotoğraf Çek | step type |
| Register By-products | Yan Ürünleri Kaydet | step type |
| Print Product Label | Ürün Etiketi Yazdır | step type |
| Print Lot/SN Label | Lot/Seri Etiketi Yazdır | step type |
| Manufacturing Overview | Üretim Genel Bakışı | action name |
| Overview | Genel Bakış | Community `mrp` |
| Workcenter Productivity Log | İş Merkezi Verimlilik Kaydı | model description |
| Work Center Usage | İş Merkezi Kullanımı | `mrp.routing.workcenter` model description |
| Work Order Steps | İş Emri Adımları | |
| Pending Steps / Failed Steps | Bekleyen Adımlar / Başarısız Adımlar | |
| Current Step / Next Step / Previous Step | Geçerli Adım / Sonraki Adım / Önceki Adım | |
| Feedback Loop | Geri Bildirim Döngüsü | |
| Shop Floor Instruction Change Proposal | Üretim Alanı Talimat Değişikliği Önerisi | model description |
| Wizard to mark as done or create back order | Tamamlandı olarak işaretleme veya ön teslimat oluşturma sihirbazı | model description |

## Shell, web client and common UI

| English | Türkçe | Note |
|---|---|---|
| Home | Ana Sayfa | browser tab title of the home menu; Community `http_routing` |
| Home menu | Ana Menü | Community `base`; title case when it names the screen |
| Previous view | Önceki görünüm | |
| Theme | Tema | Community `base` |
| Color Scheme | Renk Şeması | preference/field; "coloured" values below |
| Light / Dark / System | Açık / Koyu / Sistem | colour scheme selections |
| Find an app or menu | Uygulama veya menü bul | concise placeholder for the home-menu search |
| Find an app or menu... | Uygulama veya menü bul... | |
| TIP | İPUCU | Community `base` uses "IPUCU"; Complete writes "İPUCU" with its dotted İ |
| K (key name) | K | key names are not translated |
| — press | — tuşuna basın | palette footer; the key value follows in bold |
| on any screen to bring up this search | her ekranda bu aramayı açmak için | sentence continues the footer text |
| User | Kullanıcı | Community `base` |
| User Settings | Kullanıcı ayarları | Community `base` |
| Home Menu Configuration | Ana Menü Yapılandırması | |
| Web Enterprise | Web Kurumsal | module short description; proper name |
| Home menu, adapted top bar and colour scheme for the web client | Web istemcisi için ana menü, uyarlanmış üst çubuk ve renk şeması | module summary |
| HTTP Routing | HTTP Yönlendirme | Community `base` |
| Active | Etkin | Community `base` |
| Archived | Arşivlendi | Community |
| None | Hiçbiri | Community |
| ID | ID | Community |
| Display Name | İsim Göster | Community `base` (framework label) |
| Created by / Created on | Tarafından oluşturuldu / Oluşturuldu | Community `base` |
| Last Updated by / Last Updated on | Son Güncelleyen / Son Güncelleme | Community `base` |
| Save / Discard / Cancel / Confirm / Close | Kaydet / Sil / İptal / Onayla / Kapat | Community `web` |
| Add / Create / Remove / Delete | Ekle / Oluştur / Kaldır / Sil | Community `web` |
| Apply / Clear | Uygula / Temizle | Community `web` |
| Search / Search... | Arama / Ara... | Community `web` |
| Filters / Favorites | Filtreler / Yıldızlı | Community `web` |
| Reload Data | Verileri Yeniden Yükle | action in the Shop Floor menu; Community "Reload" = "Yeninden Yükle" is a typo |
| Install App | Uygulamayı Yükle | PWA install action |
| Back / Menu | Geri / Menü | Community `web` |
| Notes / Add Note / Log Note | Notlar / Not Ekle / Kayıt Notu | Community `mail` |
| Company | Firma | Community `base` |
| Currency | Kur | Community `base` |
| Reference / Title / Type / Format / Result | Referans / Başlık / Tip / Biçim / Sonuç | Community `web` |
| Columns / Rows / Copies | Sütunlar / Satırlar / Kopyalar | Community `web` |
| Extra Content | Ekstra İçerik | Community `web` |
| Pricelist | Fiyat Listesi | Community `product` |
| Effective / Expiration Date | Yürürlük Tarihi / Bitiş Tarihi | Community `base` |
| State | Durum | record status; "İl/Eyalet" is only for partner geography |
| Stock Move | Stok Hareketi | Community `stock` |
| Picking Type | Toplama Türü | Community `stock` |
| Operation Type | Operasyon Türü | Community `stock` |
| Source Document | Kaynak Belge | Community `stock` |
| Variant Attributes | Varyant Öznitelikleri | Community `product` |
| Product Moves (Stock Move Line) | Ürün Hareketleri (Stok Hareket Satırı) | model description; fixes the Community plural typo "Harketleri" |
| Validation / Validate | Doğrulama / Doğrula | Community `web` |
| Done / Ready / Blocked / Failed / In Progress / To Do | Yapıldı / Hazır / Engellendi / Başarısız / İşlemde / Yapılacak | Community |
| Pass / Fail | Geçti / Başarısız | quality check button labels and results |
| Urgent | Acil | Community |
| Attachment | Ek | Community `mail` |
| Preview | Önizleme | |
| Operator not found. | Operatör bulunamadı. | error messages end with a full stop |
| Work order not found. | İş emri bulunamadı. | |
| Manufacturing order not found. | Üretim emri bulunamadı. | |
| Step not found. | Adım bulunamadı. | |
| Component move not found. | Bileşen hareketi bulunamadı. | |
| Component line not found. | Bileşen satırı bulunamadı. | |
| Instruction step not found. | Talimat adımı bulunamadı. | |
| Unknown Shop Floor action: %s | Bilinmeyen Üretim Alanı işlemi: %s | placeholder stays |

## Accounting

The accounting vocabulary is in [accounting-terms-tr.md](accounting-terms-tr.md):
Journal = Yevmiye, Account = Hesap, Invoice = Fatura, Payment = Ödeme,
Fixed Asset = Duran Varlık, Tax = Vergi, Fiscal Year = Mali Yıl,
Journal Entry = Yevmiye Kaydı. Use that file for every accounting module and
copy its exact Turkish word; do not introduce a second word for the same concept.

## Product terms from the R3 final wave

Flagship apps use one Turkish name across their bridge families (see the R3 notes in
[delivery-history.md](../delivery-history.md)):

- Helpdesk = Yardım Masası, Ticket = Talep (Helpdesk Ticket = Yardım Masası Talebi);
  Team = Ekip, Stage = Aşama, Canned Response = Hazır Yanıt, SLA kept as SLA.
- Knowledge = Bilgi Birikimi, Article = Makale, Item = Öğe,
  Workspace = Çalışma Alanı, Trash = Çöp Kutusu.
- Sign = İmza, Signature Request = İmza Talebi, Signer = İmzalayan,
  Refusal = Ret.
- Documents = Belgeler, Document = Belge, Request = Talep, Folder = Klasör.
- Social = Sosyal Medya (app/menu name; the adjective stays Sosyal), Post = Gönderi, Feed = Akış, Audience = İzleyici,
  Insights = İçgörüler; Marketing Automation = Pazarlama Otomasyonu,
  Participant = Katılımcı, Trace = İz.
- Frontdesk = Resepsiyon, Visitor = Ziyaretçi; VoIP = Telefon, Call = Arama,
  Voicemail = Sesli Posta.
- WhatsApp = WhatsApp (brand kept), Template = Şablon;
  Spreadsheet = Hesap Tablosu, Dashboard = Pano, Edition = Sürüm;
  Subscription = Abonelik.

Owner terminology decisions of 2026-12-30 (applied in translation commit `81bd5d48`):
Helpdesk Ticket = **Talep** (not Bilet; all helpdesk-family Bilet inflections were
converted), Social app/menu = **Sosyal Medya** (not Sosyal Pazarlama), while
Spreadsheet = **Hesap Tablosu** and Dashboard = **Pano** stay; the finance-dashboard
summary now uses "Hesap Tablosu Panosu" instead of English "Spreadsheet Dashboard".

Credit Note resolution (owner decision 2026-12-31, applied in `0d6b270d`):

- Accounting and helpdesk surfaces use **İade Faturası**: `documents_account`,
  `helpdesk_account`, `account_accountant`, `partner_commission`, `pos_settle_due` and
  `complete_l10n_tr_revaluation`. The malformed `account_accountant` msgid was split into
  `Vendor Bill` / `Credit Note` and `complete_account_ocr` selection labels were added.
- The `hr_payroll` `credit_note` payslip flag keeps **Alacak Notu**: it is a negative
  (credit-note) payslip concept, not an accounting credit note, and stays separate.
- Odoo CE core uses "İade/Fiyat Farkı" for generic `account.move` credit notes; Complete
  uses the shorter **İade Faturası** on its own user-facing surfaces.

## Rules

- Placeholders (`%s`, `%(name)s`, `{name}`, `{{...}}`, `#{...}`), HTML/XML tags,
  line breaks and leading/trailing newlines stay as in the English msgid.
- Technical names (model names, codes, selection keys, field names in code, JWT
  claims, XML ids) are not translated; labels are.
- Translate, do not transliterate. Keep the full Turkish word (no cut words such
  as `bak.` or `tut.`), including column headings.
- The Turkish alphabet matters in labels: `İ`, `ı`, `ş`, `ğ`, `ç`, `ö`, `ü`. Write
  sentences with a capital letter and a full stop; buttons and fields in title
  case; error messages with a full stop.
- Suggestion/confirmation sentences use the polite `-in` imperative (for example
  "Kaydetmek istediğinizden emin misiniz?" is too verbose for buttons; buttons
  use the plain imperative "Kaydet").
- Odoo's English text is the source of truth for the msgid; if a msgid changes,
  the `tools/i18n_tools.py coverage` command reports the missing translation.
- Keep `Plural-Forms: nplurals=2; plural=(n != 1);` in every `tr.po` header;
  Turkish has one singular and one plural form.
- A module's README is its module description msgid; translate it in the same
  `tr.po` when the module ships one, so the Apps page is Turkish too.

## Rollout tiers

The reproducible gap inventory (`python -m tools.i18n_tools inventory`) groups
missing modules into T0 (shell/accounting/factory daily-use modules), T1 (other
user-facing apps and bridges), T2 (small bridges/demo-only/developer tools) and
excluded (modules changing in R1 batches 043/048/049). See
[i18n-rollout.md](i18n-rollout.md) for the measured numbers and the wave order.
