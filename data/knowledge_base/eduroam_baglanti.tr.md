# eduroam Kurulumu: Bağlanamama, Telefon ve Windows Ayarları

- Kaynak: BŞEÜ Bilgi İşlem Daire Başkanlığı Wiki, "Eduroam bağlantısı için yardım kılavuzu" (güncelleme 10.03.2025)
- Bağlantı: https://bilgi.bilecik.edu.tr/tr/YARDIM/Eduroam
- İlgili birim: Bilgi İşlem Daire Başkanlığı
- Not: Telefon ayarlarındaki alan adları ve değerler kılavuzun ekran görüntülerinden aktarılmıştır; sertifika doğrulamasını kapatan ayar, parola güvenliği için buraya alınmamıştır. Destek: 0228 214 10 41, bilgiislem@bilecik.edu.tr.

## eduroam'a bağlanamıyorum, önce neyi kontrol etmeliyim?
Kılavuz önce iki şeyin çalıştığını kontrol etmenizi ister: "SOFRA (https://sofra.bilecik.edu.tr) sistemine kullanıcı adı ve parolanızla oturum açabiliyor musunuz?" ve "SOFRA'ya girdikten sonra, sol menüde “Kablosuz İnternet” bağlantısına giderek açılan sayfada parolanızı girip başarılı kontrol alabiliyor musunuz?" Bu ikisinde sorun yoksa telefonunuza uygun Android veya iOS adımlarını uygulayın. Elle ayar işe yaramazsa geteduroam uygulaması denenebilir: "Eğer ilk 2 maddede yazanları cihazınıza uygulamanıza rağmen bağlanamıyorsanız, bu yöntemi deneyebilirsiniz." Uygulamada kurum olarak "Bilecik Şeyh Edebali University" seçilir, "Next" denir, kullanıcı adı ve parola girilip "CONNECT TO NETWORK" düğmesine basılır; ardından çıkan izin sorusunda "İZİN VER", kayıt ekranında "KAYDET" seçilir.

## Android ve iPhone'da eduroam nasıl ayarlanır?
Android: En kolay yol, kılavuzun da önerdiği geteduroam uygulamasıdır; ayarları kendisi yapar. Kurum olarak "Bilecik Şeyh Edebali University" seçin, kullanıcı adınızı (@bilecik.edu.tr ile biten) ve parolanızı girip ağı kaydedin. Telefon elle kurulumda alan adı (domain) veya CA sertifikası soruyorsa ve ne yazacağınızdan emin değilseniz elle devam etmeyin: uygulamayı kullanın veya Bilgi İşlem Daire Başkanlığına sorun (0228 214 10 41, bilgiislem@bilecik.edu.tr). Kılavuzdaki diğer elle ayarlar: EAP yöntemi PEAP, 2. aşama kimlik doğrulaması MSCHAPV2, anonim kimlik boş.

iPhone / iPad: Ayarlar > Wi-Fi bölümünden "eduroam" ağını seçin, kullanıcı adınızı (@bilecik.edu.tr ile biten) ve parolanızı girip "Katıl" deyin. "Sertifika" ekranında "sertifika.bilecik.edu.tr" için "Güven" seçeneğine dokunun.

## Windows bilgisayarda eduroam ve sertifika kurulumu
- Kaynak: BŞEÜ Bilgi İşlem Wiki, "Güvenilir Kök Sertifikası Sunucusu" (güncelleme 27.11.2024)
- Bağlantı: https://bilgi.bilecik.edu.tr/tr/YARDIM/sertifikasunucusu
Windows'ta eduroam'a bağlanmak için temel olarak iki işlem gerekir. Önce sayfadaki bağlantıdan üniversitenin "bseuca.crt" adlı kök sertifikasını indirin: "Bu sayfada en üstteki bağlantıdan indireceğiniz sertifika, "Güvenilen Kök Sertifikaları" kısmına yüklenmelidir." Ardından eski ağ kaydını silip yeniden bağlanın: "Bilgisayarda kayıtlı olan eduroam ağ bağlantısı kaldırılmalı (Windows 10'da "unut seçeneği") ve eduroam'a yeniden bağlanılmalıdır." Sayfada Windows 7 ve Windows 10 için sertifika yükleme ve bağlanma videoları da vardır. Kök sertifika, üniversitenin ürettiği güvenlik sertifikalarını kullanan sistemlerle şifreli iletişim kurulabilmesi içindir.
