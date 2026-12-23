# Kiko — World Anime Telegram Bot

## ZIP tarkibi
- `bot.py` — to'liq bot kodi.
- `requirements.txt` — kerakli Python kutubxonalari.
- `.env.example` — muhit o'zgaruvchilari namunasi.
- `render.yaml` — Render Web Service sozlamasi.

## Anime ro'yxati va tafsilotlari
`Barcha animelar` va `Sevimlilar` ro'yxatlarida anime nomi, to'liq janri va qismlar soni ko'rinadi. Anime ochilganda tavsif, kod, janr, yil, til, ko'rishlar va mavjud fasllar chiqadi. Poster yuborilmasa ham matnli tafsilotlar ko'rsatiladi.

## Fasllar bilan ishlash (YANGI)
- Admin panel → Anime → `🎞 Qism qo'shish` → anime kodini yuboring.
- Bot `1-fasl`, `2-fasl` kabi mavjud fasllarni chiqaradi. `➕ Fasl qo'shish` har bosilganda navbatdagi faslni yaratadi.
- Faslni tanlagach, shu fasl qismlarini yuklaysiz. Har bir faslning qism raqami 1 dan boshlanadi.
- Tomoshabinga faqat kamida bitta qismi bor fasllar ko'rinadi. Masalan, 2-faslga hali video joylanmagan bo'lsa, u anime sahifasida chiqmaydi.
- Eski bazadagi barcha qismlar avtomatik 1-faslga o'tadi; mavjud videolar va anime ma'lumotlari o'chmaydi.

## Qulayliklar (YANGI)
- **Anime qo'shishda:** tavsif bosqichida 4 ta tayyor tavsif tugmasi (1–4), yil bosqichida `????` tugmasi, til bosqichida `🇺🇿 O'zbek tili` tugmasi. Xohlasangiz, o'zingiz yozishingiz ham mumkin.
- **Foydalanuvchi uchun:** anime ochilganda `⚡ Barcha qismlarni ketma-ket` tugmasi — barcha qismlar tartib bilan yuboriladi.
- Tayyor tavsiflar matnini `bot.py` boshidagi `DESC_PRESETS` ro'yxatida o'zgartirish mumkin.

## Eski botdan yangi botga ko'chirish
Telegram `file_id` faqat uni bergan botda ishlaydi. Shuning uchun:
- **Janr, tavsif, yil, til, fasllar va qismlar ro'yxati** — oddiy backup orqali tiklanadi. 2-fasl qismlari backupdan keyin ham 2-fasl bo'lib qoladi.
- **Video va posterlar** — maxfiy kanal orqali ko'chiriladi. Har bir video tegi anime kodi, fasl raqami va qism raqamini saqlaydi; yangi bot videoni aynan shu fasl/qismga o'rnatadi.

Bir xil `bot.py` ikkala botda ham ishlatiladi.

### Qadamlar
1. Maxfiy kanal yarating va **ikkala botni ham** shu kanalga ADMIN qiling.
2. **Eski botda** (shu yangi `bot.py` bilan, eski token va eski baza): `🛠 Admin panel → 📦 Backup yaratish` — `.db` faylni saqlang.
3. Eski botda: `🔁 Media ko'chirish → 🗄 Kanalni belgilash` (kanalni yuboring yoki undan post forward qiling) → `📤 Eksport → ▶️ Boshlash`. Bot barcha video va posterlarni kanalga yuboradi (progress ko'rinadi, to'xtatish va davom ettirish mumkin).
4. **Yangi botda** (yangi token): `♻️ Backup tiklash` — `.db` faylni yuboring (faqat bot egasi).
5. Yangi botda: `🔁 Media ko'chirish → 🗄 Kanalni belgilash` (shu kanal) → `🔎 Kanaldan avtomatik o'qish → ▶️ Boshidan boshlash`.
   Telegram botga boshqa botning kanal postlarini ko'rsatmaydi, shuning uchun yangi bot postlarni `message_id` bo'yicha o'z chatingizga forward qilib, o'zining `file_id` sini oladi va postni o'chirib turadi (1 post ≈ 1 soniya). To'xtatib, keyin davom ettirish mumkin. Kanalda «Restrict saving content» o'chiq bo'lishi kerak.
6. Skanerlash tugagach yangi bot media'larni o'rnatadi. Holat `🔁 Media ko'chirish` menyusida ko'rinadi (masalan `🎞 Qismlar: 147/147`). Hammasi tayyor bo'lganda bot xabar beradi.

