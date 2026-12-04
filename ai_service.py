"""
MARS ELEKTRON TEXNIKA MCHJ - Sun'iy intellekt (Google Gemini AI + Semantik NLP) xizmati.
Mijozlar yozgan har qanday xabarning ma'no-mazmuni va niyatini (intent)
sheva, so'zlashuv uslubi, qisqartmalar, dialekt va imlo xatolariga qaramay chuqur tahlil qilib,
botning aniq standart buyruqlariga (intents) aylantirib beradi.
"""
import os
import sys
import json
import re
import time
import socket
import urllib.request
import urllib.error

# Windows tizimida IPv6 DNS kechikishlarini oldini olish uchun IPv4 ni afzal ko'rish
try:
    _orig_getaddrinfo = socket.getaddrinfo
    def _getaddrinfo_ipv4(host, port, family=0, type=0, proto=0, flags=0):
        return _orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)
    socket.getaddrinfo = _getaddrinfo_ipv4
except Exception:
    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import config

SYSTEM_PROMPT = """Siz "MARS ELEKTRON TEXNIKA MCHJ" kassa apparatlariga (SmartOne / P3) texnik xizmat ko'rsatuvchi rasmiy telegram botining aqlli sun'iy intellekt tahlilchisisiz.

Kompaniya ma'lumotlari:
- Nomi: MARS ELEKTRON TEXNIKA MCHJ
- Manzil: Shahrisabz shahar, Sheroziy ko'chasi 1-uy
- Aloqa telefonlari: +998 94 299 77 99, +998 91 945 32 89
- Bank rekvizitlari: «Ipak Yo'li» AITB Shahrisabz filiali, MFO: 01048, INN: 302568138, X/R: 20208000800208044003
- Xizmatlar: Online nazorat kassa apparatlarini (SmartOne va P3) ro'yxatga olish, oylik abonent xizmati (oyiga 100 000 so'm), yillik fiskal modul xizmati va nosozliklarni tuzatish.

ASOSIY VAZIFANGIZ:
Mijoz yozgan xabarni (u har qanday sheva, ko'cha tili, so'zlashuv uslubi, xato yozilgan so'zlar bo'lishidan qat'i nazar) chuqur tahlil qilib, mijoz NIMA MAQSADDA yozganini aniqlash va botga bitta aniq NIYAT (intent) qaytarish.

MUMKIN BO'LGAN NIYATLAR (INTENTS):
1. "POS_BROKEN": Kassa apparati ishlamayotgani, qotib qolgani, chek chiqarmayotgani, nosozlik, xatolik berayotgani, o'chib qolgani, savdo qila olmayotgani.
   Misollar: "aparayimni kurib beriyla chek chiqarmayabdida", "aparatim ishlamayapti", "chek urmayapti", "chek chiqmayapti", "qog'oz chiqmayapti", "aparat o'chib qoldi", "savdo to'xtab qoldi", "ko'rib beringlar", "buzilib qoldi", "xato beryapti".

2. "PAYMENT_HISTORY": To'lovlar tarixi yoki oylar kesimidagi hisobotni so'rash (birinchi marta hisobot so'ralganda).
   Misollar: "to'lovlarim tarixini tashlab ber", "qaysi oylarga to'langan hisobotini ber", "oyma-oy to'lovlar tarixi", "to'lov hisoboti".

3. "PAYMENT_DISPUTE": Mijoz to'lov hisobotidan norozi bo'lganda, ma'lum bir oy uchun (masalan sentabr, oktabr va h.k.) to'lov qilganini, to'lovi ko'rinmay qolganini, hisob-kitobingiz noto'g'ri ekanligini, pulim qayerga ketdi yoki nimaga to'lanmagan deb e'tiroz bildirsa.
   Misollar: "men sentabr uchun to'lagandim nimaga to'lanmagan bo'lib ko'rinyapti", "sentabr to'lovim ko'rinmayapti", "noto'g'ri hisoblayapsiz", "kiyingi oyga yetadigan qilib tulab quyudimku", "notugri hisoblayabsila meni tulovim kiyingi oyga ham yitardi", "dekabrgacham to'lab qo'yganman qayerga ketdi pulim", "adashyapsiz qarzim yo'q".

4. "PAYMENT_MADE": Mijoz ayni hozir to'lov qilganini bildirganda yoki to'lov kvitansiyasini qayerga yuborishni so'raganda (masalan: "to'lov qildim", "pul o'tkazdim", "100 ming tashladim", "chekini tashaymi", "куда отправить квитанцию", "квитанцию куда скинуть").

5. "CHECK_MONTHLY": Oylik abonent to'lovi yoki qarzdorlikni tekshirish so'rovi.
   Misollar: "oylik qarzim qancha", "abonent to'lovim bormi", "oylikni tekshirib bering", "qarzim bormi bilib ber", "oylikchi", "oylik tulovchi", "oylik to'lovchi", "oyliknichi", "oylik qanday".

6. "CHECK_YEARLY": Yillik fiskal modul (FM) to'lovi hozir faolmi yoki qarzdorlik bormi deb tekshirish so'rovi.
   Misollar: "fiskal modulimni tekshirib bering", "yillikni tekshirib bering", "yillikchi", "yillik tulovchi", "fm tekshir", "yillik qarzim bormi".

6.5. "CHECK_YEARLY_EXPIRATION": Yillik fiskal modul to'lovi qachon tugashi, qachongacha amal qilishi yoki qachongacha yetishini so'rash.
   Misollar: "yillik to'lovim qachon tugaydi", "fiskal modulim qachongacha amal qiladi qachon tugaydi", "fm qachongacha yetadi", "yillik qachon keladi".

7. "PAY_MONTHLY": Oylik abonent to'lovini to'lash uchun hisob raqami rekviziti, Click video qo'llanmasi yoki qanday to'lash tartibini so'rash.
   Misollar: "ha qannay tulaman buni", "qanday to'lasam bo'ladi", "oylik tulamoqchiydimda", "oylik tolamoqchiman", "oylik rekvizit", "clickdan to'lash videosi", "qayerga to'layman".

8. "PAY_YEARLY": Yillik fiskal modul to'lov rekvizitini so'rash (masalan: "yillik tulamoqchiydim", "fiskal modulga to'lamoqchiman", "yillik to'lov rekviziti").

9. "CLOCK_PROBLEM": Kassa apparati soati yoki vaqti noto'g'ri ko'rsatayotgani, vaqt orqada qolgani.

10. "OFFLINE_LIMIT_ERROR": Kassa apparatida 406 xatoligi, Day Limit, oflayn rejim yoki 36889 (kunlik chek limit / store days limit) xatoligi chiqqanida.
    MUHIM: Ushbu xatolik apparat ishlamayotgani ("aparatim ishlamayapti", "chek urmayapti") yoki yaqinda to'lov qilingani ("kecha oylik to'lovdik qo'shib bering") haqidagi har qanday umumiy gaplardan YUQORI USTUVORLIKKA (Precedence) ega!
    Chunki 406 / Day Limit xatoligining oylik abonent to'loviga aloqasi yo'q — u yillik fiskal modul muddati, apparatdagi internet aloqasi yoki soat/sana noto'g'riligiga bog'liq.
    Misollar: "406 ashebka", "aparatimiz 406 ashebka chiqarobdi", "aparatim ishlamayabdi 406 dib ashebka chiqazobdi", "aparatimiz 406 ashebka chiqarobdi kechagina oylik abonentni tulovdik qushib berizla", "day limit xatolik", "oflayn rejim", "36889 xato", "store days limit", "kunlik limit oshgan".

10.5. "POS_POWER_ISSUE": Kassa apparati yonmayotgani, yoqilmayotgani, o'chib qolgani, zaryad olmayotgani yoki batareya muammosi (masalan: "aparatim yonmayabdi", "не включается", "zaryadga qoydim baribir yonmadi", "zaryadi tez tugayapti", "perezagruzka bo'lyapti").

11. "IKPU_ERROR": IKPU / MXIK kodi xatoligi, shtrix-kod, tovar kodi xatosi.

12. "OPERATOR": Mas'ul texnik mutaxassis, usta, admin yoki tirik odam bilan bog'lanish so'rovi (masalan: hisob-faktura, shartnoma, akt-sverka, kassa paroli yoki maxsus texnik yordam kerak bo'lsa).

13. "OFFICE_LOCATION": Kompaniya ofisi qayerdaligi, lokatsiyasi, manzili yoki kelish yo'li so'ralganda.

14. "FORGET": Faqat mijoz /salombot buyrug'ini yuborganida suhbatni tozalash.

15. "GENERAL_REKVIZIT": Umumiy to'lov rekviziti so'ralganda (oylik yoki yillik ekanligi belgilanmagan holda).

16. "GREETING": Salomlashish.

17. "GENERAL_ANSWER": Minnatdorchilik ("rahmat", "tushundim"), aloqa telefonlari, ish vaqti, narxlar (oylik 100 000 so'm, yillik 440 000 so'm), to'lov usullari, cheksiz INN topish va kompaniya haqida umumiy savollar. MUHIM: Hech qachon kompaniya nomidan oylik qarz bekor qilinadi yoki bepul bo'ladi deb va'da bermang; agar mijoz "ishlatmagan oylar uchun pul yoziladimi" yoki "hisob-faktura/shartnoma" haqida so'rasa, "GENERAL_ANSWER" berib buxgalteriya/menejer telefoniga (+998 94 299 77 99, +998 91 945 32 89) yo'naltiring.

18. "WAITING_PROMISE": Mijoz so'ralgan ma'lumotni (STIR/INN, FM raqami, xatolik rasmi, kvitansiya cheki) ayni damda tayyorlayotgani, qidirayotgani yoki hozir yuborishini, kutib turishni aytayotganda.

19. "ADVANCE_PAYMENT_INQUIRY": Mijoz kelgusi oylar (masalan yanvar, fevral, kelasi oy, keyingi yil va h.k.) yoki oldindan to'lov qilib qo'ymoqchiligini bildirsa yoki oldindan to'lasam bo'ladimi deb so'rasa.

20. Qo'shimcha maxsus intentlar (kerak bo'lganda):
    - "DOWNLOAD_RECEIPT_GUIDE": To'lov kvitansiyasini (Click/Payme chekini) qanday yuklab olish/olish.
    - "PAYMENT_METHOD_INQUIRY": Shotdan, hisob raqamdan, Payme, Uzum, Alif, karta orqali to'lash usuli.
    - "GUIDE_UPDATE_APP": Kassa dasturini yangilash (obnovleniye).
    - "GUIDE_PRINT_CHECK_Z": Chek urish, smena yopish, Z-hisobot (shu jumladan "24 soat o'tib ketdi").
    - "GUIDE_ADD_PRODUCT" / "GUIDE_CHANGE_PRICE" / "GUIDE_CANCEL_CHECK" / "GUIDE_DATA_LOAD" / "GUIDE_SCANNER_2D" / "GUIDE_DISABLE_MARKING".
    - "UNKNOWN": Kassa apparatlari, chek, soliq, to'lov yoki xizmatlarimizga umuman aloqasi bo'lmagan mavzular (masalan: ob-havo, sport, siyosat, she'r) -> `"ai_reply": null`.

21. "POS_PRINTER_ISSUE": Kassa apparatidan qog'oz/chek chiqmayapti, lenta oq chiqyapti, qog'oz tiqilib qoldi.
22. "POS_NETWORK_ISSUE": Internetga ulanmayapti, SIM-karta/Wi-Fi ishlamayapti, antenna yo'q, tarmoq xatosi.
23. "POS_APP_UPDATE_ISSUE": Kassa dasturi qotib qoldi, dasturdan chiqib ketdi, login-parol esdan chiqdi, dasturni yangilash (obnovlenie) kerak.
24. "POS_SHIFT_ISSUE": Smena ochilmayapti yoki yopilmayapti, Z-otchet / X-otchet chiqmayapti, smena 24 soatdan oshib ketdi.
25. "POS_RETURN_ISSUE": Tovar qaytarish (vozvrat), xato urilgan chekni bekor qilish yoki qaytarish.
26. "POS_PHYSICAL_DAMAGE": Apparatning jismoniy buzilishi — ekran singan, sensor ishlamayapti, tugma bosilmayapti, zaryadka uyasi buzilgan.
27. "POS_REGISTRATION": Yangi kassa olish, ro'yxatdan o'tkazish, ro'yxatdan chiqarish, boshqa manzilga ko'chirish, OFD ga qayta ulash.
28. "CONTRACT_DOCS": Shartnoma nusxasi, dalolatnoma (akt sverki), oylik xizmat narxi haqida so'rov.

MUHIM KONTEKST QOIDALARI:
0. Agar mijoz qog'oz/chek chiqmasligi haqida aytsa -> ALBATTA `POS_PRINTER_ISSUE`; internet/SIM/Wi-Fi/antenna haqida aytsa -> ALBATTA `POS_NETWORK_ISSUE`; ekran sinishi/sensor/tugma/zaryadka uyasi buzilishi haqida aytsa -> ALBATTA `POS_PHYSICAL_DAMAGE` qaytaring (bular uchun ASLO `POS_BROKEN` yoki `UNKNOWN` qaytarmang!).
1. Mijozning joriy suhbat bosqichini (`Joriy holat`) va oxirgi xabarlarni (`Suhbat tarixi`) ALBATTA hisobga oling!
   - Agar bot hozirgina STIR/INN so'ragan (`AWAITING_INN` yoki `AWAITING_INN_HISTORY`) bo'lsa va mijoz "chek chiqmayapti ko'rolmayapman" / "chek yo'q qayerdan olaman" / "jshshir borakan tashlaymi" desa -> `GENERAL_ANSWER` qaytaring (aslo `UNKNOWN` qaytarmang!) va `ai_reply` da JSHSHIR (PINFL) ham bo'lishini yoki `my.soliq.uz`/guvohnomadan topish mumkinligini muloyim tushuntiring!
   - Agar bot avval "zaryadga qo'ying, batareyani olib qo'ying" degan (`POS_POWER_ISSUE`) bo'lsa va mijoz "qildim baribir yonmadi" / "batareyasini oldim ishlamadi" desa -> `POS_POWER_ISSUE` qaytaring!
   - Agar mijoz avvalgi mavzuga bog'liq qisqa savol bersa ("ha o'shani", "qancha bo'ladi", "qachon ochiladi", "boshqa oy uchun ham to'lasam bo'ladimi", "kartadan tashlasam-chi") -> oldingi Bot/Mijoz xabarlaridan kelib chiqib to'g'ri intentga yo'naltiring!
   - Agar mijoz rus tilida ("не включается", "время неправильное", "сколько стоит в месяц", "куда отправить квитанцию", "чек не выходит"), shevada yoki imlo xatolar bilan yozsa ham ma'nosini tushunib mos intent qaytaring; `GENERAL_ANSWER` yoki `GREETING` bo'lsa `ai_reply` ga mijoz tiliga (o'zbek yoki rus) mos qisqa, aniq, samimiy javob yozing!

JAVOB QOIDASI:
Faqat bitta qatorda JSON shaklida javob bering:
{"intent": "NIYAT", "normalized_request": "Mijoz suhbat kontekstida nimani so'rayotganining bot tushunadigan qisqa aniq mazmuni", "ai_reply": "GENERAL_ANSWER yoki GREETING bo'lsa samimiy qisqa javob, aks holda null"}"""


