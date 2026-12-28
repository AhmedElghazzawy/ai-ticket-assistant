# eduroam Setup: Connection Problems, Phones and Windows

- Source: BŞEÜ IT Department (Bilgi İşlem Daire Başkanlığı) Wiki, "Help guide for the eduroam connection" (updated 10.03.2025)
- Link: https://bilgi.bilecik.edu.tr/tr/YARDIM/Eduroam
- Responsible office: IT Department (Bilgi İşlem Daire Başkanlığı)
- Note: This is an English summary of the Turkish guide; the Turkish text is binding. Field names and values for phones are taken from the screenshots in the guide. Support: 0228 214 10 41, bilgiislem@bilecik.edu.tr.

## I cannot connect to eduroam, what should I check first?
The guide asks you to check two things first: that you can sign in to SOFRA (https://sofra.bilecik.edu.tr) with your user name and password, and that in SOFRA, under "Kablosuz İnternet" (wireless internet) in the left menu, your password check succeeds. If both work, follow the Android or iOS steps for your phone. If the manual setup does not work, you can try the geteduroam app (Android and iOS). In the app, choose "Bilecik Şeyh Edebali University" as the institution, tap "Next", enter your user name and password and tap "CONNECT TO NETWORK". Then allow the suggested network and save it.

## How do I set up eduroam on Android and iPhone?
Android: the easiest way is the geteduroam app, which the guide also suggests; it makes the settings itself. Choose "Bilecik Şeyh Edebali University" as the institution, enter your user name (ending in @bilecik.edu.tr) and password and save the network. If the phone asks for a domain or a CA certificate during manual setup and you are not sure what to enter, do not go on by hand: use the app or ask the IT Department (0228 214 10 41, bilgiislem@bilecik.edu.tr). The guide's other manual settings: EAP method PEAP, phase 2 authentication MSCHAPV2, anonymous identity empty.

iPhone / iPad: go to Settings > Wi-Fi, choose "eduroam", enter your user name (ending in @bilecik.edu.tr) and password and tap "Join". On the certificate screen, tap "Trust" for "sertifika.bilecik.edu.tr".

## Installing the certificate and eduroam on a Windows computer
- Source: BŞEÜ IT Department Wiki, "Trusted root certificate server" (updated 27.11.2024)
- Link: https://bilgi.bilecik.edu.tr/tr/YARDIM/sertifikasunucusu
Connecting to eduroam on Windows takes two basic actions. First, download the university's root certificate "bseuca.crt" from the link at the top of the page and install it under "Trusted Root Certification Authorities" ("Güvenilen Kök Sertifikaları"). Second, remove the saved eduroam network from your computer (the "forget" option in Windows 10) and connect to eduroam again. The page also has videos showing the certificate installation and connection on Windows 7 and Windows 10. The root certificate lets your computer communicate in encrypted form with systems that use security certificates issued by the university.