### Muhim eslatmalar
- Tartib muhim emas: agar media backup tiklanishidan oldin kelsa, bot uni saqlab turadi va backup tiklangach o'zi o'rnatadi.
- Yangi bot importni faqat **yoqilgan** bo'lsa va kanal **belgilangan** bo'lsa qabul qiladi.
- Zaxira yo'l: yangi bot import paytida o'chiq bo'lgan bo'lsa, kanaldagi postlarni (Ctrl+A → Forward) yangi botning shaxsiy chatiga forward qiling — admin forward qilgan postlar ham o'rnatiladi.
- Kanal postlari izohidagi `KIKOMEDIA|v1|...` yoki `KIKOMEDIA|v2|...` qatorini o'chirmang — anime kodi, fasl va qism joylashuvi shu qatordan o'qiladi. Eski v1 teglar 1-fasl deb qabul qilinadi.
- Ko'chirish tugagach kanaldagi postlarni xohlasangiz o'chirib tashlashingiz mumkin (lekin kerak bo'lib qolishi mumkin, shoshilmang).
- Backup `.db` fayli Python 3.11+ talab qiladi.

## Tasodifiy post
Admin panel → `🎲 Kunlik tasodifiy post`: 4, 8, 12, 16 yoki 20 ta anime/kun. Har bir post uchun 09:00–22:59 oralig'ida alohida, takrorlanmaydigan vaqt tanlanadi.

## VIP xarid qilish
VIP tarifini tanlagach, foydalanuvchi to'lov usulini tanlaydi: balansdan to'lash yoki kartaga o'tkazib chek yuborish. Balans tanlansa, pul faqat balansda tarif narxiga yetarli mablag' bo'lganda yechiladi; yetarli bo'lmasa xarid bajarilmaydi.

## MongoDB (ma'lumotlar Render'da yo'qolmasligi uchun)
Bot bazasini (`bot.db`) MongoDB Atlas'da saqlab turadi:
- ishga tushganda oxirgi nusxa Mongo'dan yuklanadi;
- baza o'zgarsa, har 30 soniyada Mongo'ga yangilanadi;
- deploy/restart paytida oxirgi marta saqlanadi.
Mongo'ga ulanib bo'lmasa, bot ma'lumotni yo'qotmaslik uchun ataylab to'xtaydi va qayta urinadi.

### Sozlash
1. mongodb.com/atlas da bepul **M0** klaster yarating.
2. **Database Access** → foydalanuvchi yarating (login va parol). Parolda `@ : / ?` kabi belgilar bo'lmasin.
3. **Network Access** → `Add IP Address` → `Allow access from anywhere` (`0.0.0.0/0`). Render Free'da doimiy IP yo'q.
4. **Connect → Drivers** dan havolani oling (`mongodb+srv://...`), `<password>` o'rniga parolni yozing.
5. Render → servis → **Environment** → `MONGO_URI` qo'shing → saqlang va deploy qiling.
6. Logda `Baza Mongo'ga saqlandi` yozuvi chiqsa, tayyor.

### Birinchi marta
Mongo bo'sh bo'lgani uchun bot bo'sh baza bilan boshlanadi. Eski `.db` backup bo'lsa: `♻️ Backup tiklash` — fayl 30 soniya ichida Mongo'ga ham yoziladi va shundan keyin deploylar ma'lumotni saqlab qoladi.

### Eslatma
Mongo'da nusxa bor bo'lsa, ishga tushganda u mahalliy faylning ustidan yoziladi. Bir xil `MONGO_URI` ni ikkita ishlayotgan botga bermang.

## Render
Build: `pip install -r requirements.txt`
Start: `python bot.py`

Environment Variables:
- `BOT_TOKEN` — BotFather tokeni.
- `ADMIN_IDS` — bot egasining Telegram ID raqami.
- `DB_PATH` — `bot.db`.
- `TIMEZONE` — `Asia/Tashkent`.
- `MONGO_URI` — MongoDB Atlas ulanish havolasi (yuqoridagi MongoDB bo'limiga qarang). Berilmasa, bot faqat mahalliy SQLite bilan ishlaydi.
- `MONGO_DB` — `kiko` (ixtiyoriy).

Botni majburiy guruh va post kanaliga kerakli admin huquqlari bilan qo'shing. Join requestlarni olish uchun bot maxfiy guruhda administrator bo'lishi va taklif so'rovlarini boshqarish huquqiga ega bo'lishi kerak. Render Free uxlab qolishi mumkin. `MONGO_URI` berilmasa, mahalliy SQLite fayli deploy/restartda yo'qoladi; `MONGO_URI` bilan esa baza Mongo'da saqlanadi. Baribir vaqti-vaqti bilan admin paneldan backup olib qo'ying.