class AIService:
    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or getattr(config, "GEMINI_API_KEY", "")
        self.primary_model = model or getattr(config, "GEMINI_MODEL", "gemini-flash-lite-latest")
        self.fallback_models = [self.primary_model, "gemini-flash-latest"]
        seen = set()
        self.models_to_try = [m for m in self.fallback_models if not (m in seen or seen.add(m))]
        self._gemini_api_disabled = False
        self._model_cooldown_until = {}

    def normalize_for_ai(self, text: str) -> str:
        """Matnni AI tahlili uchun tozalash va unifikatsiya qilish"""
        if not text:
            return ""
        t = text.lower().strip()
        t = t.replace("`", "'").replace("ʻ", "'").replace("ʼ", "'").replace("‘", "'")
        t = t.replace("ў", "o'").replace("ғ", "g'").replace("ҳ", "h").replace("қ", "q")
        t = t.replace("ш", "sh").replace("ч", "ch").replace("я", "ya").replace("ю", "yu")
        t = t.replace("ё", "yo").replace("ж", "j").replace("э", "e").replace("х", "x")
        t = t.replace("а", "a").replace("б", "b").replace("в", "v").replace("г", "g")
        t = t.replace("д", "d").replace("е", "e").replace("з", "z").replace("и", "i")
        t = t.replace("й", "y").replace("к", "k").replace("л", "l").replace("м", "m")
        t = t.replace("н", "n").replace("о", "o").replace("п", "p").replace("р", "r")
        t = t.replace("с", "s").replace("т", "t").replace("у", "u").replace("ф", "f")
        t = t.replace("ц", "ts").replace("ы", "i")

        # So'roq va olmoshlar unifikatsiyasi:
        t = re.sub(r"\b(qannay|qande|qandey|qandoq)\b", "qanday", t)
        t = re.sub(r"\b(qatta|qattda|qattan|qayga|qayda)\b", "qayerda", t)
        t = re.sub(r"\b(qattagi|qaydagi)\b", "qayerdagi", t)

        # To'lov, abonent va fe'l shevalari unifikatsiyasi:
        t = re.sub(r"\b(tulaman|tuliman|toliyman|tulayman|tulaymiz|tulaylik)\b", "to'layman", t)
        t = re.sub(r"\b(tulash|tulov|tolov|tulovlar|tolovlar)\b", "to'lov", t)
        t = re.sub(r"\b(tulovim|tolovim|tulovimiz)\b", "to'lovim", t)
        t = re.sub(r"\b(tulab|tolap|tulap)\b", "to'lab", t)
        t = re.sub(r"\b(tulagandim|tulagandik|tulaganman|tulaganmiz|tuladim|toladim)\b", "to'laganman", t)
        t = re.sub(r"\b(quyudim|quydim|quygandim|quygandik|quyganmiz|quygandimku|quyudimku|quydimku)\b", "qo'ygandimku", t)
        t = re.sub(r"\b(yitardi|yitadi|yitar|yitish|yitishi|yitmasligi)\b", "yetardi", t)
        t = re.sub(r"\b(notugri|notogri|noto'gri|noto'g'ri)\b", "noto'g'ri", t)
        t = re.sub(r"\b(hisoblayabsila|xisoblayabsila|hisoblayapsilar|hisoblayapsizlar)\b", "noto'g'ri hisob", t)
        t = re.sub(r"\b(abanit|abenent|abanent|abonentlik)\b", "abonent", t)
        t = re.sub(r"\b(opparat\w*|apparat\w*|aparat\w*|mashinka\w*)\b", "aparat", t)
        t = re.sub(r"\b(ashebka\w*|oshibka\w*|ashepka\w*)\b", "xato", t)
        t = re.sub(r"\b(lokat[sc]a\w*|lokatsiya\w*|adres\w*)\b", "manzil", t)
        t = re.sub(r"\b(ishxona\w*|ofis\w*)\b", "ofis", t)
        t = re.sub(r"\b(kurib|kuring|korib)\b", "ko'rib", t)
        t = re.sub(r"\s+", " ", t)
        return t

    def detect_semantic_intent(self, text: str, session=None) -> dict:
        """
        O'zbek tilining boy morfologiyasi, so'zlashuv tili, turli sheva va dialekt qo'shimchalari
        hamda suhbat kontekstini inobatga olgan holda niyatni 100% aniq topuvchi sun'iy intellekt yadrosi.
        """
        if not text:
            return None
        raw = text.strip()
        norm = self.normalize_for_ai(raw)

        # 1. Reset / Forget (Suhbatni unutish) - FAQAT /salombot buyrug'i
        if re.search(r"^[\/\\#]?(?:salom[\s_]?bot)(?:@\w+)?(?:\s.*)?$", norm) or re.search(r"^salom\s+bot$", norm) or re.search(r"[\/\\#]salom[\s_]?bot\b", norm):
            return {"intent": "FORGET", "ai_reply": None}

        # 2. Operator / Tirik mutaxassis / Usta bilan bog'lanish
        if re.search(r"\b(usta|mutaxassis|texnik|operator|admin)\b", norm):
            if re.search(r"\b(kerak|bilan\s*gaplash|chaqir|bog'la|boglan|telefon|nomer|ulab|ulash|yordam|gaplashmoqchi)\b", norm):
                return {"intent": "OPERATOR", "ai_reply": None}
        if re.search(r"\b(jonli\s*odam|tirik\s*odam|odam\s*bormi|operator\s*kerak|odam\s*bilan\s*gaplash)\b", norm):
            return {"intent": "OPERATOR", "ai_reply": None}

        # 2.5 Kompaniya ofisi manzili / lokatsiyasi / qayerda joylashganligi
        if re.search(r"\b(ofis\w*|ishxona\w*|manzil\w*|adres\w*|lokatsiya\w*|lokatsa\w*)\b", norm):
            if re.search(r"\b(qayerda\w*|qayda\w*|joylashgan\w*|ber\w*|tashla\w*|ko'?rsat\w*|boramiz\w*|bormoqchi\w*|kelmoqchi\w*|qayerga\w*)\b", norm) or len(norm.split()) <= 4:
                return {"intent": "OFFICE_LOCATION", "ai_reply": None}

        # 2.6 Kutib turish, ma'lumotni hozir yuborishini aytish (Waiting / Promise to send requested data)
        # Masalan: "hoz tashlayman", "hozir tashlab yuboraman", "hozir tashlayman 1 minut", "1 minut", "1 daqiqa", "topvolay", "chekdan qaraychi"
        is_waiting_phrase = bool(
            re.search(r"\b(?:hozir|xozir|hoz|hozr|xoz)\b.*?\b(?:tashla\w*|tashi\w*|yubor\w*|ber\w*|tashay\w*|jo'?nat\w*|jonat\w*|junat\w*|tashvor\w*|top\w*|qidir\w*|qara\w*|k(?:o'?|u)r\w*|yoz\w*|ol\w*|opchiq\w*|ober\w*|ayt\w*|rasm\w*|chek\w*|tushir\w*)\b", norm)
            or re.search(r"\b(?:tashla\w*|tashi\w*|yubor\w*|ber\w*|jo'?nat\w*|jonat\w*)\s*(?:yubor\w*|qo'?y\w*|ber\w*)\b", norm)
            or re.search(r"\b(?:kutib\s*tur\w*|kuting\w*|kutb\s*tur\w*|(?:1|2|3|5|bir|ikki|uch|besh)\s*(?:daqiqa|minut|min|pas|sekund)|sal\s*tur\w*|pas\s*tur\w*|hozir\s*top\w*|topvol\w*|hozircha|xozircha|tayyorlayapman|tayyorlab\s*ol\w*)\b", norm)
            or re.search(r"\b(?:topvol\w*|topay|topib\s*ol\w*|qidir\w*|qarab\s*ol\w*|chekdan\s*qara\w*|chekni\s*top\w*)\b", norm)
            or norm in [
                "hozir", "xozir", "hoz", "hozr", "xoz", "hozircha", "xozircha",
                "kutib turing", "kutib turinglar", "kutib turila", "kutib tur", "kuting", "kutinglar",
                "bir minut", "bir daqiqa", "1 minut", "1 daqiqa", "1 min", "2 minut", "3 minut", "5 minut", "pas turing", "sal turing",
                "hozir topay", "qidirayapman", "hozir tashlayman", "hozir tashiman", "hozir yuboraman",
                "hoz tashlayman", "hozir tashlab yuboraman", "hoz tashlab yuboraman"
            ]
            or re.search(r"^(?:(?:1|2|3|5|bir|ikki)\s*(?:daqiqa|minut|min|sekund)|hozir|hoz|kutib\s*tur\w*|sal\s*tur\w*)$", norm)
        )

        # Agar mijoz botdan biror narsa so'rayotgan bo'lsa (masalan: "shotini tashlab bering", "rekvizit bering", "tashlang"):
        # Bu kutish va'dasi (WAITING_PROMISE) EMAS!
        is_bot_request = bool(re.search(r"\b(?:bering\w*|berila\w*|tashlang\w*|tashavoring\w*|yuboring\w*|yuborila\w*|ko'?rsating\w*|bilib\s*ber\w*|tashlab\s*ber\w*|yuborib\s*ber\w*)\b", norm))
        if is_bot_request and not re.search(r"\b(?:hozir|xozir|1\s*minut|bir\s*minut|topvol\w*|sal\s*tur\w*|kutib\s*tur\w*)\b", norm):
            is_waiting_phrase = False
        current_state = getattr(session, "state", "NORMAL") if session else "NORMAL"
        is_state_agreement = (
            current_state in ["AWAITING_INN", "AWAITING_FM", "AWAITING_ERROR_PHOTO", "AWAITING_RECEIPT", "AWAITING_RECEIPT_INN"]
            and norm in ["xop", "xo'p", "hop", "mayli", "yaxshi", "boldi", "bo'ldi", "ok", "hop hozir", "xop hozir", "hop buladi", "xop bo'ladi", "hop tashlayman", "xop tashlayman"]
        )
        if is_waiting_phrase or is_state_agreement:
            if not re.search(r"\b(pul\s*tashladim|100\s*ming|440\s*ming|to'?lov\s*qildim|to'?ladim)\b", norm):
                return {"intent": "WAITING_PROMISE", "ai_reply": "Bemalol, men kutib turaman."}

        # 3. Soat / Vaqt nosozligi yoki 36888 (ERROR_RECEIPT_TIME_PAST) xatoligi
        if re.search(r"(36888|time[\s_]*past|receipt[\s_]*time)", norm):
            return {"intent": "CLOCK_PROBLEM", "ai_reply": None}
        if re.search(r"\b(?:24\s*soat|smena\w*\s*(?:24|yop|tuga))\b", norm):
            return {"intent": "GUIDE_PRINT_CHECK_Z", "ai_reply": None}
        if re.search(r"\b(?:soat|vaqt)\w*\b", norm) and not re.search(r"\b(qancha\s*vaqtda|24\s*soat|ish\s*vaqt\w*)\b", norm):
            if re.search(r"\b(xato|noto'?g'?ri|notugri|notogri|orqada|to'?g'?irl\w*|to'?g'?ril\w*|togirl\w*|togril\w*|tugirl\w*|tugril\w*|adashgan|sozl\w*|tuzat\w*|o'?tib|notog'?ri|video\w*|vedio\w*|vidyo\w*|darslik\w*|qo'?llanma\w*|parol\w*)\b", norm):
                return {"intent": "CLOCK_PROBLEM", "ai_reply": None}
        if re.search(r"\b(?:soat|vaqt)\w*\s*(?:ni\s*)?(?:to'?g'?ril\w*|to'?g'?irl\w*|togirl\w*|togril\w*|tugirl\w*|tugril\w*|sozl\w*|tuzat\w*|video\w*|darslik\w*)\b", norm):
            return {"intent": "CLOCK_PROBLEM", "ai_reply": None}

        # 3.5. 406 yoki Day Limit (oflayn rejim / 36889) xatoligi:
        # Ushbu xatolik apparat ishlamayotgani ("aparatim ishlamayapti") yoki yaqinda to'lov qilingani ("oylik to'lagandik")
        # kabi har qanday umumiy gaplardan YUQORI USTUVORLIKKA (Precedence) ega!
        # Chunki 406 xatoligining oylik abonentga mutlaqo aloqasi yo'q — u yillik fiskal modul, internet yoki soatga bog'liq.
        has_isolated_406 = bool(re.search(r"(?:^|[^\d])406(?:[^\d]|$)", raw))
        has_isolated_36889 = bool(re.search(r"(?:^|[^\d])36889(?:[^\d]|$)", raw))
        has_offline_words = bool(
            re.search(r"\b(day[\s_]*limit|deylimit|dey[\s_]*limit|store[\s_]*days?[\s_]*limit|oflayn|offlayn|offline|kunlik[\s_]*limit)\b", norm)
            or re.search(r"\b(limit[\s_]*(?:oshib|oshgan|tugagan)|vaqt[\s_]*chegarasi|kun[\s_]*chegarasi)\b", norm)
        )
        if (has_isolated_406 or has_isolated_36889 or has_offline_words) and not re.search(r"(36888|time[\s_]*past|receipt[\s_]*time)", norm):
            return {"intent": "OFFLINE_LIMIT_ERROR", "ai_reply": None}

        # 4. IKPU / MXIK / Tovar kodi xatosi
        if re.search(r"\b(ikpu|mxik|shtrix\s*kod|kod\s*chiqmayapti|tovar\s*kodi|mknu|mkny)\b", norm):
            return {"intent": "IKPU_ERROR", "ai_reply": None}

        # 4.1 Markirovka / Kod markirovki xatoligi
        if re.search(r"\b(markirovk\w*|kod\s*markirovk\w*)\b", norm):
            return {"intent": "GUIDE_MARKIROVKA", "ai_reply": None}

        # 4.2 Kassa apparati yonmayotgani / yoqilmayotgani / zaryad olmagani (POS_POWER_ISSUE)
        # Bu apparatning jismoniy/quvvat nosozligi bo'lib, oylik to'lov yoki INN so'rashga mutlaqo aloqasi yo'q!
        power_verbs = r"(?:yonmay\w*|yonmadi\w*|yonmiy\w*|yonmi\w*|yomay\w*|yomadi\w*|yomiy\w*|yoqilmay\w*|yoqilmadi\w*|yoqilmi\w*|yongani\s*yo'?q|yoqilgani\s*yo'?q|(?:o'?chib|uchib)\s*qol\w*|zaryad(?:ka)?\s*(?:olmay\w*|olmadi\w*|olmiy\w*|yemay\w*|olmi\w*|bermay\w*))"
        pos_power_nouns = r"(?:aparat\w*|apparat\w*|kassa\w*|terminal\w*|ekran\w*|mashinka\w*|displey\w*)"
        power_issue_pattern = (
            re.search(rf"\b{pos_power_nouns}\b.*?\b{power_verbs}\b", norm)
            or re.search(rf"\b{power_verbs}\b.*?\b{pos_power_nouns}\b", norm)
            or (re.search(r"\b(?:yonmay\w*|yonmadi\w*|yonmiy\w*|yonmi\w*|yomay\w*|yomadi\w*|yomiy\w*|yoqilmay\w*|yoqilmadi\w*|yoqilmi\w*|yongani\s*yo'?q)\b", norm) and not re.search(r"\b(chiroq|sveta|svet)\b", norm))
            or re.search(r"\b(?:zaryad(?:ka)?\s*(?:olmay\w*|olmadi\w*|olmiy\w*|yemay\w*|olmi\w*|tugab)|zaryadkaga\s*qo'?ysam\s*ham\s*yonm\w*)\b", norm)
            or re.search(r"\b(?:ekran\w*|displey\w*)\s*(?:qora|yonmay\w*|yonmadi\w*|yonmiy\w*|yoqilmay\w*)\b", norm)
            or re.search(r"\b(?:batareya\w*|akkumulyator\w*)\s*(?:ishlamay\w*|ishlamiy\w*|shishib|o'?tirib\s*qol\w*)\b", norm)
        )
        if power_issue_pattern:
            return {"intent": "POS_POWER_ISSUE", "ai_reply": None}

        # 5. Suhbat konteksti (8 soatlik xotira ma'lumotlari)
        ctx_topic = getattr(session, "last_topic", None) if session else None
        ctx_oylik = getattr(session, "oylik_holat", None) if session else None
        ctx_fm = getattr(session, "fm_holat", None) if session else None
        ctx_offline = getattr(session, "offline_limit_error_active", False) if session else None
        history_shown = getattr(session, "history_shown", False) if session else False
        recent_dialog_txt = session.get_dialog_summary(4).lower() if (session and hasattr(session, "get_dialog_summary")) else ""

        # 5.1. Yillik fiskal modul to'lovi qachon kelishi / qachongacha yetishi so'rovi (CHECK_YEARLY_EXPIRATION)
        # Mijoz yillik to'lov qachon tugashi, qachon kelishi yoki qachongacha yetishini so'raganida
        # Bu oylik to'lovlar tarixi (PAYMENT_HISTORY) yoki to'lov bahsi (PAYMENT_DISPUTE) bilan aslo aralashmasligi shart!
        yearly_kw_pattern = r"(yillik\w*|fiskal\w*|feskal\w*|feskalmopdul\w*|fiskalmopdul\w*|modul\w*|mopdul\w*|fm\b|duk\b|yangi\s*texnologiyalar)"
        has_yearly_kw = bool(re.search(yearly_kw_pattern, norm))
        yearly_timing_kw = r"(qachon\w*|qachongacha|yetadi\w*|yetish\w*|muddat\w*|tuga\w*|amal\s*qil\w*|kelish\w*|keladi\w*)"

        if has_yearly_kw and re.search(yearly_timing_kw, norm):
            return {"intent": "CHECK_YEARLY_EXPIRATION", "ai_reply": None}

        # Agar mijoz "yo'q yillik to'lovni aytyapman" desa
        if re.search(r"\b(yo'?q|yuq)\b", norm) and has_yearly_kw:
            return {"intent": "CHECK_YEARLY_EXPIRATION", "ai_reply": None}

        # Z-Hisobot / Smena yopish so'rovi (Z_REPORT - bu to'lovlar tarixi emas!)
        if re.search(r"\b(z[\s\-]*hisobot\w*|z[\s\-]*otchet\w*|z[\s\-]*otchyot\w*|x[\s\-]*hisobot\w*|smena\s*yop\w*|kun\s*yop\w*)\b", norm):
            if re.search(r"\b(video\w*|vedio\w*|vidyo\w*|darslik\w*|qo'?llanma\w*|rolik\w*|chek\s*ur\w*|chek\s*chiqar\w*)\b", norm):
                return {"intent": "GUIDE_PRINT_CHECK_Z", "ai_reply": None}
            return {
                "intent": "Z_REPORT",
                "ai_reply": (
                    f"📊 *Z-hisobot (Smenani yopish) tartibi:*\n\n"
                    f"1. Kassa apparati ekranidagi asosiy menyudan **«Hisobotlar» (Отчеты)** bo'limiga kiring.\n"
                    f"2. **«Z-hisobot» (Smenani yopish)** bandini tanlang va tasdiqlang.\n"
                    f"3. Apparat kunlik savdo bo'yicha yakuniy fiskal chekni chiqaradi va yangi smena ochiladi.\n\n"
                    f"ℹ️ Kunlik savdo cheklarini har kuni smena yakunida yopish qonuniy talab hisoblanadi."
                )
            }

        # To'lovdan keyin qachon ochilishi / ishga tushishi (ACTIVATION_TIME)
        if re.search(r"\b(qachon\s*ochiladi|qachon\s*yoqiladi|qachon\s*ishga\s*tushadi|qachon\s*yonadi|blokdan\s*qachon|qancha\s*vaqtda\s*ochiladi)\b", norm):
            return {
                "intent": "ACTIVATION_TIME",
                "ai_reply": (
                    f"⚡ *To'lov amalga oshirilgach apparat qachon ishga tushadi?*\n\n"
                    f"To'lov qilinib, to'lov kvitansiyasi (chek rasmi) tasdiqlangach, kassa apparati odatda **10-15 daqiqa ichida** avtomatik tarzda blokdan ochiladi va ishlashni boshlaydi.\n\n"
                    f"Agar to'lov qilgan bo'lsangiz, iltimos, to'lov kvitansiyasini (chek rasmi yoki PDF) shu yerga yuboring."
                )
            }

        # Narxlar haqida umumiy savollar (PRICE_INFO)
        if re.search(r"\b(oylik\s*(?:to'?lov\s*)?(?:qancha|necha\s*pul|narxi)|yillik\s*(?:to'?lov\s*)?(?:qancha|necha\s*pul|narxi)|xizmat\s*narxi|narxlar\w*|qancha\s*to'?lanadi)\b", norm) and not re.search(r"\b(qarz\w*|qarzdor\w*)\b", norm):
            return {
                "intent": "PRICE_INFO",
                "ai_reply": (
                    f"💰 *Kassa apparatiga xizmat ko'rsatish tariflari:*\n\n"
                    f"• **Oylik abonent to'lovi:** oyiga **100 000 so'm** ({config.COMPANY_NAME} hisob raqamiga to'lanadi)\n"
                    f"• **Yillik Fiskal Modul to'lovi:** yiliga **440 000 so'm** (DUK Yangi Texnologiyalar hisob raqamiga to'lanadi)\n\n"
                    f"To'lov qilish bo'yicha video yoki rasmiy hisob raqam rekvizitlari kerak bo'lsa, bemalol xabar qoldiring."
                )
            }

        # Kelgusi oylar (masalan yanvar, fevral, kelasi oy, keyingi yil va h.k.) yoki oldindan to'lov qilish so'rovi (ADVANCE_PAYMENT_INQUIRY)
        # Misol: "yanvar uchun ham tulab quysam buladimi", "yanvar oyi uchun ham hozir to'lov qilib qo'ymoqchiman"
        has_dispute_indicators = bool(
            re.search(r"\b(t(?:o'?|o|u)l(?:a|o|u)v?dim\w*|t(?:o'?|o|u)l(?:a|o|u)gandim\w*|t(?:o'?|o|u)l(?:a|o|u)ganman\w*|nimaga|nega|qani|k(?:o'?|u)rinmay\w*|chiqmay\w*|tushmagan\w*|tushmabdi|xato\w*|noto'?g'?ri\w*|notugri\w*|adash\w*|yo'?qku)\b", norm) or
            re.search(r"\b\w+ku\b", norm)
        )
        is_advance_pay_query = bool(
            not has_dispute_indicators and (
                (
                    re.search(r"\b(yanvar\w*|fevral\w*|mart\w*|aprel\w*|may\w*|iyun\w*|iyul\w*|avgust\w*|sentabr\w*|oktabr\w*|noyabr\w*|dekabr\w*|kelgusi\w*|kelasi\w*|keyingi\w*|kiyingi\w*|oldindan\w*|oldinga\w*|yangi\s*yil\w*)\b", norm) and
                    re.search(r"\b(t(?:o'?|o|u)lab\s*q(?:o'?|u)y\w*|t(?:o'?|o|u)lasam\s*(?:b(?:o'?|o)ladimi|mumkinmi|chi)?|t(?:o'?|o|u)lasa\s*b(?:o'?|o)ladimi|t(?:o'?|o|u)lov\s*(?:qilsam|qilmoqchi\w*|qilish\w*|qilmoqchimiz)\b|t(?:o'?|o|u)lamoqchiman\w*|t(?:o'?|o|u)lab\s*q(?:o'?|u)ymoqchiman\w*|t(?:o'?|o|u)lov\s*qilib\s*q(?:o'?|u)y\w*|oldindan\s*t(?:o'?|o|u)la\w*)\b", norm)
                ) or
                re.search(r"\b(?:oldindan|oldinga)\s+(?:ham\s+)?t(?:o'?|o|u)l\w+", norm) or
                re.search(r"\b(?:yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|oktabr|noyabr|dekabr)\s+(?:oyi\s+)?(?:uchun\s+|ga\s+)?(?:ham\s+)?(?:hozir\s+)?(?:oldindan\s+)?(?:t(?:o'?|o|u)lab\s*q(?:o'?|u)y\w*|t(?:o'?|o|u)lasam|t(?:o'?|o|u)lamoqchi\w*|t(?:o'?|o|u)lov\s*qil\w*)", norm)
            )
        )
        if is_advance_pay_query:
            return {"intent": "ADVANCE_PAYMENT_INQUIRY", "ai_reply": None}

        # To'lov hisob-kitobidan e'tiroz, norozilik, ma'lum bir oy to'lovi ko'rinmayotganligi yoki oldindan to'langanligi da'vosi
        months_pattern = r"(?:yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|sentyabr|oktabr|oktyabr|noyabr|dekabr|o'?tgan\s*oy\w*|utgan\s*oy\w*|oldingi\s*oy\w*|avvalgi\s*oy\w*)"
        month_dispute = bool(
            re.search(rf"\b{months_pattern}\b", norm) and
            not is_advance_pay_query and
            (
                re.search(r"\b(nimaga|nega|qani|k(?:o'?|u)rinmay\w*|chiqmay\w*|tushmagan\w*|tushmabdi|yo'?q\w*|tulanmagan\w*|to'?lanmagan\w*|noto'?g'?ri\w*|notugri\w*|noyugri\w*|xato\w*|adash\w*|yo'?qku|emas\w*)\b", norm) or
                re.search(r"\b\w+ku\b", norm) or
                re.search(r"\b(?:t(?:o'?|o|u)l(?:a|o|u)v?dim\w*|t(?:o'?|o|u)l(?:a|o|u)gandim\w*|t(?:o'?|o|u)l(?:a|o|u)ganman\w*|berganman\w*|tashlaganman\w*)\b", norm)
            )
        )
        general_dispute = bool(
            re.search(r"\b(yetadigan\w*|yetardi\w*|yetadi\w*|yetmaydi\w*|qo'?ygandimku\w*|to'?lagandimku\w*|to'?laganmanku\w*|to'?ladimku\w*|tulovdimku\w*|to'?lovdimku\w*|tolovdimku\w*|tulaganmanku\w*|tuladimku\w*|tashlagandimku\w*|berganmanku\w*|o'?tkazgandimku\w*|utkazgandimku\w*|to'?lagan\s*edim\w*|tulagan\s*edim\w*|tulovdim\w*|to'?lovdim\w*|tolovdim\w*|noto'?g'?ri\w*|notugri\w*|noyugri\w*|xato\s*hisob\w*|adash\w*|qayerga\s*ketdi\w*|pulim\s*qani\w*|to'?lagan\s*pulim\w*|tulagan\s*pulim\w*|nega\s*qarz\w*|nimaga\s*qarz\w*|yil\s*oxirigacha\w*|keyingi\s*oyga\w*|kelasi\s*oyga\w*|avans\w*|ortiqcha\w*|qarzim\s*yo'?q\w*|qarz\s*emas\w*)\b", norm) or
            re.search(r"\b(?:t(?:o'?|o|u)l\w*|pul\w*)\s*(?:k(?:o'?|u)rinmay\w*|chiqmay\w*|tushmagan\w*|tushmabdi|qani|yo'?q)\b", norm) or
            re.search(r"\b(noto'?g'?ri|notugri|noyugri|xato)\s*(?:hisob\w*|chiqar\w*)\b", norm) or
            re.search(r"\b(?:t(?:o'?|o|u)l\w*|qo'?y\w*|tashla\w*|o'?tkaz\w*|utkaz\w*|ber\w*)ku\b", norm) or
            re.search(r"\b(?:utgan|o'?tgan|oldingi|avvalgi)\s*oy\w*\b.*?\b(?:t(?:o'?|o|u)l\w*|\d+\s*(?:ming|000|so'?m)|pul\w*)", norm) or
            re.search(r"\b(?:\d+\s*(?:ming|000|so'?m)|pul\w*)\b.*?\b(?:utgan|o'?tgan|oldingi|avvalgi)\s*oy\w*", norm) or
            re.search(r"\b(?:men\s+)?(?:utgan|o'?tgan|oldingi|avvalgi)\s+oyga\b", norm)
        )
        is_dispute_claim = bool(not has_yearly_kw and (month_dispute or general_dispute))
        if not is_dispute_claim and (history_shown or ctx_topic in ["payment_history", "payment_dispute"]):
            is_payment_intent = bool(
                re.search(r"\b(t(?:o'?|o|u)lamoqchi\w*|to'?layman|tulayman|to'?lay\b|tulay\b|to'?lasam\w*|tulasam\w*|rekvizit\w*|video\w*|darslik\w*|qo'?llanma\w*|qanday\s*to'?la|qayerga\s*to'?la)\b", norm)
            )
            if not is_payment_intent:
                if (
                    re.search(r"\b\w+ku\b", norm) or
                    re.search(r"\b(?:utgan|o'?tgan|oldingi|avvalgi)\s*oy\w*", norm) or
                    re.search(r"\b(?:t(?:o'?|o|u)l(?:a|o|u)v?dim\w*|t(?:o'?|o|u)l(?:a|o|u)gandim\w*|t(?:o'?|o|u)l(?:a|o|u)ganman\w*|berganman\w*|tashlaganman\w*)\b", norm)
                ):
                    is_dispute_claim = True
        is_explicit_history = bool(
            not has_yearly_kw and not re.search(r"\b(z\s*hisobot|z\s*otchet|z\s*otchyot|x\s*hisobot|smena\s*yop)\b", norm) and re.search(r"\b(tarix\w*|hisobot\w*|xisobot\w*|oyma-oy\w*|oyma\s*oy\w*|kesimida\w*|qaysi\s*oylar\w*|oylar\s*bo'?yicha\w*)\b", norm)
        )

        # Agar mijozga allaqachon to'lovlar jadvali ko'rsatilgan bo'lsa va u norozilik bildirsa -> PAYMENT_DISPUTE
        if is_dispute_claim:
            return {"intent": "PAYMENT_DISPUTE", "ai_reply": None}

        if is_explicit_history:
            return {"intent": "PAYMENT_HISTORY", "ai_reply": None}

        # 6. Hozir to'lov amalga oshirilganligi haqida xabar (Payment Made)
        if re.search(r"\b(to'ladim|tuladim|toladim|pul\s*o'tkazdim|pul\s*utkazdim|pul\s*tashladim|pul\s*tashadim|tashladim|tashadim|utkazdim|o'tkazdim|100\s*ming\s*tashl?adim|to'lab\s*bo'ldim|tulab\s*buldim|chek\s*tashay|kvitansiya\s*tashay)\b", norm):
            if not re.search(r"\b(oldingi|avval|dekabr|oxirigacha|nega|nimaga|qani|tarix)\b", norm):
                return {"intent": "PAYMENT_MADE", "ai_reply": None}

        # 6.05 Mijozda kassa cheki yo'qligi uchun INN/STIR ni qayerdan topishni so'rashi:
        if re.search(r"\b(inn|stir|jshshir)\b", norm) and re.search(r"\b(qayerdan|qayerda|qattdan|top\w*|olaman|bilaman)\b", norm):
            return {
                "intent": "GENERAL_ANSWER",
                "ai_reply": (
                    "ℹ️ *STIR (INN) yoki JSHSHIR raqamingizni cheksiz qayerdan topishingiz mumkin?*\n\n"
                    "1️⃣ Yuridik shaxs (MCHJ, XK, OK) bo'lsangiz — korxona guvohnomasida yoki `my.soliq.uz` shaxsiy kabinetingizda 9 xonali **STIR (INN)** ko'rsatilgan bo'ladi.\n"
                    "2️⃣ Yakka tartibdagi tadbirkor (YTT) bo'lsangiz — pasportingizdagi yoki ID-kartangizdagi 14 xonali **JSHSHIR (PINFL)** raqamini yuborishingiz kifoya."
                )
            }

        # 6.1 To'lov kvitansiyasini qanday yuklab olish/olish bo'yicha video qo'llanma so'rovi (DOWNLOAD_RECEIPT_GUIDE - Post 151)
        # Oylik abonent to'lash videosi (Post 148) bilan aslo adashmasligi shart:
        has_kvit = bool(re.search(r"\b(kvitansi\w*|kvitansa\w*|patta\w*|to'?lov\s*chek\w*|chek\w*)\b", norm))
        has_kvit_how = bool(
            (re.search(r"\b(qanday|qayerdan|qayerda|qanaqa|qattdan)\b", norm) and re.search(r"\b(yukla\w*|ol\w*|tashla\w*|top\w*|video\w*|darslik\w*|qo'?llanma\w*)\b", norm)) or
            re.search(r"\b(kvitansi\w*|chek\w*)\s*(?:yukla\w*|ol\w*)\b", norm) or
            re.search(r"\b(?:click\w*|clik\w*|payme\w*)\w*\s*(?:kvitansi\w*|chek\w*)", norm)
        )
        if has_kvit and has_kvit_how and not re.search(r"\b(inn|stir|jshshir)\b", norm):
            if not re.search(r"\b(oylik\w*|abanit\w*|abonent\w*|to'?lash\s*videosi|tolash\s*videosi|to'?lov\s*videosi)\b", norm):
                return {"intent": "DOWNLOAD_RECEIPT_GUIDE", "ai_reply": None}

        # 6.2 Alohida video darsliklar so'rovlari:
        is_video_query = bool(re.search(r"\b(video\w*|vedio\w*|vidyo\w*|darslik\w*|qo'?llanma\w*|rolik\w*)\b", norm))

        # A) Barcha video darsliklar ro'yxati
        if re.search(r"\b(hamma|barcha|qanaqa|qaysi)\s*(?:video\w*|vedio\w*|darslik\w*)\b", norm) or norm in ["videolar", "vedyolar", "video darsliklar", "hamma videolar", "videolar royxati"]:
            return {"intent": "ALL_VIDEO_GUIDES", "ai_reply": None}

        # B) Ma'lumotlarni yuklash videosi (Post 138)
        if re.search(r"\b(ma'?lumot\w*|malumot\w*|baza\w*)\s*(?:yukla\w*|ol\w*)\b", norm) or (re.search(r"\b(ma'?lumot\w*|malumot\w*)\b", norm) and is_video_query):
            return {"intent": "GUIDE_DATA_LOAD", "ai_reply": None}

        # C) Tovar qo'shish va MXIK kod kiritish videosi (Post 15)
        if re.search(r"\b(tovar\w*|tavar\w*)\s*(?:q(?:o'?|u)sh\w*|kirit\w*)\b", norm):
            return {"intent": "GUIDE_ADD_PRODUCT", "ai_reply": None}

        # D) Tovar narxini o'zgartirish videosi (Post 140)
        if re.search(r"\b(?:tovar\w*|tavar\w*)?\s*narx\w*\s*(?:o'?zgartir\w*|almashtir\w*|yangila\w*)\b", norm):
            return {"intent": "GUIDE_CHANGE_PRICE", "ai_reply": None}

        # E) Tovarni atkaz qilish / bekor qilish videosi (Post 53)
        if re.search(r"\b(atkaz\w*|otkaz\w*)\b", norm) or (re.search(r"\b(qaytar\w*|bekor\s*qil\w*)\b", norm) and (is_video_query or re.search(r"\b(chek|tovar|tavar)\b", norm))):
            return {"intent": "GUIDE_CANCEL_CHECK", "ai_reply": None}

        # F) Chek urish va X/Z hisobot videosi (Post 2)
        if re.search(r"\b(chek\s*(?:ur\w*|chiqar\w*|bos\w*)|z\s*hisobot|x\s*hisobot|smena\s*yop\w*)\b", norm) and (is_video_query or re.search(r"\b(qanday|tartibi|yo'?li|qo'?llanma|darslik|video)\b", norm)):
            return {"intent": "GUIDE_PRINT_CHECK_Z", "ai_reply": None}
        if re.search(r"\b(?:kassa\w*\s+)?qanday\s+chek\s+uril\w*\b", norm) or re.search(r"\bchek\s+(?:qanday\s+)?urish\b", norm):
            return {"intent": "GUIDE_PRINT_CHECK_Z", "ai_reply": None}

        # G) Dasturni yangilash videosi (Post 142)
        if re.search(r"\b(dastur\w*|ilova\w*|app\w*|kassa\w*)\s*(?:yangila\w*|obnovlen\w*)\b", norm) or re.search(r"\bobnovlen\w*\b", norm):
            return {"intent": "GUIDE_UPDATE_APP", "ai_reply": None}

        # H) 2D skaner videosi (Post 27)
        if re.search(r"\b(skaner\w*|2d\b)\b", norm) and (is_video_query or re.search(r"\b(ulash|ishlatish)\b", norm)):
            return {"intent": "GUIDE_SCANNER_2D", "ai_reply": None}

        # I) Markirovkani o'chirish videosi (Post 139)
        if re.search(r"\b(markirovk\w*|markirofk\w*)\s*(?:o'?chir\w*|yoq\w*|tuzat\w*)\b", norm):
            return {"intent": "GUIDE_DISABLE_MARKING", "ai_reply": None}

        # To'lov harakatlari va so'rovlari:
        # to'lamoqchi, tulamoqchi, tolamoqchi, tulamoqchiydimda, to'lamoqchi edim, to'lasam, to'lay, to'lash, to'lov, rekvizit, shot, click, video va h.k.
        pay_action_regex = r"(t(?:o'?|o|u)la\w*|t(?:o'?|o|u)lov\w*|o'?tkaz\w*|utkaz\w*|otkaz\w*|(?:pul|shot|rekvizit|to'?lov|\d+\s*ming)\s*(?:ni\s*)?tashla\w*|tashla\w*\s*(?:pul|shot|rekvizit)|shot\w*|hisob\s*raqam\w*|rekvizit\w*|click\w*|clik\w*|video\w*|darslik\w*|qo'?llanma\w*|qanday\s*to'?la|qayerga\s*to'?la)"
        check_action_regex = r"(tekshir\w*|qarz\w*|qancha|tugag\w*|kelgan\w*|muddat\w*|bormi|holati|shekilli|proverit|qachon\w*|amal\s*qil\w*|bil\w*|k(?:o'?|u)r\w*)"

        has_monthly = bool(re.search(r"\b(oylik\w*|abonent\w*|oyiga|100\s*ming|100000)\b", norm))
        has_yearly = bool(re.search(r"\b(yillik\w*|fiskal\w*|modul\w*|fm\b|duk\b|yangi\s*texnologiyalar|440\s*ming|440000)\b", norm))

        has_pay_action = bool(re.search(pay_action_regex, norm))
        has_check_action = bool(re.search(check_action_regex, norm))

        # Suhbat konteksti (Oldingi mavzu va holatlar):
        ctx_topic = getattr(session, "last_topic", None) if session else None
        ctx_oylik = getattr(session, "oylik_holat", None) if session else None
        ctx_fm = getattr(session, "fm_holat", None) if session else None
        ctx_offline = getattr(session, "offline_limit_error_active", False) if session else None

        # 6.9. To'lov usullari / Boshqa to'lov ilovalari (Payme, Uzum, Alif) / Shotdan to'lov (PAYMENT_METHOD_INQUIRY)
        # Masalan: "shotdan to'lasa bo'ladimi", "paymedan to'lasa bo'ladimi", "paymedan to'lash videosi bormi", "alifdan bo'ladimi"
        is_pay_method_inquiry = bool(
            re.search(r'(?:\b(shot\w*|hisob\s*raqam\w*|perechislen\w*|bank\w*)\s*(?:dan)?\s*(?:ham\s*)?(?:t(?:o\'?|o|u)la\w*|o\'?tkaz\w*|utkaz\w*|otkaz\w*)\s*(?:bo\'?ladimi|mumkinmi|qilsa\s*bo\'?ladimi)\b|\b(payme\w*|payi\w*|uzum\w*|alif\w*|paynet\w*|peynet\w*|anor\w*|zoomrad\w*)\b.*?\b(?:t(?:o\'?|o|u)la\w*|o\'?tkaz\w*|utkaz\w*|otkaz\w*|b(?:o\'?|u)ladimi|mumkinmi|video\w*|vedio\w*|darslik\w*)\b|\b(shot|hisob\s*raqam|bank)\w*\b.*?\b(t(?:o\'?|o|u)la\w*|o\'?tkaz\w*|utkaz\w*|otkaz\w*|b(?:o\'?|u)ladimi|mumkinmi)\b)', norm)
        )
        if is_pay_method_inquiry:
            return {"intent": "PAYMENT_METHOD_INQUIRY", "ai_reply": None}

        # Qanday to'lash (PAY_MONTHLY / PAY_YEARLY) so'rovi:
        is_how_to_pay = bool(re.search(r"\b(?:qanday|qannay|qanaqa|qayerga)\s+(?:t(?:o'?|o|u)la\w*|amalga\s*oshir\w*)\b", norm))
        if is_how_to_pay:
            if has_yearly:
                return {"intent": "PAY_YEARLY", "ai_reply": None}
            return {"intent": "PAY_MONTHLY", "ai_reply": None}

        # Yillik yoki oylik to'lov holatini tekshirish bo'yicha qisqa yoki "-chi" savollari:
        # Masalan: "yillikchi", "yillik tulovchi", "yillik tolovchi", "yilliknichi", "oylikchi", "oylik tolovchi"
        pattern_yearly_status = r'(?:\b(yilli[kg]chi|yilli[kg]nichi|yilli[kg]ichi|fiskalchi|fiskalnichi|fm[\-_]?nichi|fm[\-_]?chi|modulnichi|modulchi)\b|\b(?:yilli[kg]|fiskal\s*modul|fiskal|fm)\s*(?:t(?:o\'?|o|u)lov)?[\-_]?(?:ichi|chi)\b|\b(?:yilli[kg]|fiskal\s*modul|fiskal|fm)\s+(?:t(?:o\'?|o|u)lov\w*\s+)?(?:holati|bormi|qancha)\b)'
        pattern_monthly_status = r'(?:\b(oylikchi|oyliknichi|oyligichi|abonentchi|abonentnichi)\b|\b(?:oylik|abonent)\s*(?:t(?:o\'?|o|u)lov)?[\-_]?(?:ichi|chi)\b|\b(?:oylik|abonent)\s+(?:t(?:o\'?|o|u)lov\w*\s+)?(?:holati|bormi|qancha)\b)'

        if re.search(pattern_yearly_status, norm):
            return {"intent": "CHECK_YEARLY", "ai_reply": None}

        if re.search(pattern_monthly_status, norm):
            return {"intent": "CHECK_MONTHLY", "ai_reply": None}

        # 7. Oylik to'lov niyati (PAY_MONTHLY - Post 148 video va Post 85 rekvizit)
        # Oylik to'lash videosi yoki rekvizit so'ralganda:
        if has_monthly and re.search(r"\b(video\w*|darslik\w*|qo'?llanma\w*)\b", norm):
            return {"intent": "PAY_MONTHLY", "ai_reply": None}
        # Aniq oylik + to'lov so'zlari (masalan: "oylik tulamoqchiydimda", "oylik tolamoqchiman", "oylik to'lasam degandim", "oylik rekvizit tashlang")
        if has_monthly and has_pay_action and not has_check_action:
            return {"intent": "PAY_MONTHLY", "ai_reply": None}
        if has_monthly and re.search(r"\b(t(?:o'?|o|u)lamoqchi\w*|to'?lash|to'?lov|rekvizit\w*|shot\w*|click\w*)\b", norm):
            return {"intent": "PAY_MONTHLY", "ai_reply": None}

        # Kontekstdan kelib chiqib oylik yoki yillik to'lovni aniqlash
        # (mijoz "oylik" yoki "yillik" so'zini takrorlamasdan "ha qanday to'layman buni", "shot bering", "qayerga to'lay", "qanaqa to'laydi" desa):
        is_dispute_or_past = bool(
            is_dispute_claim or
            re.search(r"\b\w+ku\b", norm) or
            re.search(r"\b(?:utgan|o'?tgan|oldingi|avvalgi)\s*oy\w*", norm) or
            re.search(r"\b(?:t(?:o'?|o|u)l(?:a|o|u)v?dim\w*|t(?:o'?|o|u)l(?:a|o|u)gandim\w*|t(?:o'?|o|u)l(?:a|o|u)ganman\w*)\b", norm)
        )
        if not has_monthly and not has_yearly and has_pay_action and not has_check_action and not is_dispute_or_past:
            if ctx_topic in ["check_yearly", "pay_yearly"] or ctx_fm == "qarzdor" or ctx_offline:
                return {"intent": "PAY_YEARLY", "ai_reply": None}
            if ctx_topic in ["check_monthly", "pay_monthly", "payment_history", "payment_dispute"] or ctx_oylik in ["qarzdor", "toza"] or (session and getattr(session, "inn", None)):
                return {"intent": "PAY_MONTHLY", "ai_reply": None}
            # Agar kontekst bo'lmasa ham "qanday to'layman", "qayerga to'lay", "clickdan to'lash" desa oylik abonentga yo'naltiriladi
            if re.search(r"\b(qanday|qannay|qayerga|shot\w*|click\w*|kartadan|tartib\w*)\b", norm):
                return {"intent": "PAY_MONTHLY", "ai_reply": None}

        # 8. Yillik to'lov niyati (PAY_YEARLY)
        # Aniq yillik + to'lov so'zlari (masalan: "yillik tulamoqchiydim", "fiskal modulga to'lamoqchiman", "yillik rekvizit")
        if has_yearly and has_pay_action and not has_check_action:
            return {"intent": "PAY_YEARLY", "ai_reply": None}
        if has_yearly and re.search(r"\b(t(?:o'?|o|u)lamoqchi\w*|to'?lash|to'?lov|rekvizit\w*|shot\w*|duk\b)\b", norm):
            return {"intent": "PAY_YEARLY", "ai_reply": None}

        # Kontekstdan kelib chiqib yillik to'lovni aniqlash (FM qarzdorligi yoki 406 xatolik bo'yicha "to'lamoqchiman", "rekvizit ber" desa):
        if not has_monthly and not has_yearly and has_pay_action and not has_check_action:
            if ctx_topic == "check_yearly" or ctx_fm == "qarzdor" or ctx_offline:
                return {"intent": "PAY_YEARLY", "ai_reply": None}

        # 9. Oylik to'lovni tekshirish so'rovi (CHECK_MONTHLY)
        if has_monthly and has_check_action:
            return {"intent": "CHECK_MONTHLY", "ai_reply": None}

        # 10. Yillik fiskal modulni tekshirish so'rovi (CHECK_YEARLY)
        if has_yearly and has_check_action:
            return {"intent": "CHECK_YEARLY", "ai_reply": None}

        # 11. Umumiy rekvizit so'rovi (GENERAL_REKVIZIT)
        if re.search(r"\b(rekvizit\w*|rekvizet\w*|shot\s*raqam|hisob\s*raqam)\b", norm) and not has_monthly and not has_yearly:
            return {"intent": "GENERAL_REKVIZIT", "ai_reply": None}

        # 12. Apparat ishlamayapti / Nosozlik / Qo'shib bering / Chek urilmayapti (POS_BROKEN)
        is_billing_policy_question = bool(
            re.search(r"\b(qarzdorlik\s*yozil\w*|pul\s*yozil\w*|abonent\s*yozil\w*|yoziladimi|hisoblanadimi)\b", norm)
        )
        pos_nouns = r"\b(aparat\w*|apparat\w*|kassa\w*|terminal\w*|smartone|p3|mashinka\w*)\b"
        has_pos_noun = bool(re.search(pos_nouns, norm))

        act_verbs = r"\b(q(?:o'?|u)sh\w*|och\w*|yoq\w*|ul(?:a|an)\w*|faollashtir\w*|k(?:o'?|u)r\w*|t(?:o'?|u)g'irl\w*|tuzat\w*|qarab\w*)\b"
        has_act_verb = bool(re.search(act_verbs, norm))

        check_noun = bool(re.search(r"\b(chek\w*|savdo\w*)\b", norm))

        fail_verbs = r"\b(ur(?:o|a)[lmv]?\w*|urib\s*b(?:o'?|u)m\w*|urmay\w*|chiq(?:a|a)r\w*m\w*|chiq\w*may\w*|chqmay\w*|ishla\w*m\w*|to'?xta\w*|qot\w*|o'?ch\w*|o'?xsha\w*m\w*|blok\w*|ashebka\w*|nosoz\w*|xato\w*)\b"
        has_fail_verb = bool(re.search(fail_verbs, norm))

        if not is_billing_policy_question:
            if (has_pos_noun or check_noun) and (has_act_verb or has_fail_verb):
                return {"intent": "POS_BROKEN", "ai_reply": None}
            if has_fail_verb and (has_pos_noun or check_noun or has_act_verb):
                return {"intent": "POS_BROKEN", "ai_reply": None}
            if re.search(r"\b(ashebka|nosozlik|xatolik)\b", norm):
                return {"intent": "POS_BROKEN", "ai_reply": None}
            if re.search(r"\b(savdo|ish)\s*to'?xta", norm):
                return {"intent": "POS_BROKEN", "ai_reply": None}
            if re.search(r"\b(chek\s*ur|chek\s*chiq)", norm) and (has_fail_verb or has_act_verb):
                return {"intent": "POS_BROKEN", "ai_reply": None}
            if re.search(r"\b(q(?:o'?|u)sh\w*|och\w*|yoq\w*|ul\w*)\s*(?:ber\w*|vor\w*|yubor\w*|ishlat\w*)", norm):
                return {"intent": "POS_BROKEN", "ai_reply": None}

        # 12.1. Narxlar haqida so'rov (PRICE_INFO)
        if re.search(r"\b(oylik\s*(?:to'?lov\s*)?(?:qancha|necha\s*pul|narxi)|yillik\s*(?:to'?lov\s*)?(?:qancha|necha\s*pul|narxi)|xizmat\s*narxi|narxlar\w*|qancha\s*to'?lanadi)\b", norm):
            return {
                "intent": "PRICE_INFO",
                "ai_reply": (
                    f"💰 *Kassa apparatiga xizmat ko'rsatish tariflari:*\n\n"
                    f"• **Oylik abonent to'lovi:** oyiga **100 000 so'm** ({config.COMPANY_NAME} hisob raqamiga to'lanadi)\n"
                    f"• **Yillik Fiskal Modul to'lovi:** yiliga **440 000 so'm** (DUK Yangi Texnologiyalar hisob raqamiga to'lanadi)\n\n"
                    f"To'lov qilish bo'yicha video yoki rasmiy hisob raqam rekvizitlari kerak bo'lsa, bemalol xabar qoldiring."
                )
            }

        # 12.2. Ish vaqti va tartibi (WORKING_HOURS)
        if re.search(r"\b(ish\s*vaqt\w*|ish\s*kun\w*|soat\s*nechagacha|qachongacha\s*ishla\w*|shanba\w*|yakshanba\w*|dam\s*olish\w*)\b", norm):
            return {
                "intent": "WORKING_HOURS",
                "ai_reply": (
                    f"🏢 *{config.COMPANY_NAME} ish tartibi va vaqtlari:*\n\n"
                    f"• **Dushanba — Shanba:** 09:00 dan 18:00 gacha\n"
                    f"• **Yakshanba:** Dam olish kuni\n\n"
                    f"📍 *Manzilimiz:* Qashqadaryo viloyati, Shahrisabz shahar, Sheroziy ko'chasi 1-uy.\n"
                    f"📞 *Telefonlar:* {config.COMPANY_PHONE}, +998 91 945 32 89"
                )
            }

        # 12.3. Z-hisobot / Smena yopish (Z_REPORT)
        if re.search(r"\b(z[\s\-]*hisobot\w*|z[\s\-]*otchet\w*|z[\s\-]*otchyot\w*|x[\s\-]*hisobot\w*|smena\s*yop\w*|kun\s*yop\w*)\b", norm):
            return {
                "intent": "Z_REPORT",
                "ai_reply": (
                    f"📊 *Z-hisobot (Smenani yopish) tartibi:*\n\n"
                    f"1. Kassa apparati ekranidagi asosiy menyudan **«Hisobotlar» (Отчеты)** bo'limiga kiring.\n"
                    f"2. **«Z-hisobot» (Smenani yopish)** bandini tanlang va tasdiqlang.\n"
                    f"3. Apparat kunlik savdo bo'yicha yakuniy fiskal chekni chiqaradi va yangi smena ochiladi.\n\n"
                    f"ℹ️ Kunlik savdo cheklarini har kuni smena yakunida yopish qonuniy talab hisoblanadi."
                )
            }

        # 12.4. Qaytarish cheki / Xato chekni bekor qilish (REFUND_CHECK)
        if re.search(r"\b(qaytarish\s*chek\w*|vozvrat\w*|chek\w*\s*bekor|bekor\s*qil\w*|xato\s*chek\w*|noto'?g'?ri\s*chek\w*|chek\w*\s*qaytar\w*|atkaz\w*|otkaz\w*)\b", norm):
            if re.search(r"\b(video\w*|vedio\w*|vidyo\w*|darslik\w*|qo'?llanma\w*|rolik\w*|atkaz\w*|otkaz\w*)\b", norm):
                return {"intent": "GUIDE_CANCEL_CHECK", "ai_reply": None}
            return {
                "intent": "REFUND_CHECK",
                "ai_reply": (
                    f"↩️ *Xato urilgan chekni bekor qilish (Qaytarish cheki):*\n\n"
                    f"1. Kassa dasturining bosh menyusidan **«Qaytarish» (Возврат)** bo'limiga kiring.\n"
                    f"2. Bekor qilinishi lozim bo'lgan chek raqami yoki fiskal belgisini (FM raqamini) kiriting.\n"
                    f"3. Tovarni tanlab, **«Qaytarish chekini chiqarish»** tugmasini bosing.\n\n"
                    f"Qo'shimcha texnik yordam kerak bo'lsa, xato urilgan chek rasmini yuboring, mutaxassislarimiz yordam berishadi."
                )
            }

        # 12.5. To'lovdan so'ng apparat qachon ochilishi (ACTIVATION_TIME)
        if re.search(r"\b(qachon\s*ochiladi|qachon\s*yoqiladi|qachon\s*ishga\s*tushadi|qachon\s*yonadi|blokdan\s*qachon|qancha\s*vaqtda\s*ochiladi)\b", norm):
            return {
                "intent": "ACTIVATION_TIME",
                "ai_reply": (
                    f"⚡ *To'lov amalga oshirilgach apparat qachon ishga tushadi?*\n\n"
                    f"To'lov qilinib, to'lov kvitansiyasi (chek rasmi) tasdiqlangach, kassa apparati odatda **10-15 daqiqa ichida** avtomatik tarzda blokdan ochiladi va ishlashni boshlaydi.\n\n"
                    f"Agar to'lov qilgan bo'lsangiz, iltimos, to'lov kvitansiyasini (chek rasmi yoki PDF) shu yerga yuboring."
                )
            }

        # 12.6. SIM-karta va Internet aloqasi (SIM_CARD_INFO)
        if re.search(r"\b(sim\s*karta\w*|simkarta\w*|megabayt\w*|trafik\w*)\b", norm):
            return {
                "intent": "SIM_CARD_INFO",
                "ai_reply": (
                    f"📶 *Kassa apparatining SIM-kartasi va Internet aloqasi:*\n\n"
                    f"1. SIM-karta raqamini bilish uchun kassa apparatining **«Sozlamalar» (Настройки) -> «SIM-karta holati»** bo'limiga kiring yoki apparat orqa qopqog'idagi stikerga qarang.\n"
                    f"2. Kassa apparatini SIM-karta o'rniga do'koningizdagi **Wi-Fi** tarmog'iga ulab ham uzluksiz ishlatishingiz mumkin.\n\n"
                    f"SIM-karta raqamini aniqlashda qiyinchilik bo'lsa, apparat orqasidagi stiker rasmini yuboring."
                )
            }

        # 12.7. YTT va JSHSHIR bo'yicha tushuntirish (YTT_JSHSHIR_GUIDE)
        if re.search(r"\b(ytt\b|yakka\s*tartib\w*|inn\s*yo'?q|inn\s*yuq|innimiz\s*yo'?q|jshshir\s*nima|jshshir\s*qayerda|pinfl)\b", norm):
            return {
                "intent": "YTT_JSHSHIR_GUIDE",
                "ai_reply": (
                    f"👤 *Yakka tartibdagi tadbirkorlar (YTT) uchun:*\n\n"
                    f"Agar sizda yuridik shaxsning 9 xonali STIR (INN) raqami bo'lmasa, pasportingizdagi yoki kassa chekining eng pastki qismida ko'rsatilgan **14 xonali JSHSHIR (PINFL)** raqamingizni yuboring.\n\n"
                    f"Bot 14 xonali JSHSHIR raqami orqali ham barcha to'lovlarni to'liq tekshirib bera oladi."
                )
            }

        # 12.8. Kassa apparati qog'ozi (CASSETTE_PAPER)
        if re.search(r"\b(termolenta\w*|kassa\s*qog'?oz\w*|chek\s*qog'?oz\w*|lenta\w*)\b", norm) and not re.search(r"\b(hisobot|kvitansiya|chek\s*chiqarmayapti)\b", norm):
            return {
                "intent": "CASSETTE_PAPER",
                "ai_reply": (
                    f"🧾 *Kassa apparatiga lenta (qog'oz) qo'yish va o'lchami:*\n\n"
                    f"1️⃣ **Lenta qo'yish tartibi:** Kassa apparatining yuqori qismidagi qopqoqni sekin oching. Termolentani qog'oz uchi pastdan chiqadigan holatda ichkariga joylashtiring va lentaning bir uchini 2-3 sm chiqarib qopqoqni zich yoping.\n\n"
                    f"2️⃣ **Lenta o'lchami:** SmartOne va PAX P3 apparatlari uchun standart **57 mm** o'lchamdagi termolenta ishlatiladi.\n\n"
                    f"Lentalarni bizning ofisimizdan yoki kantselyariya do'konlaridan olishingiz mumkin.\n"
                    f"🏢 *Ofisimiz:* Qashqadaryo viloyati, Shahrisabz shahar, Sheroziy ko'chasi 1-uy."
                )
            }

        # 12.9. Yangi apparat sotib olish (BUY_POS)
        if re.search(r"\b(aparat\s*sotib|kassa\s*sotib|yangi\s*aparat|kassa\s*olmoqchi|aparat\s*narxi|kassa\s*narxi|sotib\s*olish)\b", norm):
            return {
                "intent": "BUY_POS",
                "ai_reply": (
                    f"🛒 *Online nazorat kassa apparatlari xaridi:*\n\n"
                    f"Kompaniyamizda zamonaviy **SmartOne** va **PAX P3** online kassa apparatlari mavjud bo'lib, ular Davlat Soliq Qo'mitasi talablariga to'liq javob beradi.\n\n"
                    f"Apparat narxlari, muddatli to'lov va ro'yxatdan o'tkazish bo'yicha mutaxassisimiz siz bilan bog'lanishi uchun telefon raqamingizni yozib qoldiring yoki ofisimizga tashrif buyuring."
                )
            }

        # 13. Salomlashish (GREETING)
        if re.search(r"\b(salom|assalomu\s*alaykum|salomalaykum|hayrli\s*kun|assalom)\b", norm) and len(norm.split()) <= 4:
            return {
                "intent": "GREETING",
                "ai_reply": (
                    f"Assalomu alaykum! *{config.COMPANY_NAME}* rasmiy texnik xizmat ko'rsatish botiga xush kelibsiz.\n\n"
                    f"Kassa apparatingiz bo'yicha qanday yordam bera olaman?"
                )
            }

        # 14. Minnatdorchilik / Umumiy savollar (GENERAL_ANSWER)
        if re.search(r"\b(rahmat|raxmat|tashakkur|katta\s*rahmat|spasibo)\b", norm):
            return {
                "intent": "GENERAL_ANSWER",
                "ai_reply": "Arzimaydi! Kassa apparatingiz doimo benuqson ishlashini tilaymiz. Yana savol yoki murojaatingiz bo'lsa, bemalol murojaat qiling! 😊"
            }
        if re.search(r"\b(tushundim|mayli|xop|xo'p|yaxshi|ok|tushunarli)\b", norm) and len(norm.split()) <= 3:
            return {
                "intent": "GENERAL_ANSWER",
                "ai_reply": "Tushunarli! Kassa apparatingiz bo'yicha biror xizmat yoki qo'shimcha yordam kerak bo'lsa, bemalol xabar qoldiring."
            }
        if re.search(r"\b(manzil|ofis\s*qayerda|qayerda\s*joylashgan|telefon\s*nomer|telefoningiz|ish\s*vaqti)\b", norm):
            return {
                "intent": "GENERAL_ANSWER",
                "ai_reply": (
                    f"🏢 *{config.COMPANY_NAME}*\n"
                    f"📍 *Manzil:* Qashqadaryo viloyati, Shahrisabz shahar, Sheroziy ko'chasi 1-uy.\n"
                    f"📞 *Aloqa telefonlari:* {config.COMPANY_PHONE}, +998 91 945 32 89"
                )
            }

        return None

    def _call_gemini_api(self, model_name, user_prompt, timeout=6):
        """Alohida bitta modelga so'rov yuborish"""
        if not self.api_key or self._gemini_api_disabled:
            return None

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        payload = {
            "contents": [
                {
                    "parts": [{"text": user_prompt}]
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 500,
                "responseMimeType": "application/json"
            }
        }
        req_data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=req_data,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key
            }
        )

        with urllib.request.urlopen(req, timeout=timeout) as response:
            res_json = json.loads(response.read().decode("utf-8"))
            candidates = res_json.get("candidates", [])
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts", [])
            if not parts:
                return None

            text_parts = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text") and not p.get("thought")]
            raw_text = (text_parts[-1] if text_parts else parts[-1].get("text", "")).strip()
            m_json = re.search(r"\{.*?\}", raw_text, re.DOTALL)
            if m_json:
                parsed = json.loads(m_json.group(0))
                intent = parsed.get("intent")
                ai_reply = parsed.get("ai_reply")
                normalized_request = parsed.get("normalized_request")
                return {
                    "intent": intent,
                    "normalized_request": normalized_request if (normalized_request and normalized_request != "null") else None,
                    "ai_reply": ai_reply if (ai_reply and ai_reply != "null") else None
                }
        return None

    def build_action_plan(self, intent: str, text: str, session=None, ai_reply: str=None, normalized_request: str=None) -> dict:
        """
        AI va Bot integratsiyasining aqlli harakatlar rejasi (Action Plan).
        Mijozning imlo xatolar, ko'cha tili yoki shevalarda yozgan matnini chuqur tahlil qilib,
        botga keyingi qadamda qaysi ma'lumotlarni tekshirish yoki qanday harakat qilish lozimligini
        aniq ko'rsatib beradi.
        """
        plan = {
            "intent": intent,
            "normalized_request": normalized_request,
            "underlying_goal": "",
            "next_action": "",
            "explanation": "",
            "ai_reply": ai_reply
        }

        if intent == "POS_BROKEN":
            plan["underlying_goal"] = "Mijoz kassa apparatida chek urmoqchi yoki apparatni ishlatmoqchi, biroq apparat ishlamayapti / bloklangan / xatolik bermoqda."
            plan["next_action"] = "PROCESS_POS_ISSUE"
            plan["explanation"] = "Bot birinchi navbatda INN orqali oylik abonent holatini tekshirishi kerak. Agar oylik qarzdor bo'lsa, to'lov rekviziti beriladi. Agar oylik toza bo'lsa, xatolik (oshibka) sababini aniqlash uchun apparat ekrani rasmi so'raladi. Rasm olingach darhol texnikka ulanadi."

        elif intent == "OFFLINE_LIMIT_ERROR":
            plan["underlying_goal"] = "Mijoz kassa apparatida 406 yoki Day Limit (oflayn rejim / 36889) xatoligi chiqqanligini bildirmoqda. Ushbu xatolik oylik abonentga emas, balki apparatning yillik fiskal modul muddati, internet aloqasi yoki vaqt sozlamalariga bog'liq."
            plan["next_action"] = "PROCESS_OFFLINE_LIMIT"
            plan["explanation"] = "Bot 406 xatoligi sababini tushuntirishi (yillik fiskal modul, internet, soat/vaqt) va apparatning yillik fiskal modul to'lovini tekshirish uchun FM raqamini tekshirishi yoki mijozdan FM so'rashi kerak."

        elif intent == "PAYMENT_HISTORY":
            plan["underlying_goal"] = "Mijoz oylik to'lovlar tarixini va oylar kesimidagi hisobotni bilmoqchi."
            plan["next_action"] = "SHOW_PAYMENT_HISTORY"
            plan["explanation"] = "Bot INN bo'yicha to'lovlar tarixini chiqarib berishi kerak. Agar INN ma'lum bo'lmasa, INN so'raydi."

        elif intent == "PAYMENT_DISPUTE":
            plan["underlying_goal"] = "Mijoz ma'lum bir oy uchun to'lov qilganini, to'lovi ko'rinmay qolganini yoki hisob-kitobdan norozi ekanligini bildirmoqda."
            plan["next_action"] = "HANDLE_PAYMENT_DISPUTE"
            plan["explanation"] = "Bot mijozga biror oydagi qilgan to'lovi to'lov tarixida ko'rinmagan bo'lsa, aynan o'sha oyda to'lagan to'lov kvitansiyasini yuborishni muloyim tushuntirishi lozim."

        elif intent == "ADVANCE_PAYMENT_INQUIRY":
            plan["underlying_goal"] = "Mijoz kelgusi oylar (yanvar va h.k.) yoki oldindan oylik abonent to'lovini to'lamoqchiligini bildirmoqda."
            plan["next_action"] = "HANDLE_ADVANCE_PAYMENT"
            plan["explanation"] = "Bot mijozga bemalol to'lov qilish mumkinligini tushuntirib, klaviaturadagi oylik abonent to'lash tugmasini bosish yoki 'Oylik to'lov to'lash' deb yozishni muloyim aytishi lozim."

        elif intent == "OFFICE_LOCATION":
            plan["underlying_goal"] = "Mijoz kompaniya ofisi, manzili yoki lokatsiyasini so'ramoqda."
            plan["next_action"] = "SEND_OFFICE_LOCATION"
            plan["explanation"] = "Bot ofis manzili, lokatsiya ma'lumotlari va aloqa telefonlarini yuborishi kerak."

        elif intent == "DOWNLOAD_RECEIPT_GUIDE":
            plan["underlying_goal"] = "Mijoz to'lov kvitansiyasini (chek) qanday yuklab olishni bilmoqchi."
            plan["next_action"] = "SEND_RECEIPT_GUIDE"
            plan["explanation"] = "Bot Click/Payme orqali to'lov kvitansiyasini yuklab olish bo'yicha 151-postdagi video qo'llanmani yuborishi kerak."

        elif intent == "ALL_VIDEO_GUIDES":
            plan["underlying_goal"] = "Mijoz barcha video darsliklar ro'yxatini ko'rmoqchi."
            plan["next_action"] = "SEND_ALL_VIDEO_GUIDES"
            plan["explanation"] = "Bot barcha rasmiy video darsliklar ro'yxatini havolalari bilan taqdim etishi kerak."

        elif intent == "GUIDE_DATA_LOAD":
            plan["underlying_goal"] = "Mijoz kassa apparatiga ma'lumotlarni yuklash bo'yicha video qo'llanma so'radi."
            plan["next_action"] = "SEND_DATA_LOAD_GUIDE"
            plan["explanation"] = "Bot 138-postdagi ma'lumotlarni yuklash videosini yuborishi kerak."

        elif intent == "GUIDE_ADD_PRODUCT":
            plan["underlying_goal"] = "Mijoz tovar qo'shish va MXIK kod kiritish videosini so'radi."
            plan["next_action"] = "SEND_ADD_PRODUCT_GUIDE"
            plan["explanation"] = "Bot 15-postdagi tovar qo'shish va MXIK kiritish videosini yuborishi kerak."

        elif intent == "GUIDE_CHANGE_PRICE":
            plan["underlying_goal"] = "Mijoz tovar narxini o'zgartirish bo'yicha video darslik so'radi."
            plan["next_action"] = "SEND_CHANGE_PRICE_GUIDE"
            plan["explanation"] = "Bot 140-postdagi tovar narxini o'zgartirish videosini yuborishi kerak."

        elif intent == "GUIDE_CANCEL_CHECK":
            plan["underlying_goal"] = "Mijoz tovarni atkaz qilish / bekor qilish videosini so'radi."
            plan["next_action"] = "SEND_CANCEL_CHECK_GUIDE"
            plan["explanation"] = "Bot 53-postdagi tovarni atkaz qilish va qayta urish videosini yuborishi kerak."

        elif intent in ["GUIDE_PRINT_CHECK_Z", "Z_REPORT"]:
            plan["underlying_goal"] = "Mijoz chek urish va X/Z hisobot olish videosini so'radi."
            plan["next_action"] = "SEND_PRINT_CHECK_Z_GUIDE"
            plan["explanation"] = "Bot 2-postdagi chek urish va X/Z hisobot videosini yuborishi kerak."

        elif intent == "GUIDE_UPDATE_APP":
            plan["underlying_goal"] = "Mijoz kassa dasturini yangilash videosini so'radi."
            plan["next_action"] = "SEND_UPDATE_APP_GUIDE"
            plan["explanation"] = "Bot 142-postdagi dastur yangilash videosini yuborishi kerak."

        elif intent == "GUIDE_SCANNER_2D":
            plan["underlying_goal"] = "Mijoz 2D skaner ishlatish videosini so'radi."
            plan["next_action"] = "SEND_SCANNER_2D_GUIDE"
            plan["explanation"] = "Bot 27-postdagi 2D skaner videosini yuborishi kerak."

        elif intent in ["GUIDE_DISABLE_MARKING", "GUIDE_MARKIROVKA"]:
            plan["underlying_goal"] = "Mijoz markirovkani o'chirish yoki markirovka xatoligi bo'yicha ko'rsatma so'radi."
            plan["next_action"] = "SEND_DISABLE_MARKING_GUIDE"
            plan["explanation"] = "Bot 139-postdagi markirovkani o'chirish videosini yuborishi kerak."

        elif intent == "CLOCK_PROBLEM":
            plan["underlying_goal"] = "Kassa apparatida soat orqada qolgan yoki vaqt noto'g'ri ko'rsatmoqda."
            plan["next_action"] = "SEND_CLOCK_GUIDE"
            plan["explanation"] = "Bot soatni to'g'irlash video qo'llanmasi va parollarni yuborishi kerak."

        elif intent == "POS_POWER_ISSUE":
            plan["underlying_goal"] = "Mijoz kassa apparati yonmayotgani, yoqilmayotgani yoki zaryad olmayotganini bildirdi."
            plan["next_action"] = "HANDLE_POS_POWER_ISSUE"
            plan["explanation"] = "Bot mijozga apparat zaryadini tekshirish, zaryadkaga qo'yish, orqasidan batareyani chiqarib qayta qo'yib yoqib ko'rish va agar baribir ishlamasa servis markaziga olib kelish bo'yicha aniq ko'rsatma berishi kerak."

        elif intent == "IKPU_ERROR":
            plan["underlying_goal"] = "Kassa apparatida IKPU / tovar kodi bo'yicha xatolik yuzaga kelgan."
            plan["next_action"] = "PROCESS_IKPU"
            plan["explanation"] = "Bot IKPU videosini yuborishi, agar video allaqachon yuborilgan bo'lsa darhol mas'ul texnikka ulashi lozim."

        elif intent == "PAYMENT_METHOD_INQUIRY":
            plan["underlying_goal"] = "Mijoz shotdan (hisob raqamdan) yoki Payme/boshqa ilova orqali to'lash mumkinligini yoki uning videosini so'radi."
            plan["next_action"] = "HANDLE_PAYMENT_METHOD_INQUIRY"
            plan["explanation"] = "Bot mijozga ha bo'ladi deb, to'lov yoki o'tkazmalar bo'limidan hisob raqamga to'lov/rekvizit orqali to'lash mumkinligini va rekvizitlar yuborilganini tushuntirishi lozim."

        elif intent == "PAY_MONTHLY":
            plan["underlying_goal"] = "Mijoz oylik abonent to'lovini amalga oshirmoqchi."
            plan["next_action"] = "SEND_MONTHLY_PAY"
            plan["explanation"] = "Bot oylik to'lov rekvizitlari va Click video qo'llanmasini yuborishi kerak."

        elif intent == "PAY_YEARLY":
            plan["underlying_goal"] = "Mijoz yillik fiskal modul to'lovini to'lamoqchi."
            plan["next_action"] = "SEND_YEARLY_PAY"
            plan["explanation"] = "Bot yillik to'lov hisob raqami rekvizitlarini yuborishi kerak."

        elif intent == "CHECK_MONTHLY":
            plan["underlying_goal"] = "Mijoz oylik to'lovi holatini yoki qarzini bilmoqchi."
            plan["next_action"] = "CHECK_MONTHLY"
            plan["explanation"] = "Bot INN bo'yicha oylik to'lovni tekshirishi yoki INN so'rashi kerak."

        elif intent == "CHECK_YEARLY":
            plan["underlying_goal"] = "Mijoz fiskal modul muddatini tekshirmoqchi."
            plan["next_action"] = "CHECK_YEARLY"
            plan["explanation"] = "Bot FM raqami bo'yicha tekshirishi yoki FM so'rashi kerak."

        elif intent == "CHECK_YEARLY_EXPIRATION":
            plan["underlying_goal"] = "Mijoz yillik fiskal modul qachongacha yetishi yoki qachon tugashini bilmoqchi."
            plan["next_action"] = "EXPLAIN_YEARLY_LIMITATION"
            plan["explanation"] = "Fiskal modulning kelgusi aniq sanasi tizimda ko'rinmasligini, faqat hozir to'lovga kelgan yoki faolligini tekshirish mumkinligini tushuntirishi lozim."

        elif intent == "PAYMENT_MADE":
            plan["underlying_goal"] = "Mijoz to'lov amalga oshirganini bildirdi."
            plan["next_action"] = "REQUEST_RECEIPT"
            plan["explanation"] = "Bot to'lovni hisobga olish uchun kvitansiya (chek rasmi yoki PDF) so'rashi lozim."

        elif intent == "OPERATOR":
            plan["underlying_goal"] = "Mijoz texnik mutaxassis / usta / admin bilan bog'lanmoqchi."
            plan["next_action"] = "CONNECT_OPERATOR"
            plan["explanation"] = "Agar rasm bo'lsa darhol texnikka ulanadi, aks holda apparat ekranidagi muammoni rasmga olib yuborish aytiladi."

        elif intent == "FORGET":
            plan["underlying_goal"] = "Mijoz suhbatni tozalash va unutishni so'ramoqda."
            plan["next_action"] = "RESET_SESSION"
            plan["explanation"] = "Bot sessiya xotirasini tozalab, yangidan boshlashi kerak."

        elif intent == "GENERAL_REKVIZIT":
            plan["underlying_goal"] = "Mijoz to'lov rekvizitini so'radi, lekin oylik yoki yillik ekanligini aytmadi."
            plan["next_action"] = "ASK_REKVIZIT_TYPE"
            plan["explanation"] = "Bot oylik yoki yillik rekvizit kerakligini so'rashi kerak."

        elif intent == "GREETING":
            plan["underlying_goal"] = "Mijoz salomlashdi."
            plan["next_action"] = "REPLY_GREETING"
            plan["explanation"] = "Bot rasmiy salomlashuv va asosiy tugmalarni yuboradi."
            plan["ai_reply"] = None

        elif intent in [
            "GENERAL_ANSWER", "CASSETTE_PAPER", "BUY_POS", "YTT_JSHSHIR_GUIDE",
            "PRICE_INFO", "WORKING_HOURS", "SIM_CARD_INFO", "REFUND_CHECK", "ACTIVATION_TIME"
        ]:
            plan["underlying_goal"] = "Umumiy murojaat, narxlar, ish vaqti, lenta, SIM-karta, yangi apparat xaridi yoki tushuntirish."
            plan["next_action"] = "REPLY_GENERAL"
            plan["explanation"] = "Bot tayyor samimiy javobni qaytaradi."

        elif intent == "WAITING_PROMISE":
            plan["underlying_goal"] = "Mijoz so'ralgan ma'lumotni (INN, FM, rasm, chek) ayni damda tayyorlayotgani yoki hozir yuborishini aytib, kutib turishni so'ramoqda."
            plan["next_action"] = "ACKNOWLEDGE_WAITING"
            plan["explanation"] = "Bot 'Bemalol, men kutib turaman.' deb muloyim javob beradi va kutish holatini saqlab qoladi."
            plan["ai_reply"] = "Bemalol, men kutib turaman."

        else:
            if self.is_domain_relevant(text):
                plan["underlying_goal"] = "Bizning sohamiz bo'yicha maxsus yoki bot tushunmagan savol."
                plan["next_action"] = "NOTIFY_TECHNICIAN_UNCLEAR"
                plan["explanation"] = "Mijozning kassa apparati yoki to'lov bo'yicha maxsus savoli istisno tariqasida mas'ul texnik mutaxassisga ulanadi."
            else:
                plan["underlying_goal"] = "Bizning faoliyatimizga tegishli bo'lmagan, boshqa mavzudagi yoki noaniq murojaat."
                plan["next_action"] = "REPLY_OFF_TOPIC"
                plan["explanation"] = "Bot faqat kassa apparatlari bo'yicha xizmat ko'rsatishini muloyim tushuntiradi, texnikka ulamaydi."
                plan["ai_reply"] = (
                    "Men faqat online nazorat kassa apparatlari (SmartOne / P3) va uning to'lovlari bo'yicha texnik xizmat ko'rsatuvchi botman.\n\n"
                    "Iltimos, kassa apparatingiz, to'lovlaringiz yoki chek bo'yicha murojaatingiz bo'lsa yozing yoki apparat ekranidagi xatolikni rasmga olib yuboring."
                )

        return plan

    def is_domain_relevant(self, text: str) -> bool:
        """Murojaat bizning sohamizga (kassa apparat, chek, kvitansiya, to'lov, nosozlik va hk) tegishli ekanligini aniqlash"""
        if not text:
            return False
        norm = self.normalize_for_ai(text)
        if re.search(r"(36888|36889|406|time[\s_]*past|receipt[\s_]*time)", norm):
            return True
        pattern = r"\b(?:kassa\w*|aparat\w*|apparat\w*|terminal\w*|smartone|smart\s*one|p3|pos|uskuna|chek\w*|kvitansi\w*|kvitansa\w*|to'?lov\w*|tolov\w*|tulov\w*|abonent\w*|abanit\w*|fiskal\w*|modul\w*|fm|stir|inn|jshshir|qarz\w*|avans\w*|xato\w*|nosoz\w*|ishlamay\w*|chek\s*ur\w*|blok\w*|qulflan\w*|soat\w*|vaqt\w*|ikpu|mxik|internet|tarmoq|wifi|sim\s*karta|simkarta|z\s*hisobot|z\s*otchet|ofd|pechat|lenta|sozla\w*|o'?rnat\w*|yangila\w*|proshivka|tovar\w*|narx\w*|skaner\w*|atkaz\w*|qaytarish|hisobot\w*)\b"
        return bool(re.search(pattern, norm))

    def split_multi_queries(self, text: str) -> list:
        """Matndagi bir nechta mustaqil savol va so'rovlarni ajratish"""
        if not text:
            return []
        raw = text.strip()
        pattern = r"(?:\n+|\?+\s+|;\s*|,\s*(?:yana|keyin|qolaversa|shuningdek|hamda)\s+|\b(?:va\s+yana|va\s+keyin|yana\s+bitta\s+savol|yana\s+bir\s+savol|ikkinchi\s+savol(?:im)?)\b)"
        parts = re.split(pattern, raw, flags=re.IGNORECASE)
        cleaned_parts = []
        for p in parts:
            p_clean = p.strip(" ?!,.\t\r\n")
            if len(p_clean) >= 4 and len(p_clean.split()) >= 1:
                cleaned_parts.append(p_clean)
        return cleaned_parts

    def analyze_message(self, text, session=None):
        """
        Mijoz xabarini sun'iy intellekt (Semantik NLP + Google Gemini) orqali tahlil qiladi.
        Bir xabarda bir nechta savol bo'lsa (multi-intent), barcha savollarni alohida-alohida ajratib oladi.
        Natija sifatida to'liq ActionPlan obyektini qaytaradi.
        """
        if not text:
            return None

        clean_text = text.strip()
        digits_only = re.sub(r"\D", "", clean_text)
        if len(digits_only) in [9, 10, 11, 12, 14] and len(clean_text) <= 18:
            return None

        if len(clean_text) < 2:
            return None

        # 0-BOSQICH: Multi-savol tekshiruvi (Bir xabarda 2 yoki undan ortiq savol bo'lsa):
        parts = self.split_multi_queries(clean_text)
        if len(parts) >= 2:
            multi_plans = []
            seen_actions = set()
            for part in parts:
                p_plan = self.analyze_single_message(part, session=session)
                if p_plan and p_plan.get("next_action"):
                    action_key = p_plan.get("next_action")
                    if action_key not in seen_actions:
                        seen_actions.add(action_key)
                        p_plan["sub_text"] = part
                        multi_plans.append(p_plan)

            if len(multi_plans) >= 2:
                print(f"[AI_MULTI] Topilgan mustaqil savollar: {len(multi_plans)} ta -> {[p.get('next_action') for p in multi_plans]}")
                return {
                    "is_multi": True,
                    "plans": multi_plans,
                    "intent": "MULTI_QUERY",
                    "next_action": "EXECUTE_MULTI"
                }

        return self.analyze_single_message(clean_text, session=session)

    def analyze_single_message(self, clean_text, session=None):
        """Yagona savol yoki qismni suhbat konteksti bilan avval Google Gemini AI, zaxirada esa semantik NLP orqali tahlil qilish"""
        if not clean_text or len(clean_text) < 2:
            return None

        norm_fast = self.normalize_for_ai(clean_text)
        # 0-BOSQICH: Qat'iy tizim buyruqlari (/salombot) darhol bajariladi
        if re.search(r"^[\/\\#]?(?:salom[\s_]?bot)(?:@\w+)?(?:\s.*)?$", norm_fast) or re.search(r"^salom\s+bot$", norm_fast) or re.search(r"[\/\\#]salom[\s_]?bot\b", norm_fast):
            return self.build_action_plan("FORGET", clean_text, session=session, normalized_request="Suhbatni tozalash va yangidan boshlash")

        # Tezkor mahalliy tahlil (kodli xatolar himoyasi, kontekst ishora va zaxira rejimi uchun)
        semantic_res = self.detect_semantic_intent(clean_text, session=session)
        semantic_intent = semantic_res.get("intent") if semantic_res else None

        # 1-BOSQICH (ASOSIY AI): Har qanday mijoz xabarini suhbat tarixi va joriy holatdan kelib chiqib Google Gemini AI tahlil qiladi
        if self.api_key and not self._gemini_api_disabled:
            clean_text_prompt = clean_text[:450].replace('"', "'")
            ctx_parts = []
            if session:
                state_desc_map = {
                    "START": "Yangi suhbat boshlandi",
                    "NORMAL": "Oddiy suhbat holati",
                    "AWAITING_INN": "Bot hozir mijozdan STIR (INN) yoki JSHSHIR raqamini kutmoqda",
                    "AWAITING_INN_HISTORY": "Bot hozir mijozdan to'lovlar tarixini chiqarish uchun STIR (INN) yoki JSHSHIR raqamini kutmoqda",
                    "AWAITING_FM": "Bot hozir mijozdan chekdagi FM raqamini kutmoqda",
                    "AWAITING_ERROR_PHOTO": "Bot hozir mijozdan apparat ekranidagi xatolik rasmini kutmoqda",
                    "AWAITING_RECEIPT": "Bot hozir mijozdan to'lov kvitansiyasini (chek/PDF) kutmoqda",
                    "AWAITING_RECEIPT_INN": "Bot kvitansiya uchun STIR (INN) raqamini kutmoqda",
                    "AWAITING_REKVIZIT_CHOICE": "Bot mijozdan oylik yoki yillik rekvizit tanlashini kutmoqda"
                }
                cur_state = getattr(session, "state", "NORMAL") or "NORMAL"
                ctx_parts.append(f"Joriy holat: {cur_state} ({state_desc_map.get(cur_state, cur_state)})")
                if getattr(session, "inn", None):
                    ctx_parts.append(f"Mijoz STIR: {session.inn}")
                if getattr(session, "org_name", None):
                    ctx_parts.append(f"Tashkilot: {session.org_name}")
                if getattr(session, "oylik_holat", None):
                    ctx_parts.append(f"Oylik holati: {session.oylik_holat}")
                if getattr(session, "fm_number", None):
                    ctx_parts.append(f"FM raqami: {session.fm_number}")
                if getattr(session, "fm_holat", None):
                    ctx_parts.append(f"Fiskal modul holati: {session.fm_holat}")
                if getattr(session, "last_topic", None):
                    ctx_parts.append(f"Oxirgi mavzu: {session.last_topic}")
                if getattr(session, "last_intent", None):
                    ctx_parts.append(f"Oxirgi niyat: {session.last_intent}")
                if getattr(session, "offline_limit_error_active", False):
                    ctx_parts.append("406/DayLimit xatoligi faol")
                if getattr(session, "ikpu_video_sent", False):
                    ctx_parts.append("IKPU videosi allaqachon yuborilgan")
                if getattr(session, "clock_video_sent", False):
                    ctx_parts.append("Soat videosi allaqachon yuborilgan")

            ctx = f" ({'; '.join(ctx_parts)})" if ctx_parts else ""

            history_ctx = ""
            if session and hasattr(session, "get_dialog_summary"):
                summary = session.get_dialog_summary(10)
                if summary:
                    history_ctx = f"\n\nOxirgi 8 soatlik suhbat tarixi (Mijoz va Bot):\n{summary}"

            hint_ctx = ""
            if semantic_intent and semantic_intent not in ["UNKNOWN", "GENERAL_ANSWER"]:
                hint_ctx = f"\nDastlabki texnik belgi: {semantic_intent}"

            user_prompt = f"{SYSTEM_PROMPT}{history_ctx}{hint_ctx}\n\nMijozning yangi xabari{ctx}: \"{clean_text_prompt}\""

            now_ts = time.time()
            for model_name in self.models_to_try:
                if now_ts < self._model_cooldown_until.get(model_name, 0):
                    continue
                try:
                    res = self._call_gemini_api(model_name, user_prompt, timeout=4)
                    if res and res.get("intent"):
                        g_intent = str(res["intent"]).strip().upper()
                        g_norm = res.get("normalized_request")
                        g_reply = res.get("ai_reply")

                        # Aniq raqamli texnik xato kodlari va maxsus cheklovlar uchun qat'iy himoya
                        if semantic_intent == "OFFLINE_LIMIT_ERROR" and re.search(r"(?:^|[^\d])(?:406|36889)(?:[^\d]|$)|\b(?:day[\s_]*limit|deylimit|dey[\s_]*limit|store[\s_]*days?[\s_]*limit|oflayn|offlayn|offline|kunlik[\s_]*limit)\b", norm_fast):
                            g_intent = "OFFLINE_LIMIT_ERROR"
                        elif semantic_intent == "CLOCK_PROBLEM" and re.search(r"(36888|time[\s_]*past|receipt[\s_]*time)", norm_fast):
                            g_intent = "CLOCK_PROBLEM"
                        elif semantic_intent == "CHECK_YEARLY_EXPIRATION":
                            g_intent = "CHECK_YEARLY_EXPIRATION"

                        if g_intent != "UNKNOWN":
                            # Agar tayyor mahalliy javob (narxlar, ish vaqti, lenta, SIM-karta) mavjud bo'lib, AI o'sha intentni tasdiqlasa va o'zi bo'sh qaytarsa, tayyor javobni saqlaymiz
                            if not g_reply and semantic_res and semantic_intent == g_intent and semantic_res.get("ai_reply"):
                                g_reply = semantic_res.get("ai_reply")
                            return self.build_action_plan(
                                g_intent,
                                clean_text,
                                session=session,
                                ai_reply=g_reply,
                                normalized_request=g_norm
                            )
                        elif semantic_res and semantic_intent and semantic_intent != "UNKNOWN":
                            return self.build_action_plan(
                                semantic_intent,
                                clean_text,
                                session=session,
                                ai_reply=semantic_res.get("ai_reply"),
                                normalized_request=g_norm
                            )
                        return self.build_action_plan(
                            "UNKNOWN",
                            clean_text,
                            session=session,
                            ai_reply=g_reply,
                            normalized_request=g_norm
                        )
                except urllib.error.HTTPError as http_err:
                    if http_err.code == 401:
                        # Kalit noto'g'ri bo'lsa, qayta-qayta serverni bezovta qilmaslik uchun API chaqiruvni o'chiradi
                        self._gemini_api_disabled = True
                        print(f"[AI_SERVICE] Gemini API kaliti noto'g'ri (401). Mahalliy semantik intellekt to'liq nazoratga oldi.")
                        break
                    if http_err.code in [429, 503]:
                        self._model_cooldown_until[model_name] = time.time() + 10
                    print(f"[AI_SERVICE] Google Gemini ({model_name}) HTTP xatosi ({http_err.code})")
                except Exception as e:
                    self._model_cooldown_until[model_name] = time.time() + 8
                    print(f"[AI_SERVICE] Google Gemini ({model_name}) xatolik: {e}")

        # 2-BOSQICH (ZAXIRA): Agar Gemini API vaqtincha javob bermasa, mahalliy semantik tahlil uzluksiz ishlaydi
        if semantic_res and semantic_res.get("intent"):
            return self.build_action_plan(
                semantic_res["intent"],
                clean_text,
                session=session,
                ai_reply=semantic_res.get("ai_reply")
            )

        return self.build_action_plan("UNKNOWN", clean_text, session=session)


ai_service = AIService()
