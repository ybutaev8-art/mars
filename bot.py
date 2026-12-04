"""
MARS ELEKTRON TEXNIKA MCHJ - Texnik xizmat telegram boti
Asosiy yadro va Telegram API mijozi
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

LOG_PATH = os.path.join(BASE_DIR, "bot_activity.log")

class LoggerWriter:
    def __init__(self, stream, log_file):
        self.stream = stream
        self.log_file = log_file

    def write(self, data):
        if self.stream is not None:
            try:
                self.stream.write(data)
                self.stream.flush()
            except Exception:
                pass
        if self.log_file is not None:
            try:
                self.log_file.write(data)
                self.log_file.flush()
            except Exception:
                pass

    def flush(self):
        if self.stream is not None:
            try:
                self.stream.flush()
            except Exception:
                pass
        if self.log_file is not None:
            try:
                self.log_file.flush()
            except Exception:
                pass

try:
    log_fp = open(LOG_PATH, "a", encoding="utf-8")
except Exception:
    log_fp = None

if sys.stdout is not None and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
if sys.stderr is not None and hasattr(sys.stderr, 'reconfigure'):
    try:
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

sys.stdout = LoggerWriter(sys.stdout, log_fp)
sys.stderr = LoggerWriter(sys.stderr, log_fp)

import time
import json
import threading
import urllib.request
import urllib.parse
import re
import uuid
import difflib
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

import config
from session_manager import session_mgr
from excel_service import excel_service
from ofd_service import ofd_service
from ofd_bridge import ofd_bridge
from ticket_service import ticket_service
from receipt_service import receipt_service
from ai_service import ai_service

MEDIA_CACHE_FILE = os.path.join(config.DATA_DIR, "media_cache.json")

def load_media_cache():
    if os.path.exists(MEDIA_CACHE_FILE):
        try:
            with open(MEDIA_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "oylik_photo_file_id": "AgACAgIAAxkDAANcatMcxciszlvcGKgeVhwmXxUdtwsAAioeaxtujZhKTAWM-wH5y0IBAAMCAAN4AAM9BA",
        "oylik_video_file_id": None
    }

def save_media_cache(cache):
    try:
        with open(MEDIA_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[CACHE] Media cache saqlashda xatolik: {e}")


from telegram_client import TelegramBot
from handlers.media_handlers import MediaHandlersMixin
from handlers.tech_handlers import TechHandlersMixin
from handlers.ai_handlers import AIHandlersMixin
from handlers.excel_handlers import ExcelHandlersMixin
from handlers.callback_handlers import CallbackHandlersMixin



class MarsBotEngine(MediaHandlersMixin, TechHandlersMixin, AIHandlersMixin, ExcelHandlersMixin, CallbackHandlersMixin):
    def __init__(self):
        self.bot = TelegramBot()
        self.executor = ThreadPoolExecutor(max_workers=8)
        self._menu_cleared_chats = set()
        self._last_menu_guard_ts = 0

    def ensure_clean_menu_button(self, chat_id=None, force_commands=False):
        """Telegram 'Открыть' (web_app) tugmasi chiqib qolmasligi uchun menyuni qat'iy 'commands' holatida saqlaydi"""
        try:
            if force_commands:
                self.bot.api_request("setMyCommands", {
                    "commands": [{"command": "salombot", "description": "Suhbatni yangitdan boshlash"}]
                })
                self.bot.api_request("setChatMenuButton", {"menu_button": {"type": "commands"}})
                for uid in list(getattr(session_mgr, "sessions", {}).keys()):
                    uid_str = str(uid)
                    if uid_str.isdigit() and int(uid_str) > 0 and int(uid_str) not in self._menu_cleared_chats:
                        res = self.bot.api_request("setChatMenuButton", {
                            "chat_id": int(uid_str),
                            "menu_button": {"type": "commands"}
                        })
                        if res.get("ok"):
                            self._menu_cleared_chats.add(int(uid_str))
            if chat_id is not None and int(chat_id) > 0 and int(chat_id) not in self._menu_cleared_chats:
                res = self.bot.api_request("setChatMenuButton", {
                    "chat_id": int(chat_id),
                    "menu_button": {"type": "commands"}
                })
                if res.get("ok"):
                    self._menu_cleared_chats.add(int(chat_id))
        except Exception as e_menu:
            print(f"[MENU_GUARD] Xatolik: {e_menu}")

    def normalize_text(self, text):
        """Matnni tahlil qilish uchun qulay holatga keltiradi (xatoliklar, shevalar va imlo xatolarni to'g'irlaydi)"""
        if not text:
            return ""
        t = text.lower().strip()
        # Kirill-lotin unifikatsiyasi va apostroflar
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

        # 'w' harfini 'sh' ga o'tkazish (masalan: iwlamayapti -> ishlamayapti, gaplaw -> gaplash)
        t = re.sub(r"(\w)w(\w)", r"\1sh\2", t)
        t = re.sub(r"\bw(\w+)", r"sh\1", t)
        t = re.sub(r"(\w+)w\b", r"\1sh", t)

        # Takrorlangan ortiqcha harflarni tozalash (yilllik -> yillik, salooom -> salom)
        t = re.sub(r"l{3,}", "ll", t)
        t = re.sub(r"([a-z])\1{2,}", r"\1", t)

        # Dialekt va sheva qo'shimchalari / fe'l shakllari
        t = re.sub(r"\bvotti\b|\bvotdi\b|\bvoti\b", "yapti", t)
        t = re.sub(r"([a-z]+)votti\b|([a-z]+)votdi\b|([a-z]+)voti\b", r"\1yapti", t)
        t = re.sub(r"([a-z]+)yotti\b|([a-z]+)yobdi\b|([a-z]+)yovotti\b", r"\1yapti", t)
        t = re.sub(r"([a-z]+)ebdi\b|([a-z]+)epti\b", r"\1yapti", t)
        t = re.sub(r"([a-z]+)vor([a-z]*)\b", r"\1 yubor\2", t)

        # -moqchi / to'lash fe'l shakllari va dialekt variantlari
        t = re.sub(r"\b(to'?la|tola|tula|o'?tkaz|utkaz|tashla)moqchiydim(da)?\b", r"\1moqchiman", t)
        t = re.sub(r"\b(to'?la|tola|tula)y(da|m)?\b", r"to'lay", t)
        t = re.sub(r"\btul(a\w*)\b", r"to'l\1", t)
        t = re.sub(r"\btulov(\w*)\b", r"to'lov\1", t)

        # Qo'shimchalar va birikmalarni ajratish (oygaham -> oyga ham, uchunam -> uchun ham, manku -> man ku, vb.)
        t = re.sub(r"\buchunam\b|\buchunyam\b", "uchun ham", t)
        t = re.sub(r"([a-z]+)gaham\b", r"\1ga ham", t)
        t = re.sub(r"([a-z]+)gayam\b", r"\1ga ham", t)
        t = re.sub(r"([a-z]+)kaham\b", r"\1ka ham", t)
        t = re.sub(r"([a-z]+)kayam\b", r"\1ka ham", t)
        t = re.sub(r"([a-z]+)uchunam\b", r"\1 uchun ham", t)
        t = re.sub(r"([a-z]+)uchunham\b", r"\1 uchun ham", t)
        t = re.sub(r"([a-z]+)manku\b", r"\1man ku", t)
        t = re.sub(r"([a-z]+)dimku\b", r"\1dim ku", t)

        # O'zbek tilidagi keng tarqalgan so'zlashuv / imlo variantlari
        direct_replacements = {
            "uchunam": "uchun ham", "uchunyam": "uchun ham",
            "man": "men", "manku": "menku",
            "kelasi": "keyingi", "kelesi": "keyingi",
            "ohirigacha": "oxirigacha", "oxirgacha": "oxirigacha", "oxiri": "oxiri", "ohiri": "oxiri",
            "yetishi": "yetishi", "yetadi": "yetadi", "yetmaydi": "yetmaydi", "yetmedi": "yetmaydi",
            "yetar": "yetar", "yetardi": "yetardi",
            "qanaqasiga": "qanaqasiga", "qanaqasigaa": "qanaqasiga",
            "trxnik": "texnik", "tehnik": "texnik", "texnek": "texnik", "tehnek": "texnik",
            "tixnik": "texnik", "txnik": "texnik", "texnk": "texnik", "texnikk": "texnik",
            "tehnikka": "texnikka", "tehnikga": "texnikka", "texnikga": "texnikka",
            "admen": "admin", "admn": "admin", "adminn": "admin", "adminka": "admin", "adming": "adminga",
            "operatr": "operator", "aparatr": "operator", "aperatr": "operator",
            "opirator": "operator", "opiratr": "operator", "oprator": "operator",
            "mutahassis": "mutaxassis", "mutaxasis": "mutaxassis", "mutahasis": "mutaxassis",
            "mutassis": "mutaxassis", "spetsialist": "mutaxassis", "spesialist": "mutaxassis",
            "usda": "usta", "ustala": "ustalar",
            "apparat": "aparat", "oparat": "aparat", "opparat": "aparat", "aprat": "aparat",
            "kasa": "kassa", "kasssa": "kassa",
            "termenal": "terminal", "tirmenal": "terminal", "tirminal": "terminal",
            "feskal": "fiskal", "fiskl": "fiskal", "feskall": "fiskal", "fiskil": "fiskal", "fescal": "fiskal",
            "madul": "modul", "modil": "modul",
            "abanent": "abonent", "abanit": "abonent", "abonint": "abonent", "abament": "abonent", "abonet": "abonent",
            "yilik": "yillik", "yilllik": "yillik",
            "rekvizeti": "rekvizit", "rekviziti": "rekvizit", "rakvizit": "rekvizit",
            "rikvizit": "rekvizit", "rekvizet": "rekvizit", "rekvizid": "rekvizit",
            "vedio": "video", "vidyo": "video", "vedyo": "video", "vidio": "video",
            "shotini": "hisob raqam", "shoti": "hisob raqam", "shot": "hisob raqam",
            "shotdan": "hisob raqamdan", "shottan": "hisob raqamdan", "schyotdan": "hisob raqamdan",
            "schetdan": "hisob raqamdan", "shotgayam": "hisob raqamga", "shotga": "hisob raqamga",
            "qullanma": "qo'llanma", "qullanmasi": "qo'llanma",
            "kiyingi": "keyingi", "kengi": "keyingi", "keyngi": "keyingi", "kenggi": "keyingi",
            "quygandim": "qo'ygandim", "quygandimku": "qo'ygandimku", "quydim": "qo'ydim", "quydimku": "qo'ydimku",
            "quyganman": "qo'yganman", "quyganmanku": "qo'yganmanku", "quygandik": "qo'ygandik", "quyganmiz": "qo'yganmiz",
            "quymoqchi": "qo'ymoqchi", "quyildi": "qo'yildi", "quyilgan": "qo'yilgan",
            "tulamoqchiydimda": "to'lamoqchiman", "tulamoqchiydim": "to'lamoqchiman", "tulamoqchi": "to'lamoqchi", "tulamoqchiman": "to'lamoqchiman", "tulay": "to'lay", "tulasam": "to'lasam", "tulasa": "to'lasa",
            "tolamoqchiydimda": "to'lamoqchiman", "tolamoqchiydim": "to'lamoqchiman", "tolamoqchi": "to'lamoqchi", "tolamoqchiman": "to'lamoqchiman", "tolay": "to'lay", "tolasam": "to'lasam", "tolasa": "to'lasa",
            "utkazmoqchiydimda": "o'tkazmoqchiman", "utkazmoqchiydim": "o'tkazmoqchiman", "utkazmoqchi": "o'tkazmoqchi", "utkazmoqchiman": "o'tkazmoqchiman",
            "tashlamoqchiydimda": "tashlamoqchiman", "tashlamoqchiydim": "tashlamoqchiman", "tashlamoqchi": "tashlamoqchi", "tashlamoqchiman": "tashlamoqchiman",
            "tulov": "to'lov", "tolov": "to'lov", "tulash": "to'lash", "tolash": "to'lash",
            "tulovlar": "to'lovlar", "tolovlar": "to'lovlar", "tulovlari": "to'lovlari", "tolovlari": "to'lovlari",
            "tulovim": "to'lovim", "tolovim": "to'lovim", "tulovimiz": "to'lovimiz", "tolovimiz": "to'lovimiz",
            "tulanadi": "to'lanadi", "tolanadi": "to'lanadi",
            "tulovdim": "to'lagandim", "to'lovdim": "to'lagandim", "tolovdim": "to'lagandim",
            "tulovdimku": "to'lagandimku", "to'lovdimku": "to'lagandimku", "tolovdimku": "to'lagandimku",
            "tulovdik": "to'lagandik", "to'lovdik": "to'lagandik", "tolovdik": "to'lagandik",
            "tulagandim": "to'lagandim", "tulagandimku": "to'lagandimku", "tulaganman": "to'laganman", "tulaganmanku": "to'laganmanku",
            "tuladim": "to'ladim", "tuladimku": "to'ladimku", "tulaganmiz": "to'laganmiz", "tulagandik": "to'lagandik",
            "tolagan": "to'lagan", "tolab": "to'lab", "tolagandim": "to'lagandim", "tolaganman": "to'laganman",
            "toladim": "to'ladim", "toladimku": "to'ladimku", "tolaganmiz": "to'laganmiz", "tolagandik": "to'lagandik",
            "utkazdim": "o'tkazdim", "utkazdik": "o'tkazdik", "utkazildi": "o'tkazildi", "utkazish": "o'tkazish", "utkazib": "o'tkazib",
            "otkazdim": "o'tkazdim", "otkazdik": "o'tkazdik", "tashavordim": "tashladim", "utkazvordim": "o'tkazdim",
            "tulanmagan": "to'lanmagan", "tulangan": "to'langan", "tulagan": "to'lagan", "tulab": "to'lab",
            "buladi": "bo'ladi", "bulsa": "bo'lsa", "bulgan": "bo'lgan", "bulishi": "bo'lishi", "bular": "bo'lar",
            "qande": "qanday", "kere": "kerak", "kereg": "kerak", "keredi": "kerak",
            "cheka": "chek", "cek": "chek",
            "bogla": "bog'la", "boglang": "bog'lang", "boglanish": "bog'lanish", "boglavor": "bog'la", "boglaw": "bog'lash",
            "kurib": "ko'rib", "korib": "ko'rib", "beriyla": "bering", "berila": "bering", "berin": "bering",
            "qazr": "qarz", "qarzm": "qarzim", "ishlamyapti": "ishlamayapti", "iwlamayapti": "ishlamayapti",
            "ishlamayapdi": "ishlamayapti", "ishlamapti": "ishlamayapti", "ishlamidi": "ishlamaydi", "ishlameydi": "ishlamaydi",
            "notugri": "noto'g'ri", "notogri": "noto'g'ri", "noto'gri": "noto'g'ri",
            "tugirlash": "to'g'irlash", "tugirla": "to'g'irla", "tugirlayman": "to'g'irlayman",
            "togirlash": "to'g'irlash", "togirla": "to'g'irla", "togirlayman": "to'g'irlayman",
            "tugirlab": "to'g'irlab", "togirlab": "to'g'irlab"
        }

        words = re.findall(r"[a-z0-9']+", t)
        res_words = []
        canonical_list = [
            "texnik", "operator", "admin", "mutaxassis", "usta",
            "aparat", "kassa", "fiskal", "modul", "abonent",
            "oylik", "yillik", "rekvizit", "video", "qarz", "bog'la",
            "chaqir", "ishlamayapti", "tekshir", "to'lov"
        ]

        # Aynan oylik va yillik so'zlarini adashtirmaslik uchun alohida ro'yxat
        exact_keys = {"oylik", "oylikni", "oylikka", "oylikchi", "oyliknichi", "yillik", "yillikni", "yillikka", "yillikchi", "yilliknichi"}

        for w in words:
            clean_w = w.replace("'", "")
            if w in direct_replacements:
                res_words.append(direct_replacements[w])
            elif clean_w in direct_replacements:
                res_words.append(direct_replacements[clean_w])
            elif clean_w in exact_keys:
                res_words.append(w)
            elif len(clean_w) >= 4 and clean_w not in [c.replace("'", "") for c in canonical_list]:
                matches = difflib.get_close_matches(clean_w, [c.replace("'", "") for c in canonical_list], n=1, cutoff=0.82)
                if matches:
                    matched = [c for c in canonical_list if c.replace("'", "") == matches[0]][0]
                    res_words.append(matched)
                else:
                    res_words.append(w)
            else:
                res_words.append(w)

        res_text = " ".join(res_words)
        res_text = res_text.replace("[", "").replace("]", "")
        return res_text

    def is_bot_intro_query(self, norm_text):
        if self.is_technician_request(norm_text):
            return False
        """Bot kimligi, vazifasi yoki imkoniyatlari haqidagi so'rovlar"""
        phrases = [
            "sen kimsan", "siz kimsiz", "kimsan", "kimsiz",
            "nima qila olasan", "nima qila olasiz", "nima qilasiz", "nima qilasan",
            "nima ish qilasan", "nima ish qilasiz", "vazifang nima", "vazifangiz nima",
            "bot vazifasi", "bu qanaqa bot", "bu nima bot", "qanday bot", "nimalar qila olasan",
            "kim bu bot", "nima bu bot", "qanday yordam bera olasan", "qanaqa xizmat",
            "nima xizmat", "nima yordam", "nima bilasan", "nima qila oladi bu bot"
        ]
        if any(p in norm_text for p in phrases):
            return True
        if ("kim" in norm_text or "nima" in norm_text) and ("san" in norm_text or "siz" in norm_text or "bot" in norm_text):
            if "qarz" not in norm_text and "to'la" not in norm_text and "ishlamay" not in norm_text:
                return True
        return False

    def get_duty_explanation_text(self, session=None):
        """Bot o'z vazifasini qisqa va tushunarli tarzda tushuntirib berishi"""
        text = (
            f"🤖 Men *{config.COMPANY_NAME}* ning online nazorat kassa apparatlari (SmartOne, P3) bo'yicha texnik xizmat ko'rsatuvchi botiman.\n\n"
            f"Men faqat kassa apparatlari bo'yicha quyidagi vazifalarni bajara olaman:\n"
            f"• 🛠 *Kassa apparatidagi muammolarni ko'rib berish* (aparat ishlamay qolganda)\n"
            f"• 💳 *Oylik abonent to'lovini tekshirish* (STIR / INN bo'yicha) va to'lash\n"
            f"• 📟 *Yillik Fiskal Modul (FM) to'lovini tekshirish* va to'lash\n"
            f"• 📊 *Yil davomida to'langan oylar hisobotini ko'rsatish*\n"
            f"• 👨‍💻 *Mas'ul texnik mutaxassis (admin) bilan bog'lash*\n\n"
            f"⚠️ Boshqa mavzulardagi savollarga javob bera olmayman.\n\n"
            f"Iltimos, kassa apparatingiz yoki to'lovlaringiz bo'yicha murojaatingiz bo'lsa yozing!"
        )
        if session and session.state == "AWAITING_INN":
            text += "\n\n👉 *Eslatma:* Kassa apparatingizni tekshirish uchun tashkilotingizning *STIR (INN)* yoki *JSHSHIR* raqamini yuboring."
        elif session and session.state == "AWAITING_FM":
            text += "\n\n👉 *Eslatma:* Fiskal modulni tekshirish uchun chekning pastki qismidagi *FM raqami*ni yuboring."
        return text

    def is_greeting(self, norm_text):
        greetings = ["salom", "assalom", "assalomu alaykum", "salomaleykum", "salom aleykum", "privet", "zdravstvuyte"]
        words = norm_text.split()
        if any(norm_text == g for g in greetings):
            return True
        if len(words) <= 3 and any(w in ["salom", "assalom", "assalomu", "aleykum", "alaykum"] for w in words):
            return True
        return False

    def is_forget_or_reset(self, norm_text, text=""):
        """Mijoz haqidagi ma'lumotni unutish uchun FAQAT /salombot buyrug'i amal qiladi"""
        raw = f"{text or ''} {norm_text or ''}".strip().lower()
        if not raw:
            return False
        # Faqat /salombot, /salom bot, \salombot, \salom bot, /salom_bot, salombot
        if re.search(r"^[\/\\#]?(?:salom[\s_]?bot)(?:@\w+)?(?:\s.*)?$", raw):
            return True
        if re.search(r"^salom\s+bot$", raw):
            return True
        if re.search(r"[\/\\#]salom[\s_]?bot\b", raw):
            return True
        return False

    def execute_full_reset(self, user_id, chat_id, first_name, reply_to_id=None):
        """Mijoz bilan bo'lgan barcha suhbat, xotira, INN, FM, tashkilot nomi va tiketlarni butunlay unutish va yangi mijozdek qabul qilish"""
        session_mgr.reset_session(user_id, chat_id=chat_id)
        ticket_service.close_ticket(user_id, chat_id=chat_id)
        # Yangi toza sessiyani faollashtiramiz va uni yangi mijoz sifatida belgilaymiz (boshqa odamlarning INN ma'lumotlarini olmasligi uchun)
        clean_session = session_mgr.get_session(user_id, chat_id=chat_id, first_name=first_name)
        clean_session.is_reset_fresh = True
        clean_session.inn = None
        clean_session.org_name = None
        clean_session.fm_number = None
        clean_session.state = "START"
        clean_session.dialog_history = []
        session_mgr.save_sessions()

        resp = (
            f"Assalomu alaykum, *{first_name}*!\n\n"
            f"Men *{config.COMPANY_NAME}* ning online nazorat kassa apparatlari (SmartOne / P3) bo'yicha texnik xizmat ko'rsatuvchi rasmiy telegram botiman.\n\n"
            f"🔄 Siz bilan bo'lgan avvalgi barcha suhbat ma'lumotlari xotiradan butunlay tozalandi va unutildi. Sizni yangi mijoz sifatida qabul qilamiz!\n\n"
            f"🔧 *Bot imkoniyatlari:*\n"
            f"• Aparatdagi muammolarni aniqlash va bartaraf etish\n"
            f"• Oylik abonent to'lovini tekshirish (STIR / INN yuboring)\n"
            f"• Oylik to'lov qilish rekvizitlari va video darsligi\n"
            f"• Yillik Fiskal Modul to'lovini tekshirish (FM raqamini yuboring)\n"
            f"• Yillik to'lov rekvizitlari va qo'llanmasi\n"
            f"• Mas'ul texnik xodim (admin) bilan bog'lanish\n\n"
            f"Savolingiz yoki murojaatingizni yozib qoldirishingiz mumkin!"
        )
        self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())

    def is_waiting_promise(self, norm_text, text="", session=None):
        """Mijoz kutib turishni yoki so'ralgan ma'lumotni hozir yuborishini (hoz tashlayman, hozir tashlab yuboraman, kutib turing, 1 minut, topvolay va h.k.) bildirishi"""
        raw = f"{text or ''} {norm_text or ''}".strip().lower()
        if not raw:
            return False

        if re.search(r"\b(pul\s*tashladim|100\s*ming|440\s*ming|to'?lov\s*qildim|to'?ladim)\b", raw):
            return False

        waiting_exact = [
            "hozir", "xozir", "hoz", "hozr", "xoz", "hozircha", "xozircha",
            "hozir tashlayman", "xozir tashlayman", "hozir tashiman", "xozir tashiman",
            "hoz tashlayman", "hoz tashiman", "hoz tashayman", "hoz tashvoraman",
            "hozir tashlab yuboraman", "hoz tashlab yuboraman", "hozir tashab yuboraman",
            "hozir tashayman", "xozir tashayman", "hozir tashay", "xozir tashay",
            "hozir yuboraman", "xozir yuboraman", "hozir yuboray", "xozir yuboray", "hoz yuboraman",
            "hozir beraman", "xozir beraman", "hozir tashvoraman", "xozir tashvoraman",
            "hozir jo'nataman", "hozir jonataman", "hozir junataman", "hoz jo'nataman",
            "kutib turing", "kutib turila", "kutib turinglar", "kutib tur", "kuting", "kutinglar",
            "bir minut", "bir daqiqa", "bir pas", "bir sekund", "1 minut", "1 daqiqa", "1 min", "1 sekund", "2 minut", "3 minut", "5 minut",
            "pas turing", "sal turing", "sal kutib turing", "pas kutib turing",
            "hozir topay", "xozir topay", "hozir qarayman", "xozir qarayman", "qaraychi",
            "hozir qidirayapman", "qidirayapman", "tayyorlayapman", "hozir topib beraman",
            "topib beraman", "qarab ko'ray", "qarab koray", "qidirib ko'ray", "ko'raychi", "kuraychi",
            "hozir olaman", "hozir yozaman", "hozir olib beraman",
            "hozir rasmga olaman", "hozir rasmga olib tashlayman", "hozir chekini topay"
        ]
        if norm_text in waiting_exact or raw in waiting_exact:
            return True

        # Regex orqali keng qamrovli tekshiruv (sheva va imlo xatolar uchun):
        if (
            re.search(r"\b(?:hozir|xozir|hoz|hozr|xoz)\b.*?\b(?:tashla\w*|tashi\w*|yubor\w*|ber\w*|tashay\w*|jo'?nat\w*|jonat\w*|junat\w*|tashvor\w*|top\w*|qidir\w*|qara\w*|k(?:o'?|u)r\w*|yoz\w*|ol\w*|opchiq\w*|ober\w*|ayt\w*|rasm\w*|chek\w*|tushir\w*)\b", raw)
            or re.search(r"\b(?:tashla\w*|tashi\w*|yubor\w*|ber\w*|jo'?nat\w*|jonat\w*)\s*(?:yubor\w*|qo'?y\w*|ber\w*)\b", raw)
            or re.search(r"\b(?:kutib\s*tur\w*|kuting\w*|kutb\s*tur\w*|(?:1|2|3|5|bir|ikki|uch|besh)\s*(?:daqiqa|minut|min|pas|sekund)|sal\s*tur\w*|pas\s*tur\w*|hozir\s*top\w*|topvol\w*|hozircha|xozircha|tayyorlayapman|tayyorlab\s*ol\w*)\b", raw)
            or re.search(r"\b(?:topvol\w*|topay|topib\s*ol\w*|qidir\w*|qarab\s*ol\w*|chekdan\s*qara\w*|chekni\s*top\w*)\b", raw)
            or re.search(r"^(?:(?:1|2|3|5|bir|ikki)\s*(?:daqiqa|minut|min|sekund)|hozir|hoz|kutib\s*tur\w*|sal\s*tur\w*)$", raw)
        ):
            return True

        # Agar sessiya kutish holatida bo'lsa va mijoz qisqa tasdiqlash bildirsa:
        current_state = getattr(session, "state", "NORMAL") if session else "NORMAL"
        if current_state in ["AWAITING_INN", "AWAITING_FM", "AWAITING_ERROR_PHOTO", "AWAITING_RECEIPT", "AWAITING_RECEIPT_INN"]:
            if norm_text in ["xop", "xo'p", "hop", "mayli", "yaxshi", "boldi", "bo'ldi", "ok", "hop hozir", "xop hozir", "hop buladi", "xop bo'ladi", "tushundim", "hop tushundim", "xop tushundim", "hop tashlayman", "xop tashlayman"]:
                return True

        return False

    def is_domain_relevant(self, text: str, norm_text: str = "") -> bool:
        """Murojaat kassa apparati, chek, to'lov, kvitansiya, terminal yoki texnik xizmatimizga tegishli ekanligini aniqlash"""
        if self.is_time_past_error(text) or self.is_time_past_error(norm_text):
            return True
        raw = f"{text or ''} {norm_text or ''}".lower()
        if not raw.strip():
            return False
        pattern = r"\b(?:kassa\w*|aparat\w*|apparat\w*|terminal\w*|smartone|smart\s*one|p3|pos|uskuna|chek\w*|kvitansi\w*|kvitansa\w*|to'?lov\w*|tolov\w*|tulov\w*|abonent\w*|abanit\w*|fiskal\w*|modul\w*|fm|stir|inn|jshshir|qarz\w*|avans\w*|xato\w*|nosoz\w*|ishlamay\w*|chek\s*ur\w*|blok\w*|qulflan\w*|soat\w*|vaqt\w*|ikpu|mxik|internet|tarmoq|wifi|sim\s*karta|simkarta|z\s*hisobot|z\s*otchet|ofd|pechat|lenta|sozla\w*|o'?rnat\w*|yangila\w*|proshivka|tovar\w*|narx\w*|skaner\w*|atkaz\w*|qaytarish|hisobot\w*|36888|36889|406)\b"
        return bool(re.search(pattern, raw))

    def is_keyboard_button_text(self, text: str, norm_text: str) -> bool:
        """Mijoz klaviaturadagi tayyor tugmalarni bosganda yuboriladigan standart xabarlarni aniqlash"""
        if not text:
            return False
        clean_t = text.strip()
        # Agar xabar 45 belgidan uzun bo'lsa yoki unda bir nechta savol bo'lsa, bu tugma emas!
        if len(clean_t) > 45 or any(sep in clean_t.lower() for sep in [" va yana ", " va keyin ", " yana ", "?", "\n", ";"]):
            return False
        t_low = text.lower()
        norm = (norm_text or "").lower()
        btn_keywords = [
            "fiskal modul to'lovini tekshir",
            "fiskal modul tolovini tekshir",
            "fiskal modul to'lovini tekshirish",
            "fiskal modul tolovini tekshirish",
            "oylik abonent to'lov",
            "oylik abonent tolov",
            "oylik to'lov hisob raqami",
            "oylik tolov hisob raqami",
            "yillik fiskal modul to'lov",
            "yillik fiskal modul tolov",
            "yillik to'lov hisob raqami",
            "yillik tolov hisob raqami",
            "to'lovlar tarixi",
            "tolovlar tarixi",
            "tulovlar tarixi",
            "to'lov tarixi",
            "tolov tarixi",
            "tulov tarixi",
            "to'lovlarim tarixi",
            "to'lov tarixim",
            "to'lovlar tarixi va hisoboti",
            "tolovlar tarixi va hisoboti",
            "to'lovlar tarixi va xisoboti",
            "tolovlar tarixi va xisoboti",
            "tulovlar tarixi va xisoboti",
            "to'lov hisoboti",
            "tolov hisoboti",
            "tulov hisoboti",
            "to'lovlar hisoboti",
            "tolovlar hisoboti",
            "oylik tarixi",
            "oylik to'lovlar tarixi",
            "tarixni ko'rsat",
            "tarixini ko'rsat",
            "tarixini ber",
            "texnik bilan bog'lan",
            "texnik bilan boglan",
            "oylik to'lov rekviziti",
            "oylik tolov rekviziti",
            "yillik to'lov rekviziti",
            "yillik tolov rekviziti",
            "soat va vaqtni to'g'rilash",
            "soat va vaqtni togirlish",
            "soat va vaqtni to'g'irlash",
            "soatni to'g'rilash",
            "soatni togirlish",
            "soatni to'g'irlash"
        ]
        return any(k in t_low or k in norm for k in btn_keywords)

    def is_monthly_pay_info(self, norm_text, session=None):
        """Oylik to'lovni TO'LASH, REKVIZIT, VIDEO yoki QANDAY TO'LASH so'rovi"""
        if self.is_waiting_promise(norm_text, session=session):
            return False

        # Yillik / Fiskal modul bo'lsa, bu yerga kirmaydi
        if any(y in norm_text for y in ["yillik", "fiskal", "modul", "fm"]):
            return False

        pattern_monthly_status = r'(?:\b(oylikchi|oyliknichi|oyligichi|abonentchi|abonentnichi)\b|\b(?:oylik|abonent)\s*(?:t(?:o\'?|o|u)lov)?[\-_]?(?:ichi|chi)\b|\b(?:oylik|abonent)\s+(?:t(?:o\'?|o|u)lov\w*\s+)?(?:qanday|qannay|holati|bormi|qancha)\b)'
        if re.search(pattern_monthly_status, norm_text):
            return True

        # Agar qarzni tekshirish yoki qancha qarz borligini bilish so'ralayotgan bo'lsa, tekshirishga o'tadi
        if any(c in norm_text for c in [
            "tekshir", "tekshirish", "tekshirib", "qancha qarz", "qarzim qancha",
            "qarz bormi", "qarzdorlik qancha", "qancha to'lashim kerak", "proverit"
        ]):
            return False

        # Agar to'lovlar tarixi, hisobot yoki to'lab bo'linganligi/norozilik bildirilayotgan bo'lsa, bu rekvizit/video emas!
        if any(h in norm_text for h in [
            "tarix", "hisobot", "xisobot", "oyma-oy", "oyma oy", "kesimida",
            "to'laganman", "to'lagandim", "to'lab qo'ygan", "to'lab qo'ydim", "to'lab qo'ygandim",
            "to'lab bo'lgan", "to'lab bo'ldik", "to'lagandik", "to'laganmiz", "to'ladim",
            "tulovdim", "to'lovdim", "tolovdim", "tuladim", "toladim", "tulaganman", "tolaganman",
            "utgan oy", "o'tgan oy", "oldingi oy", "avvalgi oy",
            "yetadigan", "qani", "nega qarz", "nimaga qarz", "qayerdan qarz", "qarzim yo'q",
            "adash", "xato", "noto'g'ri", "notugri", "noyugri", "avans", "oldindan to'la", "ortiqcha"
        ]) or re.search(r"\b\w+ku\b", norm_text):
            return False

        # Boshqa to'lov usullari (shotdan o'tkazish, Payme/Uzum/Alif yoki boshqa video) so'ralgan bo'lsa
        if self.is_payment_method_inquiry(norm_text):
            return False

        if self.is_monthly_check_query(norm_text):
            return False

        # 1. Qisqa aniq to'lash so'zlari va iboralar
        monthly_short_words = [
            "oylik to'lash", "oylik tolash",
            "oylik rekvizit", "oylik rekviziti", "oylik rekvizeti",
            "abonent to'lash", "abonent tolash"
        ]
        if norm_text in monthly_short_words:
            return True

        # Kontekst: Agar avval yillik to'lov haqida so'ralgan bo'lsa va hozir oylik haqida qisqa so'ralsa
        if session and getattr(session, "last_topic", None) == "pay_yearly":
            if any(m in norm_text for m in ["oylik", "abonent", "oyiga"]):
                if not any(c in norm_text for c in ["tekshir", "qarz", "muddat"]):
                    return True

        # 2. Rekvizit so'zi qatnashgan bo'lsa va oylik / abonent / to'lov bilan bog'liq bo'lsa
        if "rekvizit" in norm_text and any(w in norm_text for w in ["oylik", "abonent", "to'lov"]):
            return True

        # 3. Oylik / abonent haqida qanday to'lash, to'lash tartibi, video, rekvizit, click
        has_monthly = any(m in norm_text for m in ["oylik", "abonent", "oyiga"])
        pay_actions = [
            "to'lash", "tolash", "tulash", "to'lasam", "tolasam", "to'layman", "to'lasa", "to'lamoqchi", "to'lashga", "to'lash tartibi",
            "to'lov", "tolov", "tulov", "qanday", "qayerga", "tartibi", "video", "qo'llanma", "darslik", "click", "hisob raqam",
            "rekvizit", "pul tashla", "to'lov qilish", "to'lov qilsam"
        ]
        if has_monthly and (any(p in norm_text for p in pay_actions) or re.search(r"\b(t(?:o'?|o|u)la\w*|o'?tkaz\w*|utkaz\w*|tashla\w*|shot\w*|hisob\s*raqam|rekvizit\w*|click\w*)\b", norm_text)):
            return True

        # 4. Agar umumiy "qanday to'lasam bo'ladi" / "qanday to'layman" deb yozilgan bo'lsa (har qanday shevada)
        pay_phrases = [
            "qanday to'lasam", "qanday to'layman", "qanday to'lasa bo'ladi", "qanday to'lash mumkin", "qayerga to'layman",
            "qannay tulaman", "qannay to'layman", "qannay tolayman", "qanday tulaman", "qannay tolasam",
            "qanaqa to'layman", "qanaqa tolayman", "qanaqa qilib to'laymiz", "buni qanday to'layman", "qanday to'layman buni",
            "qayerga to'lasam", "qayerga tolayman", "qayerga tulayman", "shot bering", "hisob raqam bering", "clickdan qanday"
        ]
        if any(w in norm_text for w in pay_phrases):
            return True

        # 5. Kontekst: agar suhbat oylik to'lov, qarz yoki to'lovlar tarixi haqida bo'lgan bo'lsa:
        if session and getattr(session, "last_topic", None) in ["payment_history", "payment_dispute", "check_monthly", "pay_monthly"]:
            if any(w in norm_text for w in ["to'lay", "to'lash", "tulash", "tulay", "tolash", "tolay", "shot", "click", "rekvizit"]):
                return True

        return False

    def is_advance_payment_query(self, norm_text, text=""):
        """Mijoz kelgusi oylar (yanvar, fevral, kelasi oy, keyingi yil va h.k.) yoki oldindan to'lov qilmoqchiligini bildirganda"""
        t = f"{text or ''} {norm_text or ''}".lower()
        has_dispute_indicators = bool(
            re.search(r"\b(t(?:o'?|o|u)l(?:a|o|u)v?dim\w*|t(?:o'?|o|u)l(?:a|o|u)gandim\w*|t(?:o'?|o|u)l(?:a|o|u)ganman\w*|nimaga|nega|qani|k(?:o'?|u)rinmay\w*|chiqmay\w*|tushmagan\w*|tushmabdi|xato\w*|noto'?g'?ri\w*|notugri\w*|adash\w*|yo'?qku)\b", t) or
            re.search(r"\b\w+ku\b", t)
        )
        if has_dispute_indicators:
            return False

        if (
            re.search(r"\b(yanvar\w*|fevral\w*|mart\w*|aprel\w*|may\w*|iyun\w*|iyul\w*|avgust\w*|sentabr\w*|oktabr\w*|noyabr\w*|dekabr\w*|kelgusi\w*|kelasi\w*|keyingi\w*|kiyingi\w*|oldindan\w*|oldinga\w*|yangi\s*yil\w*)\b", t) and
            re.search(r"\b(t(?:o'?|o|u)lab\s*q(?:o'?|u)y\w*|t(?:o'?|o|u)lasam\s*(?:b(?:o'?|o)ladimi|mumkinmi|chi)?|t(?:o'?|o|u)lasa\s*b(?:o'?|o)ladimi|t(?:o'?|o|u)lov\s*(?:qilsam|qilmoqchi\w*|qilish\w*|qilmoqchimiz)\b|t(?:o'?|o|u)lamoqchiman\w*|t(?:o'?|o|u)lab\s*q(?:o'?|u)ymoqchiman\w*|t(?:o'?|o|u)lov\s*qilib\s*q(?:o'?|u)y\w*|oldindan\s*t(?:o'?|o|u)la\w*)\b", t)
        ):
            return True

        if re.search(r"\b(?:oldindan|oldinga)\s+(?:ham\s+)?t(?:o'?|o|u)l\w+", t):
            return True
        if re.search(r"\b(?:yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|oktabr|noyabr|dekabr)\s+(?:oyi\s+)?(?:uchun\s+|ga\s+)?(?:ham\s+)?(?:hozir\s+)?(?:oldindan\s+)?(?:t(?:o'?|o|u)lab\s*q(?:o'?|u)y\w*|t(?:o'?|o|u)lasam|t(?:o'?|o|u)lamoqchi\w*|t(?:o'?|o|u)lov\s*qil\w*)", t):
            return True
        return False

    def is_monthly_check_query(self, norm_text):
        """Oylik to'lovni TEKSHIRISH bo'yicha so'rov (tugagan, kelgan, qancha qarz, tekshirish)"""
        # Yillik / Fiskal modul bo'lsa, bu yerga kirmaydi
        if any(y in norm_text for y in ["yillik", "fiskal", "modul", "fm"]):
            return False

        pattern_monthly_status = r'(?:\b(oylikchi|oyliknichi|oyligichi|abonentchi|abonentnichi)\b|\b(?:oylik|abonent)\s*(?:t(?:o\'?|o|u)lov)?[\-_]?(?:ichi|chi)\b|\b(?:oylik|abonent)\s+(?:t(?:o\'?|o|u)lov\w*\s+)?(?:qanday|qannay|holati|bormi|qancha)\b)'
        if re.search(pattern_monthly_status, norm_text):
            return True

        # Agar sof rekvizit / to'lash videosi so'ralayotgan bo'lsa va holat/qarz so'ralmagan bo'lsa
        if any(p in norm_text for p in ["rekvizit", "video", "darslik", "qanday to'la", "qayerga to'la"]):
            if not any(c in norm_text for c in ["tekshir", "qarz", "tugag", "kelgan", "muddat", "shekilli"]):
                return False

        check_words = [
            "tekshir", "tekshirish", "tekshirib", "qancha",
            "qarz", "qarzdor", "qarzim", "qarzimiz", "qarzdorlik",
            "tugagan", "tugadi", "tugabdi", "tugaganmi", "tugadimi", "tugab", "tugaganiga",
            "kelgan", "kelganmi", "keldimi", "kelibdi", "kelganiga",
            "muddat", "muddati", "vaqti",
            "proverit", "bormi", "holat", "holati", "holatini",
            "shekilli", "shekili", "deyman", "diyman", "yetgan", "o'tgan", "to'xtagan"
        ]
        monthly_words = ["oylik", "abonent", "oylikdan", "oylikni", "oyiga", "oylikka"]

        has_monthly = any(m in norm_text for m in monthly_words)
        has_check = any(c in norm_text for c in check_words)

        if has_monthly and has_check:
            return True

        if any(p in norm_text for p in [
            "oylikdan qancha", "oylik qarz", "oylik tekshir", "oylikni tekshir",
            "oylik to'lovga kelgan", "oylik kelgan", "oylik tugagan", "oylik to'lov tugagan",
            "abonent to'lov tugagan", "abonent tugagan", "oylik to'lovga kelganmi"
        ]):
            return True

        return False

    def is_yagona_darcha_query(self, norm_text, session=None):
        """Mijoz yagona darcha / davlat xizmatlari markazi bilan bog'lanish yoki telefonini so'rasa"""
        phrases = [
            "yagona darcha", "davlat xizmatlari", "davlat hizmatlari", "dxm",
            "yagona darchani", "yagona darchaning", "yagona darchaga", "yagona darchada"
        ]
        if any(p in norm_text for p in phrases):
            return True
        if session and getattr(session, "state", "") == "NOFAOL_GUTVOXNOMA":
            if any(w in norm_text for w in ["tel", "telefon", "raqam", "bog'la", "aloqa", "nomer"]):
                return True
        return False

    def is_general_rekvizit_query(self, norm_text):
        """Mijoz shunchaki 'rekvizit' deb so'raganda (oylik yoki yillik ekanligini aniqlash kerak)"""
        if any(w in norm_text for w in ["oylik", "abonent", "oyiga"]):
            return False
        if any(w in norm_text for w in ["yillik", "fiskal", "modul", "fm"]):
            return False

        if "rekvizit" in norm_text:
            return True
        return False

    def is_other_payment_video_inquiry(self, norm_text, text=""):
        """Boshqa to'lov ilovasi (Payme, Uzum, Alif va hk) orqali to'lash videosi so'ralganda"""
        t = (str(norm_text) + " " + str(text)).lower()
        if re.search(r"\b(kvitansi\w*|kvitansa\w*|kvetansi\w*)\b", t) and any(w in t for w in ["yukla", "yula", "olish", "oliy", "qanday"]):
            return False
        has_vid = bool(re.search(r"\b(video\w*|vedio\w*|vidio\w*|darslik\w*|qo'?llanma\w*)\b", t))
        has_other_app = bool(re.search(r"\b(payme\w*|paymi\w*|payi\w*|uzum\w*|alif\w*|paynet\w*|peynet\w*|anor\w*|zoomrad\w*|apelsin\w*|octo\w*)\b", t))
        has_boshqa = bool(re.search(r"\b(boshqa\s*(?:video\w*|vedio\w*|darslik\w*|qo'?llanma\w*|ilova\w*|dastur\w*|programma\w*))\b", t))
        if has_vid and (has_other_app or has_boshqa):
            if "click" in t and not any(k in t for k in ["payme", "paymi", "payi", "uzum", "alif", "paynet", "boshqa", "tashqari"]):
                return False
            return True
        return False

    def is_bank_transfer_inquiry(self, norm_text, text=""):
        """Shotdan / hisob raqamdan / perechisleniya / bank orqali to'lash so'ralganda"""
        t = (str(norm_text) + " " + str(text)).lower()
        has_bank = bool(re.search(
            r"\b(shotdan|shottan|schyotdan|schetdan|hisob\s*raqamdan|hisob\s*raqam\s*orqali|perechisleni\w*|perichisleni\w*|bankdan|bank\s*orqali|korporativ\s*karta\w*|shot\s*orqali|shot\s*bilan)\b",
            t
        ))
        if has_bank:
            if any(w in t for w in [
                "bo'ladi", "boladi", "buladi", "mumkin", "qil", "o'tkaz", "utqaz", "to'la", "tola", "tula",
                "tashla", "to'lasam", "tulasam", "tolasam", "o'tkazsam", "utqazsam", "o'tkazsa", "utqazsa",
                "to'lasa", "tolasa", "tulasa", "to'lamoqchi", "tolamoqchi", "tulamoqchi", "o'tkazmoqchi", "utqazmoqchi",
                "degandim", "edim", "chi", "qilsam", "qilsa", "qilsak", "o'tkazsak", "utqazsak", "to'lasak", "tulasak"
            ]):
                return True
        return False

    def is_other_app_payment_inquiry(self, norm_text, text=""):
        """Payme, Uzum, Alif, Paynet yoki boshqa ilovalar/usul orqali to'lash so'ralganda"""
        t = (str(norm_text) + " " + str(text)).lower()
        has_app = bool(re.search(
            r"\b(payme\w*|paymi\w*|payi\w*|payidan|uzum\w*|alif\w*|paynet\w*|peynet\w*|anor\w*|zoomrad\w*|apelsin\w*|octo\w*|clickdan\s*boshqa|click\s*emas|boshqa\s*ilova\w*|boshqa\s*dastur\w*|boshqa\s*programma\w*|boshqa\s*usul\w*|boshqacha\s*to'?l\w*)\b",
            t
        ))
        if has_app:
            if any(w in t for w in [
                "bo'ladi", "boladi", "buladi", "mumkin", "to'la", "tola", "tula", "o'tkaz", "utqaz",
                "qil", "ishlaydi", "to'lasam", "tolasam", "tulasam", "to'lasa", "tolasa", "tulasa",
                "o'tkazsam", "utqazsam", "o'tkazsa", "utqazsa", "to'lamoqchi", "o'tkazmoqchi",
                "orqali", "bilan", "qilsam", "qilsa", "qilsak", "to'lasak", "tulasak", "o'tkazsak", "utqazsak",
                "chi", "degandim", "edim"
            ]):
                return True
        return False

    def is_payment_method_inquiry(self, norm_text, text=""):
        """Mijoz shotdan to'lash, boshqa ilova (Payme/Uzum/Alif) orqali to'lash yoki boshqa ilova videosi so'raganini aniqlash"""
        if not norm_text and not text:
            return False
        return (
            self.is_other_payment_video_inquiry(norm_text, text=text)
            or self.is_bank_transfer_inquiry(norm_text, text=text)
            or self.is_other_app_payment_inquiry(norm_text, text=text)
        )

    def handle_payment_method_inquiry(self, chat_id, reply_to_id=None, session=None, text="", norm_text="", prefix=""):
        """Mijoz boshqa to'lov dasturi (Payme, Uzum, Alif), bank/shotdan to'lash yoki boshqa ilova videosi so'raganda javob berish"""
        orig_send = self.bot.send_message
        def send_p(c, t, *args, **kwargs):
            if prefix and isinstance(t, str) and not t.startswith(prefix):
                t = f"{prefix}{t}"
            return orig_send(c, t, *args, **kwargs)
        self.bot.send_message = send_p
        try:
            return self._handle_payment_method_inquiry_body(chat_id, reply_to_id=reply_to_id, session=session, text=text, norm_text=norm_text)
        finally:
            self.bot.send_message = orig_send

    def _handle_payment_method_inquiry_body(self, chat_id, reply_to_id=None, session=None, text="", norm_text=""):
        t = (str(norm_text) + " " + str(text)).lower()
        if session:
            session.unclear_count = 0

        # Ilova nomini aniqlash
        if any(k in t for k in ["payme", "paymi", "payi", "payidan"]):
            app_name = "Payme"
        elif "uzum" in t:
            app_name = "Uzum"
        elif "alif" in t:
            app_name = "Alif"
        elif any(k in t for k in ["paynet", "peynet"]):
            app_name = "Paynet"
        elif "anor" in t:
            app_name = "Anorbank"
        elif "zoomrad" in t:
            app_name = "Zoomrad"
        else:
            app_name = "Payme, Uzum yoki boshqa to'lov"

        rekvizit_already_sent = False
        if session:
            if getattr(session, "last_topic", None) in ["pay_monthly", "pay_yearly"]:
                rekvizit_already_sent = True
            elif hasattr(session, "dialog_history") and session.dialog_history:
                for d in session.dialog_history:
                    if d.get("role") == "bot" and any(k in str(d.get("text", "")) for k in ["20208000800208044003", "20210000100431200010", "REKVIZIT", "rekvizit"]):
                        rekvizit_already_sent = True
                        break

        rek_phrase = "Men sizga to'lov uchun rekvizitni yuborganman." if rekvizit_already_sent else "Men sizga to'lov uchun rekvizitni yuborganman (quyida ham qayta yubormoqdaman):"

        # 1-HOLAT: Boshqa ilovaning (Payme, Uzum, Alif va hk) to'lash videosi so'ralganda
        if self.is_other_payment_video_inquiry(norm_text, text=text):
            resp = (
                f"Afsuski, bizda faqat Click dasturida to'lash video darsligi bor.\n\n"
                f"Lekin siz {app_name} (yoki boshqa istalgan to'lov ilovasi) ilovasida «To'lov» yoki «O'tkazmalar» bo'limidan «Hisob raqamga to'lov» yoki «Rekvizit bo'yicha to'lov» bo'limidan to'lovni amalga oshirishingiz mumkin. "
                f"{rek_phrase}\n\n"
                f"To'lov amalga oshirilgach, to'lov kvitansiyasini (cheki yoki PDF faylini) botga yuborsangiz kifoya."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
            if session:
                session.add_dialog_message("bot", resp, intent="PAYMENT_METHOD_INQUIRY")
                if not rekvizit_already_sent:
                    if getattr(session, "last_topic", None) != "pay_yearly":
                        session.last_topic = "pay_monthly"
                session_mgr.save_sessions()
            if not rekvizit_already_sent:
                if session and getattr(session, "last_topic", None) == "pay_yearly":
                    self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
                else:
                    self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
            return

        # 2-HOLAT: Shotdan / hisob raqamdan / perechisleniya / bank orqali to'lash so'ralganda
        if self.is_bank_transfer_inquiry(norm_text, text=text):
            resp = (
                f"Ha, bo'ladi! {rek_phrase}\n\n"
                f"O'z tashkilotingiz hisob raqamidan (shotdan / perechisleniya orqali) yoki bank orqali bemalol to'lovni amalga oshirishingiz mumkin.\n\n"
                f"To'lov amalga oshirilgach, to'lov kvitansiyasini (to'lov topshirig'i yoki chekini) botga yuborsangiz kifoya."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
            if session:
                session.add_dialog_message("bot", resp, intent="PAYMENT_METHOD_INQUIRY")
                if not rekvizit_already_sent:
                    if getattr(session, "last_topic", None) != "pay_yearly":
                        session.last_topic = "pay_monthly"
                session_mgr.save_sessions()
            if not rekvizit_already_sent:
                if session and getattr(session, "last_topic", None) == "pay_yearly":
                    self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
                else:
                    self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
            return

        # 3-HOLAT: Payme, Uzum, Alif, Paynet yoki boshqa ilovadan to'lasa bo'ladimi deb so'ralganda
        resp = (
            f"Ha, bo'ladi! {app_name} ilovasida «To'lov» yoki «O'tkazmalar» bo'limidan «Hisob raqamga to'lov» yoki «Rekvizit bo'yicha to'lov» bo'limidan to'lovni amalga oshirishingiz mumkin.\n\n"
            f"Afsuski, bizda faqat Click dasturida to'lash video darsligi bor, lekin boshqa barcha ilovalarda ham xuddi shu tartibda rekvizit orqali to'lanadi.\n\n"
            f"{rek_phrase} To'lov amalga oshirilgach, to'lov kvitansiyasini (cheki yoki PDF faylini) botga yuborsangiz kifoya."
        )
        self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
        if session:
            session.add_dialog_message("bot", resp, intent="PAYMENT_METHOD_INQUIRY")
            if not rekvizit_already_sent:
                if getattr(session, "last_topic", None) != "pay_yearly":
                    session.last_topic = "pay_monthly"
            session_mgr.save_sessions()
        if not rekvizit_already_sent:
            if session and getattr(session, "last_topic", None) == "pay_yearly":
                self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
            else:
                self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)

    def is_receipt_download_query(self, norm_text):
        """Mijoz to'lov kvitansiyasini qanday yuklab olish yoki qayerdan olish haqida so'raganini aniqlash"""
        if not norm_text:
            return False
        t = norm_text.lower()
        # Oylik abonent to'lash videosi (Post 148) so'ralayotgan bo'lsa, bu kvitansiya yuklash (Post 151) EMAS!
        if re.search(r"\b(oylik\w*|abanit\w*|abonent\w*)\b", t) and not re.search(r"\b(kvitansi\w*|kvitansa\w*|kvetansi\w*|yuklash|yulash|yuklab\s*ol|qayerdan\s*ol)", t):
            return False
        if re.search(r"\b(t(?:o'?|o|u)la\w*|t(?:o'?|o|u)lov\w*)\s*video\w*", t) and not re.search(r"\b(kvitansi\w*|kvitansa\w*)", t):
            return False
        has_kvit = bool(re.search(r"\b(kvitansi\w*|kvitansa\w*|kvetansi\w*|patta\w*|to'?lov\s*chek\w*|chek\w*)\b", t))
        has_kvit_how = bool(
            (re.search(r"\b(qanday|qanaqa|qanaqangi|qayerdan|qayerda|qattdan|qattan|qaysi|qanaqasini|qanday qilib)\b", t) and
             re.search(r"\b(yukla\w*|yula\w*|ol\w*|tashla\w*|yubor\w*|junat\w*|jonat\w*|korsat\w*|top\w*|video\w*|vedio\w*|darslik\w*|qo'?llanma\w*|kerak|bo'?ladi|boladi)\b", t)) or
            re.search(r"\b(kvitansi\w*|kvitansa\w*|kvetansi\w*|chek\w*)\s*(?:yukla\w*|yula\w*|ol\w*|tashla\w*|yubor\w*|junat\w*|jonat\w*|videosi|vediosi|qilish)\b", t) or
            re.search(r"\b(?:click\w*|clik\w*|payme\w*)\w*\s*(?:kvitansi\w*|kvitansa\w*|chek\w*)", t) or
            (re.search(r"\b(qanday|qayerdan|qayeri)\s*(?:yukla\w*|yula\w*|ol\w*|tashla\w*)\b", t) and ("kvit" in t or "chek" in t))
        )
        if has_kvit and has_kvit_how:
            if any(w in t for w in ["qanday to'la", "qayerga to'la", "qancha to'la", "qancha qarz"]):
                return False
            return True
        return False

    # MediaHandlersMixin -> handlers/media_handlers.py

    def is_ikpu_error_text(self, text: str) -> bool:
        """Matn yoki OCR da IKPU xatoligi borligini aniqlash"""
        if not text:
            return False
        t_low = text.lower()
        # To'g'ridan-to'g'ri IKPU yoki OCR da 'MKny' / 'MKnu' ko'rinishidagi so'zlar:
        if any(w in t_low for w in ["икпу", "ikpu", "ikpy", "ikpn", "mkny", "mknu", "mkn"]):
            return True
        # "устарела" / "yctapena" / "ustarela" xatoligi:
        has_ustarela = any(w in t_low for w in ["устарел", "yctapen", "ustarel", "eskirgan"])
        has_kod_or_check = any(w in t_low for w in ["код", "kod", "kona", "проверк", "npobepk", "tekshir"])
        if has_ustarela and has_kod_or_check:
            return True
        if "yctapena" in t_low or "ustarela" in t_low or "устарела" in t_low:
            return True
        return False

    def is_offline_limit_error(self, text: str) -> bool:
        """406 (oflayn rejim muddati) yoki 36889 (day limit / ERROR_RECEIPT_STORE_DAYS_LIMIT_EXCEEDED) xatoligini aniqlash"""
        if not text:
            return False
        if self.is_time_past_error(text):
            return False
        norm = text.lower()
        clean_no_space = re.sub(r"[^a-z0-9]", "", norm)

        # 1. 406 xatoligi (alohida son sifatida qatnashgan bo'lsa)
        has_isolated_406 = bool(re.search(r"(?:^|[^\d])406(?:[^\d]|$)", text))
        if has_isolated_406:
            return True

        # 2. 36889 xatoligi (alohida son sifatida qatnashgan bo'lsa)
        has_isolated_36889 = bool(re.search(r"(?:^|[^\d])36889(?:[^\d]|$)", text))
        if has_isolated_36889:
            return True

        # 3. Day limit / kunlik limit / smena limiti iboralari (har xil yozilish variantlari)
        day_limit_keywords = [
            "day limit", "day lemet", "day lemit", "dey limit", "dey lemet", "dey lemit",
            "daylimit", "daylemet", "daylemit", "deylimit", "deylemet", "deylemit",
            "days limit", "days lemet", "dayslimit", "dayslemet",
            "дэй лимит", "дей лимит", "дейлимит", "дэйлимит",
            "receipt_store_days_limit", "store_days", "receipt store days limit", "days_limit",
            "limit exceeded", "limit_exceeded", "limit_e", "error_receipt_store_days",
            "limit ashebka", "limit oshibka", "limit xato", "limit xatolik", "limit ashibka",
            "lemet ashebka", "lemet oshibka", "lemet xato", "lemet xatolik", "lemet ashibka",
            "kunlik limit", "kunlik lemet", "smena limiti", "smena limit",
            "oflayn rejim", "offline rejim", "oflayn limit", "offline limit",
            "oflayn interval", "offline interval", "maksimal oflayn"
        ]
        if any(k in norm for k in day_limit_keywords):
            return True

        clean_day_limit_tokens = [
            "daylimit", "daylemet", "daylemit", "deylimit", "deylemet", "deylemit",
            "dayslimit", "dayslemet", "receiptstoredayslimit", "storedays", "limitexceeded",
            "limitashebka", "lemetashebka", "limitxato", "lemetxato", "kunliklimit", "kunliklemet",
            "smenalimiti", "oflaynrejim", "offlinerejim", "oflaynlimit", "offlinelimit"
        ]
        if any(token in clean_no_space for token in clean_day_limit_tokens):
            return True

        # 4. Kassa apparati ekranidagi OCR matnlari (ruscha)
        screen_ocr_markers = [
            "продолжительност", "onaihpexuma", "pexuma", "максимальной",
            "фискализации счета", "фискализации", "счета: 406", "счета:406", "cyeta:406",
            "открытия фискальной", "смены: 36889", "смены:36889", "cmehbi:36889",
            "превышен"
        ]
        if any(m in norm for m in screen_ocr_markers):
            return True

        return False

    def get_offline_limit_explanation_text(self) -> str:
        """406 / day limit / oflayn rejim xatoligi bo'yicha mijozga tushuntirish matni"""
        return (
            "⚠️ *Aparatingizdagi ushbu xatolik (oflayn rejim / 406 / day limit)* odatda apparatning **yillik fiskal modul to'lovi** muddati tugaganida yoki apparatning **soati (sana va vaqti)** noto'g'ri bo'lganda yoki **internet** yaxshi ishlamaganda yuzaga keladi.\n\n"
            "🔧 *Muammoni bartaraf qilish uchun:*\n"
            "• Apparatdagi internet aloqasini tekshiring;\n"
            "• Soat va sana to'g'riligini tekshiring;\n"
            "• Apparatni internetga ulangan holda o'chirib, qayta yoqing.\n\n"
            "📟 *Agar aparatingiz baribir ishlamayotgan bo'lsa*, quyidagi **«📟 Yillik fiskal modul to'lovini tekshirish»** tugmasini bosing."
        )

    def get_main_keyboard(self) -> dict:
        """Asosiy standart klaviatura (barcha asosiy tugmalar doimo chiqib turishi uchun)"""
        return {
            "keyboard": [
                [{"text": "📊 To'lovlar tarixi va hisoboti"}],
                [{"text": "📟 Yillik fiskal modul to'lovini tekshirish"}],
                [{"text": "💳 Oylik abonent to'lovi hisob raqami"}, {"text": "🧾 Yillik fiskal modul to'lovi hisob raqami"}],
                [{"text": "🕒 Soat va vaqtni to'g'rilash"}]
            ],
            "resize_keyboard": True,
            "one_time_keyboard": False
        }

    def get_offline_limit_keyboard(self) -> dict:
        return self.get_main_keyboard()

    def is_not_resolved_or_complaint(self, norm_text: str) -> bool:
        """Mijoz video yoki ko'rsatma yordam bermaganini, muammo baribir qolganini bildirishi"""
        if not norm_text:
            return False
        phrases = [
            "foydasi bo'lmadi", "foydasi bolmadi", "foyda bermadi", "foydasi yo'q", "foydasi yoq",
            "baribir ishlamayapti", "baribir ishlamayabdi", "baribir ishlamadi",
            "baribir shu", "baribir shu xato", "baribir shu ashebka",
            "o'xshamadi", "oxshamadi", "tuzalmadi", "tuzatmadi", "tuzalmayapti",
            "yo'qolmadi", "yoqolmadi", "ketmadi", "ketmayapti", "ochilmadi",
            "bo'lmadi", "bolmadi", "yordam bermadi", "qildim bo'lmadi", "qildim bolmadi",
            "qildim baribir", "qildik bo'lmadi", "o'chib yoqdim foydasi bo'lmadi",
            "yana shu", "yana shu xato", "yana chiqdi", "qaytadan chiqdi",
            "ishlamadi", "o'zgarmadi", "ozgarmadi", "hal bo'lmadi", "hal bolmadi"
        ]
        return any(p in norm_text for p in phrases)

    def send_clock_solution_media(self, chat_id, reply_to_id=None, is_time_past_error=False):
        """Kassa apparati soatini to'g'irlash bo'yicha video qo'llanmani (post #141) mijozga reply qilib yuborish"""
        cache = load_media_cache()
        channel_id = cache.get("channel_id") or getattr(config, "MATERIALS_CHANNEL_ID", -1001641871516)
        post_id = cache.get("clock_video_msg_id") or 141
        sent = False
        try:
            res = self.bot.copy_message(chat_id, from_chat_id=channel_id, message_id=post_id, reply_to_message_id=reply_to_id)
            if res.get("ok"):
                sent = True
            else:
                fwd_res = self.bot.forward_message(chat_id, from_chat_id=channel_id, message_id=post_id)
                if fwd_res.get("ok"):
                    sent = True
        except Exception as e:
            print(f"[CLOCK_MEDIA] Video #{post_id} yuborishda xatolik: {e}")

        if is_time_past_error:
            resp_text = (
                f"⚠️ *Kassa apparatidagi 36888 (ERROR_RECEIPT_TIME_PAST) xatoligi:*\n\n"
                f"Ushbu xatolik apparatingizning **soati yoki sanasi (vaqti) noto'g'ri** ekanligini yoki real vaqtdan orqada qolganligini bildiradi.\n\n"
                f"📹 **Soat va sanani to'g'rilash uchun** yuqoridagi video qo'llanmada ko'rsatilgandek bajaring.\n\n"
                f"🔐 *Sozlamalarga (nastroykaga) kirish parollari:*\n"
                f"1️⃣ `12341234`\n"
                f"2️⃣ `123498765`\n\n"
                f"📶 *Muhim ko'rsatma:* Kassa apparatingizning internet aloqasini (Wi-Fi yoki SIM-karta) ham albatta tekshiring — apparat internetga ulangan bo'lsa, vaqt avtomatik sinxronlanadi va to'g'rilanadi."
            )
        else:
            resp_text = (
                f"🕒 *Kassa apparatida sana va vaqtni (soatni) to'g'rilash:*\n\n"
                f"📹 Kassa apparatingiz soatini to'g'ri sozlash uchun yuqoridagi video qo'llanmada ko'rsatilgan amallarni bajaring.\n\n"
                f"👉 Videoda ko'rsatilgandek apparat sozlamalariga kiring va sana hamda vaqtni to'g'rilab qo'ying.\n\n"
                f"🔐 *Parol bo'yicha muhim ko'rsatma:*\n"
                f"Agar aparatingiz soatni to'g'irlash jarayonida parol so'rasa yoki *«Parol noto'g'ri»* desa, quyidagi parollarni terib ko'ring:\n"
                f"1️⃣ `12341234`\n"
                f"2️⃣ `123498765`\n\n"
                f"📶 *Muhim ko'rsatma:* Shuningdek, apparatingizning internet aloqasini (Wi-Fi yoki SIM-karta) ham tekshirib ko'ring."
            )
        if not sent:
            resp_text += f"\n\n👉 [Video qo'llanmani ko'rish uchun havola](https://t.me/POS_Terminal_UzSmart_Bank/{post_id})"

        self.bot.send_message(chat_id, resp_text, reply_to_message_id=reply_to_id)

    def send_channel_video_by_id(self, chat_id, reply_to_id, post_id: int, title: str, description: str, prefix: str = ""):
        """Kanal postidagi video darslikni mijozga copy_message/forward qilib yuborish"""
        channel_id = getattr(config, "MATERIALS_CHANNEL_ID", -1001641871516)
        if prefix:
            self.bot.send_message(chat_id, f"{prefix}📹 *{title}* bo'yicha video qo'llanma quyida yuborildi 👇", reply_to_message_id=reply_to_id)
        sent = False
        try:
            res = self.bot.copy_message(chat_id, from_chat_id=channel_id, message_id=post_id, reply_to_message_id=reply_to_id)
            if res.get("ok"):
                sent = True
            else:
                fwd_res = self.bot.forward_message(chat_id, from_chat_id=channel_id, message_id=post_id)
                if fwd_res.get("ok"):
                    sent = True
        except Exception as e:
            print(f"[VIDEO_SEND] Post #{post_id} yuborishda xatolik: {e}")

        resp_text = (
            f"📹 *{title}*\n\n"
            f"{description}"
        )
        if not sent:
            resp_text += f"\n\n👉 [Videoni Telegram kanalida ko'rish](https://t.me/POS_Terminal_UzSmart_Bank/{post_id})"

        self.bot.send_message(chat_id, resp_text, reply_to_message_id=reply_to_id)

    def send_all_video_guides_catalog(self, chat_id, reply_to_id=None):
        """Barcha rasmiy video darsliklar ro'yxatini to'liq taqdim etish"""
        text = (
            f"📚 *{config.COMPANY_NAME} rasmiy video darsliklar ro'yxati:*\n\n"
            f"1. 💳 [Oylik abonent to'lovini Clickdan to'lash](https://t.me/POS_Terminal_UzSmart_Bank/148)\n"
            f"2. 🧾 [Clickdan to'lov kvitansiyasini yuklab olish](https://t.me/POS_Terminal_UzSmart_Bank/151)\n"
            f"3. 📟 [Yillik Fiskal Modul to'lovini to'lash](https://t.me/POS_Terminal_UzSmart_Bank/145)\n"
            f"4. ⏰ [Kassa soati va vaqtini to'g'rilash](https://t.me/POS_Terminal_UzSmart_Bank/141) (Parollar: `12341234` / `123498765`)\n"
            f"5. ⚠️ [IKPU / MXIK xatosini to'g'rilash (Ma'lumotlarni yuklash)](https://t.me/POS_Terminal_UzSmart_Bank/138)\n"
            f"6. 📥 [Ma'lumotlarni yuklash (sinxronizatsiya)](https://t.me/POS_Terminal_UzSmart_Bank/138)\n"
            f"7. ➕ [Tovarlarni qo'shish va MXIK kod kiritish](https://t.me/POS_Terminal_UzSmart_Bank/15)\n"
            f"8. 🏷 [Tovar narxini o'zgartirish](https://t.me/POS_Terminal_UzSmart_Bank/140)\n"
            f"9. ↩️ [Tovarni qaytarish (atkaz qilish) va qayta urish](https://t.me/POS_Terminal_UzSmart_Bank/53)\n"
            f"10. 📊 [Chek urish hamda X va Z hisobot olish](https://t.me/POS_Terminal_UzSmart_Bank/2)\n"
            f"11. 🔄 [Kassa dasturini yangilash](https://t.me/POS_Terminal_UzSmart_Bank/142)\n"
            f"12. 📷 [2D skaner ishlatish va tovar kiritish](https://t.me/POS_Terminal_UzSmart_Bank/27)\n"
            f"13. 🏷 [Markirovkani o'chirish](https://t.me/POS_Terminal_UzSmart_Bank/139)\n\n"
            f"👉 *Kerakli darslik nomini yozsangiz (masalan: «tovar qo'shish videosi» yoki «ma'lumotlarni yuklash videosi»), bot sizga aynan o'sha videoni to'g'ridan-to'g'ri yuboradi.*"
        )
        self.bot.send_message(chat_id, text, reply_to_message_id=reply_to_id)

    def is_clock_password_query(self, norm_text: str, text: str = "") -> bool:
        """Soatni to'g'irlashdagi parol bo'yicha so'rovlar"""
        if not norm_text and not text:
            return False
        combined = f"{norm_text} {text}".lower().replace("'", "").replace("`", "").replace("ʻ", "").replace("’", "")
        clean = re.sub(r"[^\w\s]", " ", combined)
        has_parol = any(p in clean for p in ["parol", "paroli", "parollar", "parolini"])
        has_issue = any(w in clean for w in ["notogri", "notugri", "xato", "nima", "qanaqa", "qanday", "sorayapti", "surayapti", "teraman", "kiritaman", "qaysi", "boshqa"])
        return has_parol and has_issue

    def is_time_past_error(self, text: str) -> bool:
        """Kassa apparatidagi 36888 / ERROR_RECEIPT_TIME_PAST (vaqt/soat noto'g'ri) xatoligini aniqlash"""
        if not text:
            return False
        clean = str(text).lower()
        clean = clean.replace("'", "").replace("`", "").replace("ʻ", "").replace("’", "")
        if "36888" in clean:
            return True
        if "time_past" in clean or "time past" in clean or "timepast" in clean:
            return True
        if "receipt_time" in clean or "receipt time" in clean:
            return True
        return False

    def is_clock_problem_query(self, norm_text: str, text: str = "") -> bool:
        """Kassa apparati soati yoki vaqti noto'g'ri / soatni to'g'irlash bo'yicha so'rovlarni aniqlash"""
        if not norm_text and not text:
            return False

        combined = f"{norm_text} {text}".lower()
        if self.is_time_past_error(combined):
            return True

        # Apostroflarni olib tashlab tozalash (o' -> o, g' -> g)
        clean = combined.replace("'", "").replace("`", "").replace("ʻ", "").replace("’", "")
        clean = re.sub(r"[^\w\s]", " ", clean)

        # 1. Aniq iboralar (apostrofsiz)
        exact_phrases = [
            "soati notogri", "soati notugri", "soat notogri", "soat notugri",
            "soati xato", "soat xato", "soati togri emas", "soat togri emas",
            "soatni togirlash", "soatni tugirlash", "soat togirlash", "soat tugirlash",
            "soatini togirlash", "soatini tugirlash",
            "soat sozlash", "soatini sozlash", "soatni sozlash", "soatni nastroyka", "soat nastroyka",
            "soat orqada", "soati orqada", "soat oldinda", "soati oldinda",
            "soat paroli", "soatga parol", "soat parol", "vaqt paroli", "vaqtga parol",
            "vaqti notogri", "vaqti notugri", "vaqt notogri", "vaqt notugri",
            "vaqti xato", "vaqt xato", "vaqti togri emas", "vaqt togri emas",
            "vaqtni togirlash", "vaqtni tugirlash", "vaqt togirlash", "vaqt tugirlash",
            "vaqt sozlash", "vaqtni sozlash", "vaqt nastroyka",
            "vaqt orqada", "vaqti orqada", "vaqt oldinda", "vaqti oldinda",
            "неправильное время", "время неправильное", "настроить время", "настройка времени",
            "поменять время", "изменить время", "перевести время", "часы спешат", "время отстает", "не то время"
        ]
        if any(p in clean for p in exact_phrases):
            return True

        # 2. Kalit so'zlar birikmasi
        time_words = ["soat", "soati", "soatni", "soatini", "vaqt", "vaqti", "vaqtni", "vaqtini", "sana", "sanasi", "время", "часы", "часов"]
        action_problem_words = [
            "notogri", "notugri", "xato", "togirl", "tugirl", "togril", "tugril",
            "sozla", "sozlash", "nastroyk", "ozgartir", "almashtir", "orqada", "oldinda",
            "boshqacha", "adash", "qanday", "qanaqa", "qande", "parol", "paroli", "kod", "kodi",
            "неправильн", "настро", "поменя", "измени", "перевест", "отста", "спеш"
        ]

        has_time = any(tw in clean.split() or tw in clean for tw in time_words)
        has_action = any(aw in clean for aw in action_problem_words)

        if has_time and has_action:
            if any(w in clean for w in ["qaysi soatda", "qaysi soatgacha", "soat nechagacha", "soat nechada", "ish vaqtingiz", "ish vaqti"]):
                if not any(k in clean for k in ["aparat", "kassa", "terminal", "notogri", "notugri", "xato", "togirl", "tugirl"]):
                    return False
            return True

        return False

    def is_yearly_expiration_query(self, norm_text):
        """Yillik fiskal modul to'lovi qachongacha yetishi yoki qachon kelishi/tugashi so'rovi"""
        yearly_kw_pattern = r"(yilli[kg]\w*|fiskal\w*|feskal\w*|feskalmopdul\w*|fiskalmopdul\w*|modul\w*|mopdul\w*|fm\b|duk\b)"
        if not re.search(yearly_kw_pattern, norm_text):
            return False

        # Qachon tugashi, yetishi, kelishi, muddati so'zlari
        timing_kw_pattern = r"(qachon\w*|qachongacha|yetadi\w*|yetish\w*|muddat\w*|tuga\w*|amal\s*qil\w*|kelish\w*|keladi\w*)"
        if re.search(timing_kw_pattern, norm_text):
            return True

        # "Yo'q yillik to'lovni aytyapman" kabi tushuntirishlar
        if re.search(r"\b(yo'?q|yuq)\b", norm_text) and re.search(r"\b(ayt\w*|demoqchi\w*|nazarda)\b", norm_text):
            return True

        return False

    def is_yearly_check_query(self, norm_text):
        """Yillik to'lov / Fiskal modul to'lovini TEKSHIRISH (tugagan, kelgan, muddat, qarz)"""
        pattern_yearly_status = r'(?:\b(yilli[kg]chi|yilli[kg]nichi|yilli[kg]ichi|fiskalchi|fiskalnichi|fm[\-_]?nichi|fm[\-_]?chi|modulnichi|modulchi)\b|\b(?:yilli[kg]|fiskal\s*modul|fiskal|fm)\s*(?:t(?:o\'?|o|u)lov)?[\-_]?(?:ichi|chi)\b|\b(?:yilli[kg]|fiskal\s*modul|fiskal|fm)\s+(?:t(?:o\'?|o|u)lov\w*\s+)?(?:qanday|qannay|holati|bormi|qancha)\b)'
        if re.search(pattern_yearly_status, norm_text):
            return True

        # Agar sof rekvizit / to'lash videosi so'ralayotgan bo'lsa va holat/qarz so'ralmagan bo'lsa
        if any(p in norm_text for p in ["rekvizit", "video", "darslik", "qanday to'la", "qayerga to'la"]):
            if not any(c in norm_text for c in ["tekshir", "qarz", "tugag", "kelgan", "muddat", "shekilli"]):
                return False

        check_words = [
            "tekshir", "tekshirish", "tekshirib", "muddat", "muddati", "qachon tugaydi",
            "tugagan", "tugadi", "tugabdi", "tugaganmi", "tugadimi", "tugab", "tugaganiga",
            "kelgan", "kelganmi", "keldimi", "kelibdi", "kelganiga",
            "qarz", "qarzdor", "qarzdorlik", "proverit",
            "shekilli", "shekili", "deyman", "diyman", "bormi", "yetgan", "o'tgan", "to'xtagan",
            "qachon", "qachongacha", "amal", "amalga", "bilib", "bilmoqchi", "bilmoqchiman",
            "bilmoqchidim", "ko'rmoqchi", "kurmoqchi", "bilaylik", "qarab ber", "holati",
            "yetadi", "yetishi", "yetishini", "kelishi", "keladi", "amal qiladi"
        ]
        yearly_words = [
            "yillik", "fiskal", "feskal", "feskalmopdul", "fiskalmopdul", "modul", "mopdul", "fm",
            "yillikni", "yillikdan", "yillikka", "yilligi", "yilligni", "yilligniyam", "yilligini", "yilliginiyam", "yilligiyam"
        ]

        has_yearly = any(y in norm_text for y in yearly_words) or bool(re.search(r"\b(yilli[kg]\w*|fiskal\w*|feskal\w*|modul\w*|fm\b)\b", norm_text))
        has_check = any(c in norm_text for c in check_words)

        if has_yearly and has_check:
            return True

        if any(p in norm_text for p in [
            "yillik tekshir", "yillikni tekshir", "fm tekshir", "fiskal tekshir",
            "yillik to'lovga kelgan", "yillik kelgan", "yillik tugagan", "yillik to'lov tugagan",
            "fiskal modul tugagan", "fm tugagan", "fm muddati", "yillik to'lovga kelganmi"
        ]):
            return True

        return False

    def is_yearly_pay_info(self, norm_text, session=None):
        """Yillik to'lovni TO'LASH (rekvizit, video darslik)"""
        # Boshqa to'lov usullari (shotdan o'tkazish, Payme/Uzum/Alif yoki boshqa video) so'ralgan bo'lsa
        if self.is_payment_method_inquiry(norm_text):
            return False

        if self.is_waiting_promise(norm_text, session=session):
            return False

        if self.is_yearly_check_query(norm_text) or self.is_yearly_expiration_query(norm_text):
            return False

        # Agar mijoz "yo'q yillik to'lovni aytyapman" deb tushuntirayotgan bo'lsa
        if re.search(r"\b(yo'?q|yuq)\b", norm_text):
            return False

        # 1. Qisqa aniq to'lash so'zlari va iboralar
        yearly_short_words = [
            "yillik tolash", "yillik to'lash",
            "yillik rekvizit", "yillik rekviziti", "yillik rekvizeti",
            "feskal modul tulovini tulash", "fiskal modul tolash", "fiskal modul to'lash",
            "fiskal modul rekvizit", "fm rekvizit", "fm to'lash"
        ]
        if norm_text in yearly_short_words:
            return True

        # Kontekst: Agar avval oylik to'lov haqida so'ralgan bo'lsa va hozir yillik haqida qisqa so'ralsa
        if session and getattr(session, "last_topic", None) == "pay_monthly":
            if any(y in norm_text for y in ["yillik", "fiskal", "modul", "fm"]):
                if not any(c in norm_text for c in ["tekshir", "qarz", "muddat"]):
                    return True

        # 2. Yillik / Fiskal modul bo'yicha to'lash, rekvizit, video, qo'llanma
        has_yearly = any(y in norm_text for y in ["yillik", "fiskal", "modul", "fm"])
        pay_actions = [
            "to'lash", "to'lasam", "to'layman", "to'lasa", "to'lamoqchi", "to'lashga", "to'lash tartibi",
            "qanday", "qayerga", "tartibi", "video", "qo'llanma", "darslik", "click", "hisob raqam",
            "rekvizit", "pul tashla", "to'lov qilish", "to'lov qilsam"
        ]
        if has_yearly and (any(p in norm_text for p in pay_actions) or re.search(r"\b(t(?:o'?|o|u)la\w*|o'?tkaz\w*|utkaz\w*|tashla\w*|shot\w*|hisob\s*raqam|rekvizit\w*|duk\b)\b", norm_text)):
            return True

        return False

    def is_pos_problem(self, norm_text):
        if any(k in norm_text for k in ["qogoz", "qog'oz", "lenta", "internet", "sim", "wifi", "wi-fi", "antenna", "tarmoq", "sinib", "singan", "ekran", "sensor", "tugma"]):
            return False
        """Aparat ishlamayapti, nosozlik, faollashtirish yoki aparatni tekshirib berish murojaati"""
        if self.is_waiting_promise(norm_text):
            return False

        # Agar aynan yillik / fiskal modul tekshiruvi so'ralgan bo'lsa, bu yerga kirmaydi
        if any(y in norm_text for y in ["yillik", "fiskal", "modul", "fm"]):
            return False

        # Agar apparat yonmayotgani / yoqilmayotgani / zaryad olmagani (quvvat muammosi) bo'lsa, bu yerga kirmaydi
        if any(w in norm_text for w in [
            "yonmay", "yonmiy", "yonmi", "yomay", "yomiy", "yoqilmay", "yoqilmi",
            "yongani yo", "o'chib qol", "ochib qol", "uchib qol",
            "zaryad olm", "zaryadka olm", "zaryad yem"
        ]):
            return False

        # 1. Kassa apparati so'zlari
        pos_words = ["aparat", "apparat", "aparay", "opparat", "kassa", "terminal", "pos", "smartone", "p3", "mashinka"]
        has_pos = any(w in norm_text for w in pos_words)

        # Muammo, tekshirish yoki faollashtirish/qo'shish so'zlari
        check_or_problem_words = [
            "tekshir", "tekshirish", "tekshirib", "tekshiruv", "tekshiraylik", "tekshiring",
            "ko'rib", "kurib", "ko'rish", "kurish", "qarab", "ko'ring",
            "ishlamay", "ishlamiy", "ishlamadi", "ishlamayabdi", "ishlamayapti", "ishlamayaptiku",
            "xato", "xatolik", "nosozlik", "buzildi", "buzilgan", "qotib", "o'chib", "ochilmay",
            "blok", "bloklandi", "to'xtadi", "to'xtab", "tushmayapti", "muammo", "otkaz",
            "chek chiqmay", "chek urmay", "chek bermay", "chek urmayapti", "chek chiqmayapti", "chek chiqmayabdi",
            "qushib", "qushber", "qushvor", "qo'shib", "qo'shvor", "ochib", "ochber", "yoqib", "yoqvor", "ulab", "ulash",
            "urommay", "urolmay", "uromay", "urovomiz", "urib bomay", "urib bo'lmay",
            "ashebka", "ashibka", "oshebka"
        ]
        has_check_or_problem = any(w in norm_text for w in check_or_problem_words)

        if has_pos and has_check_or_problem:
            return True

        # 2. Chek chiqmayapti / bermayapti / urilmayapti
        if "chek" in norm_text and any(w in norm_text for w in [
            "chiqmay", "urmay", "bermay", "tushmay", "chiqarmay", "bermiy", "chiqmidi", "bermidi", "chiqmayapti", "chiqmayabdi",
            "urommay", "urolmay", "uromay", "urovomiz", "urib bomay", "urib bo'lmay"
        ]):
            return True

        # 3. Aniq nosozlik va faollashtirish iboralari
        if any(w in norm_text for w in [
            "ishlamayapti", "ishlamayabdi", "ishlamadi", "ishlamayaptiku", "ishlamaydi",
            "buzildi", "qotib qoldi", "yonmayapti", "ochilmayapti", "nosozlik", "xatolik beryapti",
            "ashebka beryapti", "ashebka bervotti", "ashibka beryapti", "oshebka",
            "savdo to'xtadi", "savdo toxtadi"
        ]):
            return True

        # 4. Apparat so'zi aytilmagan bo'lsa ham aniq kassa/nosozlik/faollashtirish iboralari
        phrases = [
            "ishlamayapti", "ishlamayabdi", "ishlamay qoldi", "ishlamay qobdi",
            "cheka chiqmayapti", "chek chiqmayapti", "chek urmayapti", "chek bermayapti", "chek chiqmayabdi",
            "chek urommayabmiz", "chek urolmayapmiz", "chek uromayapmiz",
            "ishlamayapti aparatim", "nosozlik", "aparat qotib qoldi", "kassada xatolik", "xatolik beryapti", "xato beryapti",
            "tekshirib bering", "tekshirib beriyla", "tekshirib berila", "tekshirib beringlar", "tekshirib ber",
            "ko'rib bering", "kurib bering", "ko'rib beriyla", "kurib beriyla", "ko'rib beringlar", "kurib berila",
            "qushib beriyla", "qushberila", "qushib berila", "qo'shib bering", "qo'shib beringlar",
            "ochib berila", "ochib beringlar", "yoqib berila", "yoqib beringlar", "ulab beriyla"
        ]
        if any(p in norm_text for p in phrases):
            return True

        return False

    def is_still_not_working(self, norm_text, session):
        """Mijozning oylik va yillik to'lovi toza bo'lsa ham 'baribir ishlamayapti' degan savoli"""
        phrases = [
            "aparatim ishlamayabdiku", "aparatim ishlamayaptiku", "unda nimaga aparat ishlamayabdi",
            "unda nimaga ishlamayapti", "nimaga ishlamayapti unda", "nega ishlamayapti",
            "baribir ishlamayapti", "ishlamayaptiku", "ishlamayapti baribir", "aparat yoqilmayapti",
            "muammo hal bo'lmadi", "baribir chek chiqmayapti", "baribir ishlamayapti kassa"
        ]
        if any(p in norm_text for p in phrases):
            return True
        if "ishlamayabdiku" in norm_text or "ishlamayaptiku" in norm_text:
            return True
        return False

    def is_technician_request(self, norm_text):
        """Mijoz admin, texnik, usta yoki mutaxassis chaqirganda yoki bog'lanish so'raganda"""
        phrases = [
            "admin bilan bog'la", "admin bilan bogla", "admin bn bogla", "admin bilan bog'lanish", "admin bilan boglanish", "admin bilan",
            "texnik bilan bog'la", "texnik bilan bogla", "texnik bn bogla", "texnik bilan bog'lanish", "texnik bilan boglanish", "texnik bilan",
            "menga odam javob bersin", "odam javob bersin", "odam bn gaplashay", "odam bilan gaplashay", "odam bilan gaplashmoqchi", "odam bormi", "tirik odam",
            "operator bilan bog'la", "operator bilan bogla", "operator kerak", "operator bormi", "operator",
            "mutaxassis bilan bog'la", "mutaxassis bilan bogla", "mutaxassis kerak", "mutaxassis chaqiring", "mutaxassis",
            "texnik kerak", "admin kerak", "texnik chaqir", "admin chaqir", "usta kerak", "usta bilan bog'la", "usta chaqir",
            "tirik odam bormi", "adminga yozish", "texnikka yozish", "aloqa admin", "admin aloqa", "texnik aloqa"
        ]
        if any(p in norm_text for p in phrases):
            return True
        if norm_text in ["admin", "texnik", "operator", "mutaxassis", "usta"]:
            return True
        person_words = ["admin", "texnik", "operator", "mutaxassis", "usta", "odam", "xodim"]
        action_words = [
            "bog'la", "bogla", "ula", "ulash", "ulang", "chaqir", "kerak", "kere",
            "javob", "kut", "yordam", "gaplash", "aloqa", "yoz", "nomer", "raqam",
            "telefon", "kontakt", "tel"
        ]
        if any(p in norm_text for p in person_words) and any(a in norm_text for a in action_words):
            return True
        return False

    # TechHandlersMixin -> handlers/tech_handlers.py

    def is_payment_made_notification(self, norm_text):
        """Mijoz to'lov amalga oshirganligini (to'ladim, to'lov qildim, pul o'tkazdim va h.k.) bildirsa"""
        if self.is_waiting_promise(norm_text):
            return False

        # 1. Agar to'lash yo'riqnomasi / rekvizit / qanday to'lash so'ralayotgan bo'lsa, bu to'lov xabarnomasi emas
        if any(q in norm_text for q in [
            "qanday to'la", "qayerga to'la", "qayerdan to'la", "to'lash tartibi", "to'lash kerak",
            "to'lamoqchiman", "to'lasam bo'ladi", "to'lash mumkin", "rekvizit", "video", "darslik"
        ]):
            return False

        # 2. Agar aniq to'lovlar tarixi, hisobot yoki to'lov hisob-kitobidan norozilik/e'tiroz/savol bo'lsa
        if any(h in norm_text for h in [
            "tarix", "hisobot", "xisobot", "oyma-oy", "oyma oy", "kesimida",
            "qaysi oy", "qaysi oylar", "yetadigan", "yetishi", "yetadi", "yetmaydi", "yetardi",
            "qanaqasiga", "qanaqa qilib", "qanday qilib", "qani", "nega qarz", "nimaga qarz", "qayerdan qarz",
            "nega", "nimaga", "qayerga", "qayerdan",
            "oldindan to'la", "avans", "ortiqcha",
            "keyingi oy", "kelasi oy", "yil oxirigacha", "yil oxiri",
            "xato", "adash", "noto'g'ri", "qarzim yo'q", "qarz emas"
        ]):
            return False

        # 3. To'lov qilinganligini bildiruvchi aniq iboralar va fe'llar
        payment_phrases = [
            # To'lov qildim / qildik / qilindi
            "to'lov qildim", "to'lov qildik", "to'lov qilindi", "to'lov qilingan", "to'lov qilib bo'ldim",
            "to'lov qilib bo'ldik", "to'lov qilib bo'lingan", "to'lov qilib qo'ydim", "to'lov qilib qo'ydik",
            "to'lov amalga oshirildi", "to'lov amalga oshirdim", "to'lov amalga oshirdik",
            "to'lov bo'ldi", "to'lov bo'lgan", "to'lov o'tdi", "to'lov tushdi",
            "to'lovni qildim", "to'lovni qildik", "to'lovimni qildim", "to'lovimizni qildik",
            "to'lovini qildim", "to'lovini qildik", "to'lovni to'ladim", "to'lovini to'ladim",

            # To'ladim / to'ladik / to'landi
            "to'ladim", "to'ladik", "to'landi", "to'ladimku", "to'ladikku",
            "to'lab bo'ldim", "to'lab bo'ldik", "to'lab bo'lingan",
            "to'lab qo'ydim", "to'lab qo'ydik", "to'lab berdim", "to'lab berdik",
            "to'lab tashladim", "to'lab tashladik", "to'lab yubordim", "to'lab yubordik",
            "to'lab ketdim", "to'lab o'tdim",

            # Pul o'tkazdim / tashladim
            "pul o'tkazdim", "pul o'tkazdik", "pul o'tkazildi", "pul o'tdi", "pul tushdi",
            "pul tashladim", "pul tashladik", "pul tashlandi",
            "pulini to'ladim", "pulini to'ladik", "pulini o'tkazdim", "pulini tashladim",
            "puli to'landi", "puli o'tkazildi", "puli tashlandi",
            "pul o'tkazib berdim", "pul tashlab berdim", "pul o'tkazib yubordim", "pul tashlab yubordim",

            # Oplata
            "oplata qildim", "oplata qildik", "oplata qilindi", "oplata bo'ldi",
            "oplata qilib bo'ldik", "oplata qilib qo'ydik",
            "oplatili", "oplatil", "oplacheno", "oplata sdelana",

            # Ilovalar orqali
            "clickdan to'ladim", "click orqali to'ladim", "clickdan to'lov qildim",
            "paymedan to'ladim", "payme orqali to'ladim", "paymedan to'lov qildim",
            "bankdan to'ladim", "bank orqali to'ladim", "paynetdan to'ladim",

            # Mana to'ladim
            "mana to'ladim", "mana to'lov qildim", "mana tashladim", "mana o'tkazdim", "mana to'ladik"
        ]

        if any(p in norm_text for p in payment_phrases):
            return True

        words = norm_text.split()
        if any(w in ["to'ladim", "to'ladik", "to'landi", "to'ladimku", "to'ladikku", "oplatil", "oplatili", "oplacheno"] for w in words):
            return True

        has_pay = any(w in norm_text for w in ["to'lov", "pul", "oplata", "to'lovni"])
        has_done = any(w in norm_text for w in ["qildim", "qildik", "bo'ldi", "o'tkazdim", "tashladim", "o'tdi", "yubordim", "berdim", "utkazdim", "utkazdik"])
        if has_pay and has_done:
            return True

        return False

    def is_payment_history_query(self, norm_text, session=None):
        """Mijoz qaysi oyga qancha to'laganini bilmoqchi bo'lsa yoki to'lov/qarzdorlik bo'yicha norozilik bildirsa"""
        # Yillik / Fiskal modul bo'yicha bo'lsa, bu oylik to'lovlar tarixi emas!
        yearly_kw_pattern = r"(yillik\w*|fiskal\w*|feskal\w*|feskalmopdul\w*|fiskalmopdul\w*|modul\w*|mopdul\w*|fm\b|duk\b)"
        if re.search(yearly_kw_pattern, norm_text):
            return False

        # Z-hisobot yoki smena yopish bo'lsa, bu to'lovlar tarixi emas!
        if re.search(r"\b(z\s*hisobot|z\s*otchet|z\s*otchyot|x\s*hisobot|smena\s*yop|kun\s*yop)\b", norm_text):
            return False

        # Agar to'lov amalga oshirilganligi haqida toza xabar berilayotgan bo'lsa, bu tarix emas!
        if self.is_payment_made_notification(norm_text):
            return False

        # Faqat toza to'lash yo'riqnomasi / qanday to'lash so'ralayotgan bo'lsa (tarix/e'tiroz bo'lmasa)
        pure_pay_intents = [
            "qanday to'lasam", "qanday to'layman", "qanday to'lash kerak", "qayerga to'layman", "to'lash tartibi", "to'lov qilish tartibi",
            "qannay tulaman", "qannay tolayman", "qanday tulaman", "qannay to'layman", "buni qanday to'layman", "qanday to'layman buni",
            "qanaqa to'laydi", "qanaqa qilib to'laymiz", "shot bering"
        ]
        if any(p in norm_text for p in pure_pay_intents) and not any(h in norm_text for h in ["tarix", "hisobot", "to'lagan", "to'lab", "qani", "yetadigan", "yetishi", "yetadi", "oldindan"]):
            return False

        phrases = [
            # Aniq tarix va hisobot so'rovlari
            "to'lovlar tarixi va hisoboti", "to'lovlar tarixi va xisoboti", "tulovlar tarixi va xisoboti", "tulovlar tarixi va hisoboti",
            "to'lovlar tarixi", "to'lov tarixi", "to'lovlarim tarixi", "tarixni ko'rsat", "to'lovlar hisoboti", "to'lov hisoboti",
            "tolovlar tarixi", "tolov tarixi", "tulov tarixi", "tulovlar tarixi", "oylik tarixi", "oylik to'lovlar tarixi",
            "to'lovlar tarixi", "tarixini ko'rsat", "tarixini ber", "hisobotini ko'rsat", "hisobotini ber",
            "oyma-oy", "oyma oy", "oylar kesimida", "oylar boyicha", "oylar bo'yicha",
            "qaysi oylar to'langan", "qaysi oylarga to'langan", "qaysi oy to'langan", "qaysi oylarga to'langanini",
            "qaysi oylar to'lanmagan", "qaysi oy to'lanmagan", "to'langan oylar", "to'lanmagan oylar",
            "qancha to'laganman", "qancha to'langan", "qaysi oy qancha",

            # To'langanini ta'kidlash / norozilik (o'tgan oylar yoki oldindan to'langanligi)
            "to'laganman", "to'laganmanku", "to'lagandim", "to'lagandimku",
            "to'lab qo'yganman", "to'lab qo'yganmanku",
            "to'lab qo'ygandim", "to'lab qo'ygandimku", "to'lab qo'yganmiz", "to'lab qo'yganmizku", "to'lab qo'ygandik", "to'lab qo'ygandikku",
            "to'lab bo'lganman", "to'lab bo'lganmanku", "to'lab bo'lgandim", "to'lab bo'lgandimku", "to'lab bo'lganmiz",
            "to'lagandik", "to'lagandikku", "to'laganmiz", "to'laganmizku",
            "men to'laganman", "men to'lagandim", "biz to'laganmiz", "biz to'lagandik",
            "to'langan bo'lishi kerak", "to'langan bo'lishi", "to'langan edi", "to'lagan edim",
            "to'lab ketganman", "to'lab ketgandim", "to'lab bergandim",

            # Yetishi kerak / yetadi / yetmaydi / qanaqasiga
            "qanaqasiga", "yetishi kerak", "yetishi", "yetadi", "yetmaydi", "yetardi", "yetmasligi",
            "yetadigan qilib", "yetadigan",

            # Keyingi oylar / avans / oldindan to'lov da'vosi / yil oxirigacha
            "keyingi oyga ham", "keyingi oyga", "keyingi oy uchun ham", "keyingi oy uchun", "keyingi oylarga",
            "kelasi oyga ham", "kelasi oyga", "kelasi oy uchun ham", "kelasi oy uchun", "kelasi oylarga",
            "yil oxirigacha", "yil oxiri", "yil oxirigacha ham", "yilgacha",
            "oldindan to'langan", "oldindan to'lab", "oldindan to'lagan", "avans to'langan", "avans to'lagan",
            "ortiqcha to'lagan", "ortiqcha to'langan", "to'laganim qani", "pulim qani", "to'lagan pulim",
            "to'lagan pullarim", "to'langan pul", "pul to'lagan", "to'lagan pullar", "to'lagan pul",

            # Qarzdorlikdan norozilik va e'tirozlar
            "nimaga qarz", "nimaga qarzdorlik", "nega qarz", "nega qarzdorlik",
            "qayerdan qarz", "qayerdan qarzdorlik", "qarzim yo'q", "qarz yo'q", "qarz yo'q edi", "qarzdor emas",
            "qarz emasman", "qarz emasmiz", "qarz chiqaryapti", "qarz ko'rsatyapti",
            "adashyapsiz", "noto'g'ri", "notugri", "noyugri", "xato hisoblangan", "noto'g'ri hisoblangan",
            "noto'g'ri hisoblayapsiz", "notugri hisoblayapsila", "xato hisoblayapsiz",
            "ko'rinmayapti", "korinmayapti", "chiqmayapti", "tushmagan", "to'lanmagan bo'lib", "tulanmagan bolib", "to'lanmagan chiqaryapti"
        ]

        if any(p in norm_text for p in phrases):
            return True

        months_pattern = r"(?:yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|sentyabr|oktabr|oktyabr|noyabr|dekabr)"
        if re.search(rf"\b{months_pattern}\w*\b", norm_text) and re.search(r"\b(t(?:o'?|o|u)la\w*|pul\w*)\b", norm_text):
            return True
        if re.search(r"\b(k(?:o'?|u)rinmay\w*|tushmagan\w*|chiqmay\w*|tulanmagan\w*|to'?lanmagan\w*)\b", norm_text) and re.search(r"\b(t(?:o'?|o|u)lov|pul)\b", norm_text):
            return True

        # Tarix yoki hisobot so'zi bo'lsa
        if any(w in norm_text for w in ["tarix", "tarixi", "hisobot", "hisoboti", "xisobot", "xisoboti"]):
            return True

        # Qaysi oylar: masalan "qaysi oylarga to'langanini ko'rsat"
        if "qaysi" in norm_text and ("oy" in norm_text or "oylar" in norm_text):
            return True

        # Semantik tekshiruv: agar to'lov/pul so'zi bilan birga e'tiroz, savol, muddat yoki qo'shimchalar bo'lsa
        has_pay_word = any(w in norm_text for w in [
            "to'la", "to'lov", "pul", "tulan", "tulov", "to'lag", "to'lagan", "to'lovdim", "to'lashim"
        ])
        has_complaint_marker = any(w in norm_text for w in [
            "ku", "edi", "edim", "ediku", "qo'ygan", "qo'ydim", "qo'ygandim", "bo'lgan", "bo'lgandim", 
            "yetadigan", "yetishi", "yetadi", "yetmaydi", "yetardi", "keyingi", "kelasi",
            "yil", "oxirigacha", "oxiri",
            "avans", "oldindan", "ortiqcha", "qani", "nega", "nimaga", "qayerga", "qayerdan", "qanaqasiga",
            "adash", "xato", "noto'g'ri", "yo'q edi"
        ])
        if has_pay_word and has_complaint_marker:
            return True

        # Agar session da INN mavjud bo'lsa (mijoz hozirgina abonent holatini tekshirgan bo'lsa):
        # Har qanday e'tiroz yoki savol (masalan: "yetishi kerak", "qanaqasiga", "yil oxirigacha", "xato") to'lovlar tarixini chiqarishi kerak!
        if session and getattr(session, "inn", None):
            dispute_terms = [
                "qanaqasiga", "yetishi kerak", "yetishi", "yetadi", "yetmaydi", "adashyapsiz", 
                "xato", "noto'g'ri", "qarzim yo'q", "qarz emas", "nega qarz", "nimaga qarz",
                "yil oxirigacha", "keyingi oy", "kelasi oy"
            ]
            if any(term in norm_text for term in dispute_terms):
                return True

        return False

    def classify_identifier(self, text):
        """
        Matndagi maxsus raqamlar va identifikatorlarni aniq ajratib beradi:
        - INN: 9 xonali (STIR)
        - JSHSHIR: 14 xonali (PINFL)
        - FM: VG, LG, FM, MF, UZ prefiksi bilan yoki FM deb belgilangan fiskal modul raqami
        - BANK_ACCOUNT: 20 xonali bank hisob raqami (20... bilan boshlanadi)
        - PHONE: O'zbekiston telefon raqamlari (+998... yoki 9 xonali mobil raqam)
        - MFO: 5 xonali bank MFO kodi
        """
        if not text:
            return {"type": None, "value": None}

        raw = str(text).strip()
        # Havolalar bo'lsa
        if any(h in raw.lower() for h in ["http://", "https://", "t.me/", "telegram.me/"]):
            return {"type": None, "value": None}

        clean = re.sub(r"[\s\-_\.:,]", "", raw).upper()
        digits = re.sub(r"\D", "", raw)

        # 1. Bank hisob raqami (X/R): 20 xonali raqam (20 bilan boshlanadi)
        m_xr = re.search(r"\b(20\d{18})\b", raw) or re.search(r"\b(20\d{18})\b", clean)
        if m_xr or (len(digits) == 20 and digits.startswith("20")):
            val = m_xr.group(1) if m_xr else digits
            return {"type": "BANK_ACCOUNT", "value": val}

        # 2. Fiskal Modul (FM): Boshida 2 ta harf va 10 ta raqam (va 10-12 ta raqam)
        # Qoida: Fiskal modul raqami har doim boshida 2 ta harf va 10 ta raqam bo'ladi (masalan: UZ2007150687, VG2028081065, LG4202306245, UZ200715068777).
        m_fm_prefix = re.search(r"\b([A-Za-z]{2}|[А-Яа-яЁё]{2})[_\-\s]?(\d{10,12})\b", raw)
        if m_fm_prefix:
            pfx = m_fm_prefix.group(1).upper()
            cyr_map = {"ЛГ": "LG", "ФМ": "FM", "МФ": "MF", "УЗ": "UZ", "ВГ": "VG", "ЛG": "LG", "LГ": "LG"}
            pfx = cyr_map.get(pfx, pfx)
            cyr_single = {'А':'A','В':'V','Г':'G','Д':'D','Е':'E','Ж':'J','З':'Z','И':'I','К':'K','Л':'L','М':'M','Н':'N','О':'O','П':'P','Р':'R','С':'S','Т':'T','У':'U','Ф':'F','Х':'X'}
            pfx = "".join(cyr_single.get(ch, ch) for ch in pfx)
            return {"type": "FM", "value": f"{pfx}{m_fm_prefix.group(2)}"}

        # Matn tozalangan holatda (probelsiz, tinish belgilarisiz):
        clean_fm = re.sub(r"[\s\-_\.:,]", "", raw).upper()
        cyr_map = {"ЛГ": "LG", "ФМ": "FM", "МФ": "MF", "УЗ": "UZ", "ВГ": "VG"}
        for c_k, c_v in cyr_map.items():
            if clean_fm.startswith(c_k):
                clean_fm = c_v + clean_fm[len(c_k):]
                break
        if 12 <= len(clean_fm) <= 14 and clean_fm[:2].isalpha() and clean_fm[2:].isdigit():
            return {"type": "FM", "value": clean_fm}

        # "FM" yoki "fiskal modul" deb belgilangan raqam
        m_fm_word = re.search(r"(?:fm|фм|fiskal\s*modul|фискал\s*модул[ья]?)[:\s\-a-zа-яё]*(\d{10,12})\b", raw, re.IGNORECASE)
        if m_fm_word:
            return {"type": "FM", "value": m_fm_word.group(1)}

        # 4. Telefon raqamlari (+998... yoki 998...)
        m_tel_998 = re.search(r"(?:\+?998)[_\-\s]?(\d{2})[_\-\s]?(\d{3})[_\-\s]?(\d{2})[_\-\s]?(\d{2})\b", raw)
        if m_tel_998:
            return {"type": "PHONE", "value": "+998" + "".join(m_tel_998.groups())}

        # Telefon konteksti bo'lsa (tel: 901234567)
        m_tel_word = re.search(r"(?:tel|telefon|aloqa|nomer)\s*[:\-]?\s*(\d{9})\b", raw, re.IGNORECASE)
        if m_tel_word:
            return {"type": "PHONE", "value": m_tel_word.group(1)}

        # 9 xonali mobil telefon raqamlari (90, 91, 92, 93, 94, 95, 97, 98, 99, 33, 88, 77, 50, 55, 20)
        # Agar matnda aniq "inn" yoki "stir" deb yozilmagan bo'lsa
        m_tel_9 = re.search(r"\b(90|91|92|93|94|95|97|98|99|33|88|77|50|55)[_\-\s]?(\d{3})[_\-\s]?(\d{2})[_\-\s]?(\d{2})\b", raw)
        if m_tel_9 and len(digits) == 9 and not re.search(r"(?:inn|stir|инн|стир)", raw, re.IGNORECASE):
            return {"type": "PHONE", "value": digits}

        # 5. JSHSHIR deb belgilangan yoki aniq 14 xonali son
        m_jsh_lbl = re.search(r"(?:jshshir|жшшир|pinfl|пинфл)[:\s\-]*([0-9\s\-]{14})\b", raw, re.IGNORECASE)
        if m_jsh_lbl:
            d14 = re.sub(r"\D", "", m_jsh_lbl.group(1))
            if len(d14) == 14:
                return {"type": "JSHSHIR", "value": d14}

        m_14 = re.findall(r"\b\d{14}\b", raw) or re.findall(r"\b\d{14}\b", clean)
        if m_14:
            return {"type": "JSHSHIR", "value": m_14[0]}

        # 6. STIR / INN deb belgilangan yoki aniq 9 xonali son
        m_inn_lbl = re.search(r"(?:inn|stir|инн|стир)[:\s\-]*([0-9\s\-]{9})\b", raw, re.IGNORECASE)
        if m_inn_lbl:
            d9 = re.sub(r"\D", "", m_inn_lbl.group(1))
            if len(d9) == 9:
                return {"type": "INN", "value": d9}

        m_9 = re.findall(r"\b\d{9}\b", raw) or re.findall(r"\b\d{9}\b", clean)
        if m_9:
            cand = m_9[0]
            if cand[:2] in ["90", "91", "92", "93", "94", "95", "97", "98", "99", "33", "88", "77", "50", "55"] and not re.search(r"(?:inn|stir|инн|стир)", raw, re.IGNORECASE):
                return {"type": "PHONE", "value": cand}
            return {"type": "INN", "value": cand}

        # 7. MFO (5 xonali raqam)
        m_mfo = re.search(r"(?:mfo|мфо)[:\s\-]*(\d{5})\b", raw, re.IGNORECASE)
        if m_mfo or (len(digits) == 5 and re.search(r"\b0\d{4}\b", clean)):
            return {"type": "MFO", "value": m_mfo.group(1) if m_mfo else digits}

        return {"type": None, "value": None}

    def extract_inn(self, text):
        """Matndan 9 xonali (INN) yoki 14 xonali (JSHSHIR) raqamni topish (bo'sh joy va so'zlar orasidan ham)"""
        c = self.classify_identifier(text)
        if c["type"] in ["INN", "JSHSHIR"]:
            return c["value"]
        if text:
            # Bo'sh joylar bilan ajratilgan yoki so'zga yopishgan 14 yoki 9 xonali raqamni ajratish
            m14 = re.search(r"(?<!\d)(?:\d\s*){14}(?!\d)", text)
            if m14:
                digits = re.sub(r"\D", "", m14.group(0))
                if len(digits) == 14:
                    return digits
            m9 = re.search(r"(?<!\d)(?:\d\s*){9}(?!\d)", text)
            if m9:
                digits = re.sub(r"\D", "", m9.group(0))
                if len(digits) == 9:
                    return digits
        return None

    @staticmethod
    def is_valid_fm_value(val):
        """FM raqami formati tekshiruvi: boshida 2 ta harf va 10 ta raqam (va 10-12 ta raqam)"""
        if not val:
            return False
        s = re.sub(r"[^A-Za-z0-9]", "", str(val).upper())
        cyr_map = {"ЛГ": "LG", "ФМ": "FM", "МФ": "MF", "УЗ": "UZ", "ВГ": "VG"}
        for c_k, c_v in cyr_map.items():
            if str(val).upper().startswith(c_k):
                s = c_v + re.sub(r"\D", "", str(val))
                break
        return (12 <= len(s) <= 14 and s[:2].isalpha() and s[2:].isdigit()) or s.startswith(("VG", "LG", "FM", "MF", "UZ"))

    def extract_fm(self, text, is_awaiting_fm=False):
        """Matndan Fiskal Modul (FM) raqamini topish (boshida 2 ta harf va 10 ta raqam)"""
        if not text:
            return None
        c = self.classify_identifier(text)
        if c["type"] == "FM":
            return c["value"]
        # Gap orasida yoki bo'sh joy bilan yozilgan FM: masalan 'Fm1231231231', 'fn 1231231231', 'kl 1231231230'
        m_fm = re.search(r"([A-Za-z]{2})\s*((?:\d\s*){9,12})", text)
        if m_fm:
            prefix = m_fm.group(1).upper()
            digits = re.sub(r"\D", "", m_fm.group(2))
            if 10 <= len(digits) <= 12 or (is_awaiting_fm and len(digits) >= 9):
                return prefix + digits

        # Agar bot mijozdan aynan FM raqamini so'ragan bo'lsa (AWAITING_FM):
        if is_awaiting_fm:
            # Agar foydalanuvchi boshqa aniq identifikator (INN, JSHSHIR, BANK_ACCOUNT, PHONE, MFO) yuborgan bo'lsa:
            if c["type"] in ["INN", "JSHSHIR", "BANK_ACCOUNT", "PHONE", "MFO"]:
                return None
            clean_alnum = re.sub(r"[^A-Za-z0-9]", "", str(text).upper())
            cyr_map = {"ЛГ": "LG", "ФМ": "FM", "МФ": "MF", "УЗ": "UZ", "ВГ": "VG"}
            for c_k, c_v in cyr_map.items():
                if str(text).upper().startswith(c_k):
                    clean_alnum = c_v + re.sub(r"\D", "", str(text))
                    break
            # 2 ta harf va 10-12 ta raqam bo'lsa
            if 12 <= len(clean_alnum) <= 14 and clean_alnum[:2].isalpha() and clean_alnum[2:].isdigit():
                return clean_alnum
            # Yoki 10-12 ta raqamning o'zi bo'lsa (agar mijoz faqat raqam qismini yuborgan bo'lsa)
            if clean_alnum.isdigit() and 10 <= len(clean_alnum) <= 12:
                return clean_alnum

        return None

    def resolve_inn(self, session, text="", message=None, chat_id=None, user_id=None):
        """Mijoz yoki guruh bo'yicha INN/JSHSHIR raqamini 8 soatlik xotira va barcha manbalardan aniqlash"""
        # 1. Matndan INN topish (agar xabarda INN yozilgan bo'lsa)
        if text:
            direct_inn = self.extract_inn(text)
            if direct_inn:
                if session:
                    session.is_reset_fresh = False
                return direct_inn

        # Agar mijoz /salombot orqali xotirasini tozalagan bo'lsa (yangi mijoz):
        # Guruhdagi boshqa shaxslarning yoki guruhning eski xotirasidagi INN raqamini unga aslo ulab qo'ymaslik kerak!
        if session and getattr(session, "is_reset_fresh", False):
            if message:
                reply_to = message.get("reply_to_message")
                if reply_to:
                    reply_text = reply_to.get("text") or reply_to.get("caption") or ""
                    reply_inn = self.extract_inn(reply_text)
                    if reply_inn:
                        session.is_reset_fresh = False
                        return reply_inn
            return None

        # 2. Sessiyadan olish (Mijozning 8 soatlik shaxsiy xotirasi)
        if session and getattr(session, "inn", None):
            return str(session.inn).strip()

        # 3. Agar foydalanuvchi botning avvalgi xabariga reply qilgan bo'lsa (reply_to_message)
        if message:
            reply_to = message.get("reply_to_message")
            if reply_to:
                reply_text = reply_to.get("text") or reply_to.get("caption") or ""
                reply_inn = self.extract_inn(reply_text)
                if reply_inn:
                    return reply_inn

        # 4. Guruh / chat umumiy xotirasidan (agar sessiya reset qilinmagan bo'lsa)
        if chat_id and not (session and getattr(session, "is_reset_fresh", False)):
            chat_info = session_mgr.get_chat_info(chat_id)
            if chat_info.get("inn"):
                return str(chat_info["inn"]).strip()

        # 5. Agar FM raqami xotirada bo'lsa, Exceldan FM bo'yicha INN ni topish
        if session and getattr(session, "fm_number", None):
            fm_info = excel_service.find_by_fm(session.fm_number)
            if fm_info and fm_info.get("inn"):
                return str(fm_info.get("inn")).strip()

        # 6. Agar tashkilot nomi xotirada bo'lsa, Exceldan nomi bo'yicha topish
        if session and getattr(session, "org_name", None):
            org_info = excel_service.find_by_org_name(session.org_name)
            if org_info and org_info.get("query"):
                return str(org_info.get("query")).strip()

        # 7. Faol tiketdan olish
        if user_id:
            ticket = ticket_service.find_ticket_by_user_id(user_id)
            if ticket and ticket.get("inn"):
                return str(ticket.get("inn")).strip()

        return None

    # ExcelHandlersMixin (PaymentHistory) -> handlers/excel_handlers.py

    # AIHandlersMixin -> handlers/ai_handlers.py

    # CallbackHandlersMixin -> handlers/callback_handlers.py

    # ExcelHandlersMixin (INN/FM) -> handlers/excel_handlers.py

    def handle_message(self, message):
        """Har bir xabarni qayta ishlash"""
        chat_id = message["chat"]["id"]
        chat_type = message["chat"].get("type", "private")
        message_id = message["message_id"]
        from_user = message.get("from") or {}
        sender_chat = message.get("sender_chat") or {}
        user_id = from_user.get("id") or sender_chat.get("id") or chat_id
        first_name = from_user.get("first_name") or sender_chat.get("title") or "Foydalanuvchi"
        username = from_user.get("username") or sender_chat.get("username") or ""

        # Guruhda yoki shaxsiy chatda bo'lsa ham javobni aynan o'sha xabarga reply qilamiz
        reply_to_id = message_id

        # Shaxsiy chatda 'Открыть' (web_app) tugmasi chiqmasligi uchun menyuni tekislash
        if chat_type == "private":
            self.ensure_clean_menu_button(chat_id=chat_id)

        # 0. GIF animatsiya yoki .APK fayl yuborilsa darhol guruhdan yoki chatdan o'chirish
        is_gif = ("animation" in message)
        is_apk = False
        if "document" in message:
            doc = message["document"]
            doc_name = (doc.get("file_name") or "").lower()
            doc_mime = (doc.get("mime_type") or "").lower()
            if doc_name.endswith(".apk") or "application/vnd.android.package-archive" in doc_mime:
                is_apk = True
            if doc_name.endswith(".gif") or "image/gif" in doc_mime:
                is_gif = True

        if is_gif or is_apk:
            try:
                self.bot.api_request("deleteMessage", {"chat_id": chat_id, "message_id": message_id})
            except Exception as del_err:
                print(f"[DELETE] GIF/APK xabarni o'chirishda xatolik: {del_err}")
            return

        # 0.0. Kanalga bog'langan Muhokama (Fikr bildirish) guruhi xabarlari
        if str(chat_id) == str(config.DISCUSSION_GROUP_ID):
            # A) Kanal postining avtomatik nusxasi (automatic forward):
            fwd_chat = message.get("forward_from_chat", {})
            chan_msg_id = message.get("forward_from_message_id")
            if chan_msg_id and (str(fwd_chat.get("id")) == str(config.TECHNICIAN_CHANNEL_ID) or message.get("is_automatic_forward")):
                group_msg_id = message_id
                ticket = ticket_service.link_discussion_id(chan_msg_id, group_msg_id)
                if ticket:
                    print(f"[DISCUSSION_LINK] Bog'landi: Kanal post {chan_msg_id} -> Guruh xabar {group_msg_id}")
                return

            # B) Texnik mutaxassis tomonidan sharh (fikr bildirish) yozilgan bo'lsa:
            is_anon_admin = (from_user.get("id") == 1087968824 or sender_chat.get("id") == config.DISCUSSION_GROUP_ID)
            if from_user.get("is_bot") and not is_anon_admin:
                return

            # Qaysi tiketga tegishli ekanligini aniqlaymiz:
            thread_id = message.get("message_thread_id")
            reply_to = message.get("reply_to_message")
            ticket = None
            if thread_id:
                ticket = ticket_service.find_ticket_by_discussion_id(thread_id)
            if not ticket and reply_to:
                rep_id = reply_to.get("message_id")
                ticket = ticket_service.find_ticket_by_discussion_id(rep_id)
                if not ticket and reply_to.get("forward_from_message_id"):
                    ticket = ticket_service.find_ticket_by_channel_msg_id(reply_to["forward_from_message_id"])

            if ticket:
                ticket_service.tickets[str(message_id)] = ticket
                client_uid = ticket.get("user_id")
                target_chat_id = ticket.get("chat_id") or client_uid
                is_group_chat = (str(target_chat_id) != str(client_uid))
                target_reply_id = ticket.get("message_id") if is_group_chat else None

                if is_anon_admin:
                    tech_name = "Mas'ul mutaxassis"
                    tech_username = "admin"
                else:
                    tech_name = from_user.get("first_name", "") + (" " + from_user.get("last_name", "") if from_user.get("last_name") else "")
                    tech_name = tech_name.strip() or "Texnik mutaxassis"
                    tech_username = from_user.get("username", "")
                raw_text = (message.get("text") or message.get("caption") or "").strip()
                claimed_by = ticket.get("claimed_by")

                norm_cmd = raw_text.lower().strip()
                base_cmd = norm_cmd.split("@")[0].strip()

                # 0.9. Boshqa texnik suhbatga qo'shilishi (/davomettirish):
                if base_cmd in ["/davomettirish", "davomettirish", "/davom_ettirish", "davom ettirish"]:
                    try:
                        self.bot.delete_message(chat_id, message_id)
                    except Exception:
                        pass

                    ticket_service.add_technician_to_ticket(ticket, user_id, tech_name, tech_username)

                    # Kanaldagi asosiy postni yangilaymiz (Mas'ul mutaxassislar ro'yxati yangilanadi)
                    chan_id = config.TECHNICIAN_CHANNEL_ID
                    chan_msg_id = ticket.get("channel_message_id")
                    if chan_id and chan_msg_id:
                        updated_text = ticket_service.format_channel_card(ticket)
                        is_photo = ticket.get("is_photo", False)
                        self.bot.edit_ticket_card(chan_id, chan_msg_id, updated_text, is_photo=is_photo)

                    # Muhokama guruhiga tasdiqlovchi xabar yuboramiz
                    u_tag = f"@{tech_username}" if tech_username else tech_name
                    self.bot.send_message(
                        chat_id,
                        f"👨‍💻 *Texnik mutaxassis {u_tag} suhbatga muvaffaqiyatli qo'shildi.*\nEndi ushbu mijoz bilan avvalgi texnik ham, yangi texnik ham birgalikda muloqot qilishi mumkin 👇",
                        reply_to_message_id=ticket.get("group_discussion_id")
                    )
                    # Mijozga yangi texnik qo'shilgani haqida xabar yuborilmaydi (mijozga bildirish shart emas)
                    return

                # 1. Texnik '+' yuborganda:
                if raw_text == "+" or (raw_text.startswith("+") and len(raw_text) <= 3):
                    # '+' xabarini guruhdan darhol o'chiramiz
                    try:
                        self.bot.delete_message(chat_id, message_id)
                    except Exception:
                        pass

                    # Guruh orqali qabul qilindi -> Texnikning shaxsiy chatiga borgan xabarni o'chirish (Cross-delete)
                    ticket["claimed_in"] = "group"
                    self.cross_delete_other(ticket, accepted_source="group")

                    # A) Agar bu to'lov kvitansiyasi bo'lsa: '+' bosilganda avtomatik faollashtirildi xabari yuborilib suhbat yopiladi!
                    if ticket.get("type") == "kvitansiya" or ticket.get("is_receipt"):
                        client_msg = "✅ *To'lov kvitansiyangiz qabul qilindi va apparatingiz faollashtirildi. Apparatingizni ishlatib ko'rishingiz mumkin!*"
                        self.bot.send_message(target_chat_id, client_msg, reply_to_message_id=target_reply_id)

                        # Kanaldagi asosiy postni tahrirlash (To'lov tasdiqlandi va tugatildi deb yoziladi)
                        self.mark_ticket_finished(ticket, tech_name, tech_username, status_text="To'lov tasdiqlandi (Faollashtirildi va tugatilgan)")

                        ticket_service.close_ticket(client_uid)
                        if client_uid:
                            cs = session_mgr.get_session(client_uid)
                            if cs and cs.state == "ADMIN_BOGLANISH":
                                cs.state = "NORMAL"
                                session_mgr.save_sessions()

                        self.bot.send_message(
                            chat_id,
                            f"✅ *To'lov kvitansiyasi tasdiqlandi ({tech_name}).*\nMijozga apparat faollashtirilgani haqida xabar yuborildi va suhbat yakunlandi.",
                            reply_to_message_id=ticket.get("group_discussion_id")
                        )
                        return

                    # B) Oddiy nosozlik murojaati bo'lsa:
                    # Agar allaqachon boshqa texnik qabul qilgan bo'lsa va bu texnik hali biriktirilmagan bo'lsa:
                    if claimed_by and not (is_anon_admin or ticket_service.is_tech_authorized(ticket, user_id)):
                        c_name = claimed_by.get("name", "Boshqa texnik")
                        self.bot.send_message(
                            chat_id,
                            f"⚠️ *Ushbu murojaatni allaqachon {c_name} qabul qilgan.*\nAgar siz ham muloqotni birga davom ettirmoqchi bo'lsangiz, «/davomettirish» buyrug'ini yuboring.",
                            reply_to_message_id=ticket.get("group_discussion_id")
                        )
                        return

                    # Qabul qilish
                    tech_info = {
                        "user_id": user_id,
                        "name": tech_name,
                        "username": tech_username,
                        "time": time.time()
                    }
                    ticket["claimed_by"] = tech_info
                    ticket_service.add_technician_to_ticket(ticket, user_id, tech_name, tech_username)

                    # Kanaldagi asosiy postni tahrirlash (Kim qabul qilgani va holati yangilanadi)
                    chan_id = config.TECHNICIAN_CHANNEL_ID
                    chan_msg_id = ticket.get("channel_message_id")
                    if chan_id and chan_msg_id:
                        updated_text = ticket_service.format_channel_card(ticket)
                        is_photo = ticket.get("is_photo", False)
                        self.bot.edit_ticket_card(chan_id, chan_msg_id, updated_text, is_photo=is_photo)

                    # Muhokama (Fikr bildirish) guruhiga tasdiqlovchi xabar
                    u_tag = f"@{tech_username}" if tech_username else tech_name
                    self.bot.send_message(
                        chat_id,
                        f"👨‍💻 *Murojaatni texnik mutaxassis {u_tag} qabul qildi.*\nEndi mijoz bilan shu yerda sharhlar orqali muloqot qilishingiz mumkin 👇",
                        reply_to_message_id=ticket.get("group_discussion_id")
                    )

                    # Mijozga muloyim xabarnoma (tegishli chat yoki guruhga)
                    if not ticket.get("accept_notified"):
                        ticket["accept_notified"] = True
                        try:
                            self.bot.send_message(
                                target_chat_id,
                                "👨‍💻 *Murojaatingizni mas'ul texnik mutaxassisimiz qabul qildi, tez orada javob yozadi!*",
                                reply_to_message_id=target_reply_id
                            )
                        except Exception:
                            pass
                    ticket_service.save_tickets()
                    return

                # 2. Oddiy xabar yozilganda:
                # Guruh orqali qabul qilindi -> Texnik shaxsiy chatidagi xabarni o'chirish (Cross-delete)
                if not ticket.get("claimed_in") or ticket.get("claimed_in") != "group":
                    ticket["claimed_in"] = "group"
                    self.cross_delete_other(ticket, accepted_source="group")

                # Agar murojaat hali hech kim tomonidan qabul qilinmagan bo'lsa:
                if not claimed_by:
                    tech_info = {
                        "user_id": user_id,
                        "name": tech_name,
                        "username": tech_username,
                        "time": time.time()
                    }
                    ticket["claimed_by"] = tech_info
                    ticket["accept_notified"] = True
                    ticket_service.add_technician_to_ticket(ticket, user_id, tech_name, tech_username)
                    chan_id = config.TECHNICIAN_CHANNEL_ID
                    chan_msg_id = ticket.get("channel_message_id")
                    if chan_id and chan_msg_id:
                        updated_text = ticket_service.format_channel_card(ticket)
                        is_photo = ticket.get("is_photo", False)
                        self.bot.edit_ticket_card(chan_id, chan_msg_id, updated_text, is_photo=is_photo)
                    ticket_service.save_tickets()
                    claimed_by = ticket["claimed_by"]

                # Agar murojaatni boshqa texnik qabul qilgan bo'lsa va bu texnik hali ruxsat olmagan bo'lsa:
                if not (is_anon_admin or ticket_service.is_tech_authorized(ticket, user_id)):
                    c_name = claimed_by.get("name", "Boshqa texnik") if claimed_by else "Boshqa texnik"
                    self.bot.send_message(
                        chat_id,
                        f"⚠️ *Diqqat!* Ushbu murojaatni {c_name} qabul qilgan.\nXizmat ko'rsatishda chalkashlik bo'lmasligi uchun faqat biriktirilgan mutaxassislar yoza oladi.\n\nAgar siz ham muloqotni birga davom ettirmoqchi bo'lsangiz, «/davomettirish» buyrug'ini yuboring.",
                        reply_to_message_id=message_id
                    )
                    return

                # 2.1 Murojaatni yopish («-» yoki /yakun)
                if base_cmd in ["-", "/yakun", "yakun", "/tugatish", "tugatish", "/yopish", "yopish", "/tamom", "tamom", "/done"]:
                    try:
                        self.bot.delete_message(chat_id, message_id)
                    except Exception:
                        pass

                    # Texnikka yuborilgan mijoz ma'lumotlarini tahrirlab, tagidan 'Tugatilgan' deb yozib qo'yish
                    self.mark_ticket_finished(ticket, tech_name, tech_username, status_text="Tugatilgan (Suhbat yakunlandi)")

                    ticket_service.close_ticket(client_uid)
                    if client_uid:
                        cs = session_mgr.get_session(client_uid)
                        if cs and cs.state == "ADMIN_BOGLANISH":
                            cs.state = "NORMAL"
                            session_mgr.save_sessions()
                    close_msg = "✅ *Texnik mutaxassis bilan suhbat yakunlandi.*\n\nAgar yangi savollaringiz bo'lsa, bemalol murojaat qilishingiz mumkin!"
                    self.bot.send_message(target_chat_id, close_msg, reply_to_message_id=target_reply_id)
                    self.bot.send_message(
                        chat_id,
                        f"✅ *Murojaat muvaffaqiyatli yakunlandi.*\nMijoz bilan suhbat tugatildi.",
                        reply_to_message_id=ticket.get("group_discussion_id")
                    )
                    return

                # 3. Mas'ul mutaxassis xabarini mijozga yetkazish (tegishli chat yoki guruhga):
                tech_text = message.get("text", "") or message.get("caption", "")
                has_delivered = False
                hist_desc = None
                hist_type = None

                if "photo" in message:
                    ph_id = message["photo"][-1]["file_id"]
                    cap = f"👨‍💻 *Mas'ul mutaxassis:*\n\n{tech_text}".strip()
                    res = self.bot.send_photo(target_chat_id, ph_id, caption=cap, reply_to_message_id=target_reply_id)
                    has_delivered = res.get("ok", False)
                    hist_desc = f"Rasm: {tech_text}" if tech_text else "Rasm"
                    hist_type = "photo"
                elif "voice" in message or "audio" in message:
                    v_id = (message.get("voice") or message.get("audio", {})).get("file_id")
                    cap = "🎤 *Mas'ul mutaxassisdan ovozli xabar*"
                    payload = {"chat_id": target_chat_id, "voice": v_id, "caption": cap}
                    if target_reply_id:
                        payload["reply_to_message_id"] = target_reply_id
                    res = self.bot.api_request("sendVoice", payload)
                    if not res.get("ok") and target_reply_id:
                        payload.pop("reply_to_message_id", None)
                        res = self.bot.api_request("sendVoice", payload)
                    has_delivered = res.get("ok", False)
                    hist_desc = "Ovozli xabar"
                    hist_type = "voice"
                elif "video" in message or "animation" in message:
                    vid_id = (message.get("video") or message.get("animation", {})).get("file_id")
                    cap = f"👨‍💻 *Mas'ul mutaxassis:*\n\n{tech_text}".strip()
                    res = self.bot.send_video(target_chat_id, vid_id, caption=cap, reply_to_message_id=target_reply_id)
                    has_delivered = res.get("ok", False)
                    hist_desc = f"Video: {tech_text}" if tech_text else "Video"
                    hist_type = "video"
                elif "document" in message:
                    doc_id = message["document"]["file_id"]
                    doc_name = message["document"].get("file_name", "Fayl")
                    cap = f"👨‍💻 *Mas'ul mutaxassis:*\n\n{tech_text}".strip() if tech_text else f"📁 *Mas'ul mutaxassis yuborgan fayl:* {doc_name}"
                    res = self.bot.send_document(target_chat_id, doc_id, caption=cap, reply_to_message_id=target_reply_id)
                    has_delivered = res.get("ok", False)
                    hist_desc = f"Fayl: {doc_name} ({tech_text})" if tech_text else f"Fayl: {doc_name}"
                    hist_type = "document"
                elif tech_text:
                    resp_to_client = f"👨‍💻 *Mas'ul texnik mutaxassis:*\n\n{tech_text}"
                    res = self.bot.send_message(target_chat_id, resp_to_client, reply_to_message_id=target_reply_id)
                    has_delivered = res.get("ok", False)
                    hist_desc = tech_text
                    hist_type = None

                if has_delivered:
                    if hist_desc:
                        ticket_service.add_tech_response(client_uid, hist_desc, media_type=hist_type)
                    dest_str = f"Guruh {target_chat_id}" if is_group_chat else f"Mijoz {client_uid}"
                    print(f"[TECH_REPLY_DELIVERED] {tech_name} -> {dest_str}")
            return

        # Admin / Texnik tekshiruvi
        is_admin_user = (str(user_id) in [str(i) for i in config.ADMIN_TELEGRAM_IDS]) or (f"@{username}".lower() in [u.lower() for u in config.ADMIN_USERNAMES])

        # 0.1. Agar guruhda admin / texnik biror mijozning xabariga javob (reply) yozsa:
        if chat_type in ["group", "supergroup"] and is_admin_user:
            reply_to_msg = message.get("reply_to_message")
            if reply_to_msg:
                replied_from = reply_to_msg.get("from", {})
                replied_uid = replied_from.get("id")
                if replied_uid and not replied_from.get("is_bot") and str(replied_uid) != str(user_id):
                    # Texnik guruhda mijozga javob bermoqda
                    tech_reply_text = message.get("text", "") or message.get("caption", "")
                    ticket = ticket_service.find_ticket_by_user_id(replied_uid)
                    if ticket and tech_reply_text:
                        ticket = ticket_service.add_tech_response(replied_uid, tech_reply_text)
                        card_kb = ticket_service.get_keyboard(ticket)
                        for am in ticket.get("admin_messages", []):
                            c_text = ticket_service.format_card(ticket, max_len=1000 if am.get("is_photo") else 4000)
                            self.bot.edit_ticket_card(am["chat_id"], am["message_id"], c_text, is_photo=am.get("is_photo"), reply_markup=card_kb)
                    return  # Admin / texnik guruhda mijozga javob berganda bot aralashmaydi va jim turadi!

        if chat_type == "private" and is_admin_user:
            # 1. Texnik alert xabariga Telegram'da "Reply" (javob) qilib yozgan bo'lsa
            reply_to_msg = message.get("reply_to_message")
            if reply_to_msg:
                alert_id = reply_to_msg.get("message_id")
                ticket = ticket_service.find_ticket_by_tech_msg(alert_id)
                if not ticket:
                    alert_content = reply_to_msg.get("text", "") or reply_to_msg.get("caption", "")
                    m_uid = re.search(r"ID:\s*`?(\d+)`?", alert_content)
                    if m_uid:
                        ticket = ticket_service.find_ticket_by_user_id(m_uid.group(1))

                if ticket:
                    target_chat_id = ticket["chat_id"]
                    target_msg_id = ticket.get("message_id")
                    client_name = ticket.get("first_name", "Mijoz")
                    c_uid = ticket.get("user_id")

                    # Chat orqali qabul qilindi -> Texnikni biriktiramiz va kanaldagi xabarni o'chiramiz (Cross-delete)
                    tech_name = from_user.get("first_name", "Texnik")
                    tech_username = from_user.get("username", "")
                    tech_info = {
                        "user_id": user_id,
                        "name": tech_name,
                        "username": tech_username,
                        "time": time.time()
                    }
                    ticket["claimed_by"] = tech_info
                    ticket["claimed_in"] = "chat"
                    ticket["claimed_chat_id"] = chat_id
                    ticket_service.add_technician_to_ticket(ticket, user_id, tech_name, tech_username)
                    self.cross_delete_other(ticket, accepted_source="chat")

                    # A) Matnli xabar
                    if "text" in message:
                        tech_text = message["text"].strip()
                        norm_tech = tech_text.lower().strip()
                        base_cmd = norm_tech.split("@")[0].strip()
                        if base_cmd in ["-", "/yakun", "yakun", "/tugatish", "tugatish", "/yopish", "yopish", "/tamom", "tamom", "/done"]:
                            # Texnikka yuborilgan mijoz ma'lumotini tahrirlab, tagidan 'Tugatilgan' deb yozib qo'yish
                            self.mark_ticket_finished(ticket, tech_name, tech_username, status_text="Tugatilgan (Suhbat yakunlandi)")
                            ticket_service.close_ticket(c_uid)
                            if c_uid:
                                cs = session_mgr.get_session(c_uid)
                                if cs and cs.state == "ADMIN_BOGLANISH":
                                    cs.state = "NORMAL"
                                    session_mgr.save_sessions()
                            try:
                                self.bot.delete_message(chat_id, message_id)
                            except Exception:
                                pass
                            self.bot.send_message(target_chat_id, "✅ *Texnik mutaxassis bilan suhbat yakunlandi.*\n\nAgar yana savollaringiz bo'lsa, bemalol murojaat qilishingiz mumkin!", reply_to_message_id=target_msg_id)
                            self.bot.send_message(chat_id, "✅ *Murojaat muvaffaqiyatli yakunlandi.* Mijoz bilan suhbat tugatildi.", reply_to_message_id=reply_to_msg.get("message_id"))
                            return

                        # '+' yuborilganda:
                        if tech_text == "+" or (tech_text.startswith("+") and len(tech_text) <= 3):
                            try:
                                self.bot.delete_message(chat_id, message_id)
                            except Exception:
                                pass
                            if ticket.get("type") == "kvitansiya" or ticket.get("is_receipt"):
                                client_msg = "✅ *To'lov kvitansiyangiz qabul qilindi va apparatingiz faollashtirildi. Apparatingizni ishlatib ko'rishingiz mumkin!*"
                                self.bot.send_message(target_chat_id, client_msg, reply_to_message_id=target_msg_id)
                                self.mark_ticket_finished(ticket, tech_name, tech_username, status_text="To'lov tasdiqlandi (Faollashtirildi va tugatilgan)")
                                ticket_service.close_ticket(c_uid)
                                if c_uid:
                                    cs = session_mgr.get_session(c_uid)
                                    if cs and cs.state == "ADMIN_BOGLANISH":
                                        cs.state = "NORMAL"
                                        session_mgr.save_sessions()
                                self.bot.send_message(chat_id, "✅ *To'lov kvitansiyasi tasdiqlandi.* Mijozga apparat faollashtirilgani haqida xabar yuborildi va suhbat yakunlandi.", reply_to_message_id=reply_to_msg.get("message_id"))
                                return
                            else:
                                if not ticket.get("accept_notified"):
                                    ticket["accept_notified"] = True
                                    try:
                                        self.bot.send_message(target_chat_id, "👨‍💻 *Murojaatingizni mas'ul texnik mutaxassisimiz qabul qildi, tez orada javob yozadi!*", reply_to_message_id=target_msg_id)
                                    except Exception:
                                        pass
                                    ticket_service.save_tickets()
                                self.bot.send_message(chat_id, "👨‍💻 *Murojaat qabul qilindi.* Endi mijoz bilan shu yerda muloqot qilishingiz mumkin.", reply_to_message_id=reply_to_msg.get("message_id"))
                                return

                        resp = f"👨‍💻 *Texnik mutaxassis javobi:*\n\n{tech_text}"
                        res = self.bot.send_message(target_chat_id, resp, reply_to_message_id=target_msg_id)
                        if res.get("ok"):
                            ticket = ticket_service.add_tech_response(c_uid, tech_text)
                            if ticket:
                                card_kb = ticket_service.get_keyboard(ticket)
                                for am in ticket.get("admin_messages", []):
                                    c_text = ticket_service.format_card(ticket, max_len=1000 if am.get("is_photo") else 4000)
                                    self.bot.edit_ticket_card(am["chat_id"], am["message_id"], c_text, is_photo=am.get("is_photo"), reply_markup=card_kb)
                            # Texnik yozgan xabarni chatdan avtomatik o'chirib tashlaymiz (chalkashmaslik uchun)
                            self.bot.delete_message(chat_id, message_id)
                        else:
                            self.bot.send_message(chat_id, f"❌ Xatolik: Xabar mijozga bormadi ({res.get('error')}).", reply_to_message_id=reply_to_id)
                        return

                    # B) Rasm
                    if "photo" in message:
                        photo_id = message["photo"][-1]["file_id"]
                        tech_cap = message.get("caption", "").strip()
                        caption = f"👨‍💻 *Texnik mutaxassis javobi:*\n\n{tech_cap}" if tech_cap else "👨‍💻 *Texnik mutaxassis javobi*"
                        res = self.bot.send_photo(target_chat_id, photo_id, caption=caption, reply_to_message_id=target_msg_id)
                        if res.get("ok"):
                            desc = f"Rasm: {tech_cap}" if tech_cap else "Rasm"
                            ticket = ticket_service.add_tech_response(c_uid, desc, media_type="photo")
                            if ticket:
                                card_kb = ticket_service.get_keyboard(ticket)
                                for am in ticket.get("admin_messages", []):
                                    c_text = ticket_service.format_card(ticket, max_len=1000 if am.get("is_photo") else 4000)
                                    self.bot.edit_ticket_card(am["chat_id"], am["message_id"], c_text, is_photo=am.get("is_photo"), reply_markup=card_kb)
                            self.bot.delete_message(chat_id, message_id)
                        else:
                            self.bot.send_message(chat_id, f"❌ Xatolik: Rasm mijozga bormadi ({res.get('error')}).", reply_to_message_id=reply_to_id)
                        return

                    # C) Ovozli xabar (Voice)
                    if "voice" in message:
                        payload = {"chat_id": target_chat_id, "voice": message["voice"]["file_id"], "caption": "👨‍💻 *Texnik mutaxassis ovozli xabari*", "reply_to_message_id": target_msg_id}
                        res = self.bot.api_request("sendVoice", payload)
                        if res.get("ok"):
                            ticket = ticket_service.add_tech_response(c_uid, "Ovozli xabar", media_type="voice")
                            if ticket:
                                card_kb = ticket_service.get_keyboard(ticket)
                                for am in ticket.get("admin_messages", []):
                                    c_text = ticket_service.format_card(ticket, max_len=1000 if am.get("is_photo") else 4000)
                                    self.bot.edit_ticket_card(am["chat_id"], am["message_id"], c_text, is_photo=am.get("is_photo"), reply_markup=card_kb)
                            self.bot.delete_message(chat_id, message_id)
                        else:
                            self.bot.send_message(chat_id, f"❌ Xatolik: Ovozli xabar bormadi ({res.get('error')}).", reply_to_message_id=reply_to_id)
                        return

                    # D) Hujjat / Fayl (PDF, rasm, fayllar)
                    if "document" in message:
                        doc_id = message["document"]["file_id"]
                        tech_cap = message.get("caption", "").strip()
                        caption = f"👨‍💻 *Texnik mutaxassis javobi:*\n\n{tech_cap}" if tech_cap else "👨‍💻 *Texnik mutaxassis yuborgan fayl*"
                        res = self.bot.send_document(target_chat_id, doc_id, caption=caption, reply_to_message_id=target_msg_id)
                        if res.get("ok"):
                            doc_title = message["document"].get("file_name", "Fayl")
                            ticket = ticket_service.add_tech_response(c_uid, f"Fayl: {doc_title}", media_type="document")
                            if ticket:
                                card_kb = ticket_service.get_keyboard(ticket)
                                for am in ticket.get("admin_messages", []):
                                    c_text = ticket_service.format_card(ticket, max_len=1000 if am.get("is_photo") else 4000)
                                    self.bot.edit_ticket_card(am["chat_id"], am["message_id"], c_text, is_photo=am.get("is_photo"), reply_markup=card_kb)
                            self.bot.delete_message(chat_id, message_id)
                        else:
                            self.bot.send_message(chat_id, f"❌ Xatolik: Fayl bormadi ({res.get('error')}).", reply_to_message_id=reply_to_id)
                        return

                    # E) Video
                    if "video" in message or "animation" in message:
                        vid_id = message.get("video", {}).get("file_id") or message.get("animation", {}).get("file_id")
                        tech_cap = message.get("caption", "").strip()
                        caption = f"👨‍💻 *Texnik mutaxassis javobi:*\n\n{tech_cap}" if tech_cap else "👨‍💻 *Texnik mutaxassis yuborgan video*"
                        res = self.bot.send_video(target_chat_id, vid_id, caption=caption, reply_to_message_id=target_msg_id)
                        if res.get("ok"):
                            desc = f"Video: {tech_cap}" if tech_cap else "Video"
                            ticket = ticket_service.add_tech_response(c_uid, desc, media_type="video")
                            if ticket:
                                card_kb = ticket_service.get_keyboard(ticket)
                                for am in ticket.get("admin_messages", []):
                                    c_text = ticket_service.format_card(ticket, max_len=1000 if am.get("is_photo") else 4000)
                                    self.bot.edit_ticket_card(am["chat_id"], am["message_id"], c_text, is_photo=am.get("is_photo"), reply_markup=card_kb)
                            self.bot.delete_message(chat_id, message_id)
                        else:
                            self.bot.send_message(chat_id, f"❌ Xatolik: Video bormadi ({res.get('error')}).", reply_to_message_id=reply_to_id)
                        return

            # 1.4. Texnik to'g'ridan-to'g'ri '+' yuborgan bo'lsa (Murojaatni qabul qilish):
            raw_admin_text = (message.get("text") or "").strip()
            clean_first = raw_admin_text.lower().split("@")[0].strip()

            if clean_first == "+" or (clean_first.startswith("+") and len(clean_first) <= 3 and not clean_first.startswith("+998")):
                pending_tickets = [t for t in ticket_service.user_tickets.values() if t.get("status") != "closed"]
                if len(pending_tickets) == 1:
                    ticket_to_claim = pending_tickets[0]
                    target_chat_id = ticket_to_claim["chat_id"]
                    target_msg_id = ticket_to_claim.get("message_id")
                    c_uid = ticket_to_claim.get("user_id")
                    tech_name = from_user.get("first_name", "Texnik")
                    tech_username = from_user.get("username", "")

                    ticket_to_claim["claimed_by"] = {"user_id": user_id, "name": tech_name, "username": tech_username, "time": time.time()}
                    ticket_to_claim["claimed_in"] = "chat"
                    ticket_to_claim["claimed_chat_id"] = chat_id
                    ticket_service.add_technician_to_ticket(ticket_to_claim, user_id, tech_name, tech_username)
                    self.cross_delete_other(ticket_to_claim, accepted_source="chat")

                    # Kanaldagi asosiy postni tahrirlash (Kim qabul qilgani va holati yangilanadi)
                    chan_id = config.TECHNICIAN_CHANNEL_ID
                    chan_msg_id = ticket_to_claim.get("channel_message_id")
                    if chan_id and chan_msg_id:
                        updated_text = ticket_service.format_channel_card(ticket_to_claim)
                        is_photo = ticket_to_claim.get("is_photo", False)
                        self.bot.edit_ticket_card(chan_id, chan_msg_id, updated_text, is_photo=is_photo)

                    if ticket_to_claim.get("type") == "kvitansiya" or ticket_to_claim.get("is_receipt"):
                        client_msg = "✅ *To'lov kvitansiyangiz qabul qilindi va apparatingiz faollashtirildi. Apparatingizni ishlatib ko'rishingiz mumkin!*"
                        self.bot.send_message(target_chat_id, client_msg, reply_to_message_id=target_msg_id)
                        self.mark_ticket_finished(ticket_to_claim, tech_name, tech_username, status_text="To'lov tasdiqlandi (Faollashtirildi va tugatilgan)")
                        ticket_service.close_ticket(c_uid)
                        if c_uid:
                            cs = session_mgr.get_session(c_uid)
                            if cs and cs.state == "ADMIN_BOGLANISH":
                                cs.state = "NORMAL"
                                session_mgr.save_sessions()
                        self.bot.send_message(chat_id, "✅ *To'lov kvitansiyasi tasdiqlandi.* Mijozga apparat faollashtirilgani haqida xabar yuborildi va suhbat yakunlandi.", reply_to_message_id=reply_to_id)
                        return
                    else:
                        if not ticket_to_claim.get("accept_notified"):
                            ticket_to_claim["accept_notified"] = True
                            try:
                                self.bot.send_message(target_chat_id, "👨‍💻 *Murojaatingizni mas'ul texnik mutaxassisimiz qabul qildi, tez orada javob yozadi!*", reply_to_message_id=target_msg_id)
                            except Exception:
                                pass
                            ticket_service.save_tickets()
                        self.bot.send_message(chat_id, f"👨‍💻 *Murojaat qabul qilindi* (Mijoz: {ticket_to_claim.get('first_name', 'Mijoz')}, ID: `{c_uid}`).\nEndi xabar yozishingiz mumkin. Suhbatni yakunlash uchun shunchaki «-» yuboring.", reply_to_message_id=reply_to_id)
                        return
                elif len(pending_tickets) > 1:
                    self.bot.send_message(chat_id, "⚠️ Bir nechta faol murojaat mavjud. Qaysi murojaatni qabul qilmoqchi bo'lsangiz, o'sha xabarga «Reply» qilib «+» yuboring.", reply_to_message_id=reply_to_id)
                    return
                else:
                    self.bot.send_message(chat_id, "ℹ️ Hozirda yangi kutilayotgan murojaat mavjud emas.", reply_to_message_id=reply_to_id)
                    return

            # 1.5. Texnik to'g'ridan-to'g'ri '-' yoki /yakun deb yozgan bo'lsa (Murojaatni yakunlash):
            m_yakun_direct = re.match(r"^(?:-|/yakun|yakun|/tugatish|tugatish|/yopish|yopish)\s+(\d{8,14})$", raw_admin_text, re.IGNORECASE)

            ticket_to_end = None
            if m_yakun_direct:
                ticket_to_end = ticket_service.find_ticket_by_user_id(m_yakun_direct.group(1))
            elif clean_first in ["-", "/yakun", "yakun", "/tugatish", "tugatish", "/yopish", "yopish", "/tamom", "tamom", "/done"]:
                active_list = [t for t in ticket_service.user_tickets.values() if t.get("status") != "closed"]
                if len(active_list) == 1:
                    ticket_to_end = active_list[0]
                elif len(active_list) > 1:
                    self.bot.send_message(chat_id, "⚠️ Bir nechta faol murojaat mavjud. Qaysi mijoz bilan suhbatni tugatmoqchi bo'lsangiz, o'sha xabarga «Reply» qilib «-» deb yozing yoki «- <ID>» yuboring.", reply_to_message_id=reply_to_id)
                    return
                else:
                    self.bot.send_message(chat_id, "ℹ️ Hozirda faol murojaat mavjud emas.", reply_to_message_id=reply_to_id)
                    return

            if ticket_to_end:
                t_uid = ticket_to_end.get("user_id")
                t_target_chat = ticket_to_end.get("chat_id") or t_uid
                t_target_msg = ticket_to_end.get("message_id")
                t_tech_name = from_user.get("first_name", "Texnik")
                t_tech_uname = from_user.get("username", "")

                self.mark_ticket_finished(ticket_to_end, t_tech_name, t_tech_uname, status_text="Tugatilgan (Suhbat yakunlandi)")
                ticket_service.close_ticket(t_uid)
                cs = session_mgr.get_session(t_uid)
                if cs and cs.state == "ADMIN_BOGLANISH":
                    cs.state = "NORMAL"
                    session_mgr.save_sessions()
                try:
                    self.bot.delete_message(chat_id, message_id)
                except Exception:
                    pass
                self.bot.send_message(t_target_chat, "✅ *Texnik mutaxassis bilan suhbat yakunlandi.*\n\nAgar yana savollaringiz bo'lsa, bemalol murojaat qilishingiz mumkin!", reply_to_message_id=t_target_msg)
                self.bot.send_message(chat_id, f"✅ *Murojaat muvaffaqiyatli yakunlandi.* (Mijoz ID: `{t_uid}` bilan suhbat tugatildi).")
                return

            # 2. Texnik /javob <ID> <matn> yoki <ID> <matn> deb yozgan bo'lsa
            cmd_match = re.match(r"^(?:/javob\s+|javob\s+)?(\d{8,12})\s+(.+)$", raw_admin_text, re.DOTALL | re.IGNORECASE)
            if cmd_match:
                target_user_id = cmd_match.group(1)
                tech_text = cmd_match.group(2).strip()
                ticket = ticket_service.find_ticket_by_user_id(target_user_id)
                target_chat_id = ticket["chat_id"] if ticket else target_user_id
                target_msg_id = ticket.get("message_id") if ticket else None
                client_name = ticket.get("first_name", target_user_id) if ticket else target_user_id

                if tech_text.lower() in ["-", "/yakun", "yakun", "/tugatish", "tugatish", "/yopish", "yopish", "/tamom", "tamom", "/done"]:
                    t_tech_name = from_user.get("first_name", "Texnik")
                    t_tech_uname = from_user.get("username", "")
                    if ticket:
                        self.mark_ticket_finished(ticket, t_tech_name, t_tech_uname, status_text="Tugatilgan (Suhbat yakunlandi)")
                    ticket_service.close_ticket(target_user_id)
                    cs = session_mgr.get_session(target_user_id)
                    if cs and cs.state == "ADMIN_BOGLANISH":
                        cs.state = "NORMAL"
                        session_mgr.save_sessions()
                    self.bot.delete_message(chat_id, message_id)
                    self.bot.send_message(target_chat_id, "✅ *Texnik mutaxassis bilan suhbat yakunlandi.*\n\nAgar yangi savollaringiz bo'lsa, bemalol murojaat qilishingiz mumkin!", reply_to_message_id=target_msg_id)
                    self.bot.send_message(chat_id, f"✅ *Murojaat muvaffaqiyatli yakunlandi.* (Mijoz ID: `{target_user_id}` bilan suhbat tugatildi).")
                    return

                resp = f"👨‍💻 *Texnik mutaxassis javobi:*\n\n{tech_text}"
                res = self.bot.send_message(target_chat_id, resp, reply_to_message_id=target_msg_id)
                if res.get("ok"):
                    ticket = ticket_service.add_tech_response(target_user_id, tech_text)
                    if ticket:
                        card_kb = ticket_service.get_keyboard(ticket)
                        for am in ticket.get("admin_messages", []):
                            c_text = ticket_service.format_card(ticket, max_len=1000 if am.get("is_photo") else 4000)
                            self.bot.edit_ticket_card(am["chat_id"], am["message_id"], c_text, is_photo=am.get("is_photo"), reply_markup=card_kb)
                    self.bot.delete_message(chat_id, message_id)
                else:
                    self.bot.send_message(chat_id, f"❌ Xatolik: Xabar mijozga bormadi ({res.get('error')}).", reply_to_message_id=reply_to_id)
                return

            cache = load_media_cache()
            fwd_chat = message.get("forward_from_chat")
            fwd_msg_id = message.get("forward_from_message_id")

            # Agar kanaldan uzatilgan (forward qilingan) bo'lsa
            if fwd_chat and fwd_msg_id:
                channel_id = fwd_chat.get("id")
                channel_title = fwd_chat.get("title", "Telegram Kanal")
                cache["channel_id"] = channel_id

                if "video" in message or "animation" in message:
                    media_obj = message.get("video") or message.get("animation")
                    cache["oylik_video_msg_id"] = fwd_msg_id
                    cache["oylik_video_file_id"] = media_obj.get("file_id")
                    save_media_cache(cache)
                    self.bot.send_message(
                        chat_id, 
                        f"✅ *Oylik to'lov video qo'llanmasi qabul qilindi!*\n\n"
                        f"📢 Kanal: *{channel_title}*\n"
                        f"🔢 Post ID: *#{fwd_msg_id}*\n\n"
                        f"Endi mijozlarga ushbu video aynan ushbu kanaldan uzatish (forward) qilib yuboriladi.",
                        reply_to_message_id=reply_to_id
                    )
                    return
                else:
                    cache["oylik_rekvizit_msg_id"] = fwd_msg_id
                    if "photo" in message:
                        photo_arr = message.get("photo", [])
                        if photo_arr:
                            cache["oylik_photo_file_id"] = photo_arr[-1]["file_id"]
                    save_media_cache(cache)
                    self.bot.send_message(
                        chat_id, 
                        f"✅ *Oylik to'lov rekviziti qabul qilindi!*\n\n"
                        f"📢 Kanal: *{channel_title}*\n"
                        f"🔢 Post ID: *#{fwd_msg_id}*\n\n"
                        f"Endi mijozlarga ushbu rekvizit aynan ushbu kanaldan uzatish (forward) qilib yuboriladi.",
                        reply_to_message_id=reply_to_id
                    )
                    return

            # Oddiy yuborilgan video yoki rasm bo'lsa (faqat maxsus buyruq yoki izoh bilan kiritilganda)
            caption_lower = (message.get("caption") or "").lower()
            text_lower = (message.get("text") or "").lower()
            is_rekvizit_cmd = any(k in caption_lower or k in text_lower for k in ["/set_rekvizit", "/rekvizit", "oylik rekvizit", "oylik_rekvizit", "shablon"])

            if is_rekvizit_cmd:
                if "video" in message or "animation" in message:
                    media_obj = message.get("video") or message.get("animation")
                    file_id = media_obj.get("file_id")
                    caption = message.get("caption", "").strip() or config.VIDEO_OYLIK_CAPTION
                    cache["oylik_video_file_id"] = file_id
                    cache["oylik_video_caption"] = caption
                    save_media_cache(cache)
                    self.bot.send_message(chat_id, "✅ *Oylik to'lov video qo'llanmasi qabul qilindi va bazaga saqlandi!*\nEndi mijozlar oylik to'lov haqida yozganda aynan ushbu video yuboriladi.", reply_to_message_id=reply_to_id)
                    return
                if "photo" in message:
                    photo_arr = message.get("photo", [])
                    if photo_arr:
                        file_id = photo_arr[-1]["file_id"]
                        caption = message.get("caption", "").strip() or config.REKVIZIT_OYLIK
                        cache["oylik_photo_file_id"] = file_id
                        cache["oylik_photo_caption"] = caption
                        save_media_cache(cache)
                        self.bot.send_message(chat_id, "✅ *Oylik to'lov rekvizit rasmi qabul qilindi va bazaga saqlandi!*\nEndi mijozlarga aynan ushbu rasm va rekvizit yuboriladi.", reply_to_message_id=reply_to_id)
                        return

        # 0.99. MIJOZ VA TEXNIK O'RTASIDAGI JONLI KO'PRIK (BRIDGE) REJIMI:
        # Agar mijoz texnikka bog'langan bo'lsa (ADMIN_BOGLANISH yoki faol tiket mavjud bo'lsa),
        # bot sun'iy intellekt, rasm klassifikatori, OCR yoki boshqa tahlillarni butunlay to'xtatadi.
        # Mijoz nima yuborsa (matn, rasm, ovozli xabar, video, dumaloq video, hujjat, stiker)
        # o'zgarishsiz to'g'ridan-to'g'ri texniklar muhokama (Fikr bildirish) guruhiga yetkaziladi.
        session = session_mgr.get_session(user_id, chat_id=chat_id, first_name=first_name, username=username)
        self.bot.set_active_session(session)
        ticket = ticket_service.find_ticket_by_user_id(user_id)
        is_connected_to_tech = bool((session and session.state == "ADMIN_BOGLANISH") or ticket)

        if is_connected_to_tech:
            raw_text = (message.get("text") or message.get("caption") or "").strip()
            first_word = raw_text.split()[0].lower() if raw_text else ""

            # 1. Agar mijoz suhbatni to'xtatib yangitdan boshlamoqchi bo'lsa (/salombot):
            if self.is_forget_or_reset(raw_text, text=raw_text):
                self.execute_full_reset(user_id, chat_id, first_name, reply_to_id=reply_to_id)
                return

            disc_id = ticket.get("group_discussion_id") if ticket else None
            is_claimed = bool(ticket and ticket.get("claimed_by"))
            claimed_cid = ticket.get("claimed_chat_id") if (ticket and ticket.get("claimed_in") == "chat") else None

            # 2. Rasm yuborilganda (Hech qanday OCR/tahlilsiz to'g'ridan-to'g'ri texnikka):
            if "photo" in message:
                photo_arr = message.get("photo", [])
                if photo_arr:
                    photo_file_id = photo_arr[-1]["file_id"]
                    desc = f"Rasm: {raw_text}" if raw_text else "Rasm"
                    ticket = ticket_service.add_client_message(user_id, desc, media_type="photo", file_id=photo_file_id, chat_id=chat_id, message_id=message_id)
                    disc_id = ticket.get("group_discussion_id") if ticket else None
                    cap = f"📷 *Mijoz ({first_name}, ID: `{user_id}`):*\n{raw_text}".strip() if raw_text else f"📷 *Mijoz ({first_name}, ID: `{user_id}`)*"
                    if claimed_cid:
                        self.bot.send_photo(claimed_cid, photo_file_id, caption=cap)
                    elif config.DISCUSSION_GROUP_ID and photo_file_id:
                        self.bot.send_photo(
                            config.DISCUSSION_GROUP_ID,
                            photo_file_id,
                            caption=cap,
                            reply_to_message_id=disc_id
                        )
                    if is_claimed:
                        self.bot.send_message(chat_id, "👨‍💻 *Xabaringiz texnik mutaxassisimizga yetkazildi.*", reply_to_message_id=reply_to_id)
                return

            # 3. Ovozli xabar (Voice / Audio) yuborilganda:
            if "voice" in message or "audio" in message:
                voice_id = (message.get("voice") or message.get("audio", {})).get("file_id")
                ticket = ticket_service.add_client_message(user_id, "Ovozli xabar", media_type="voice", file_id=voice_id, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                cap = f"🎤 *Mijoz ({first_name}, ID: `{user_id}`)*" + (f"\n{raw_text}" if raw_text else "")
                if claimed_cid and voice_id:
                    self.bot.api_request("sendVoice", {"chat_id": claimed_cid, "voice": voice_id, "caption": cap})
                elif config.DISCUSSION_GROUP_ID and voice_id:
                    payload = {
                        "chat_id": config.DISCUSSION_GROUP_ID,
                        "voice": voice_id,
                        "caption": cap
                    }
                    if disc_id:
                        payload["reply_to_message_id"] = disc_id
                    res = self.bot.api_request("sendVoice", payload)
                    if not res.get("ok") and disc_id:
                        payload.pop("reply_to_message_id", None)
                        self.bot.api_request("sendVoice", payload)
                if is_claimed:
                    self.bot.send_message(chat_id, "👨‍💻 *Xabaringiz texnik mutaxassisimizga yetkazildi.*", reply_to_message_id=reply_to_id)
                return

            # 4. Dumaloq video (Video note) yuborilganda:
            if "video_note" in message:
                vnote_id = message["video_note"]["file_id"]
                ticket = ticket_service.add_client_message(user_id, "Dumaloq video xabar", media_type="video", file_id=vnote_id, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                if claimed_cid and vnote_id:
                    self.bot.api_request("sendVideoNote", {"chat_id": claimed_cid, "video_note": vnote_id})
                elif config.DISCUSSION_GROUP_ID and vnote_id:
                    payload = {
                        "chat_id": config.DISCUSSION_GROUP_ID,
                        "video_note": vnote_id
                    }
                    if disc_id:
                        payload["reply_to_message_id"] = disc_id
                    res = self.bot.api_request("sendVideoNote", payload)
                    if not res.get("ok") and disc_id:
                        payload.pop("reply_to_message_id", None)
                        self.bot.api_request("sendVideoNote", payload)
                if is_claimed:
                    self.bot.send_message(chat_id, "👨‍💻 *Xabaringiz texnik mutaxassisimizga yetkazildi.*", reply_to_message_id=reply_to_id)
                return

            # 5. Video yoki animatsiya (GIF) yuborilganda:
            if "video" in message or "animation" in message:
                vid_id = (message.get("video") or message.get("animation", {})).get("file_id")
                desc = f"Video: {raw_text}" if raw_text else "Video"
                ticket = ticket_service.add_client_message(user_id, desc, media_type="video", file_id=vid_id, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                cap = f"📹 *Mijoz ({first_name}, ID: `{user_id}`):*\n{raw_text}".strip() if raw_text else f"📹 *Mijoz ({first_name}, ID: `{user_id}`)*"
                if claimed_cid and vid_id:
                    self.bot.send_video(claimed_cid, vid_id, caption=cap)
                elif config.DISCUSSION_GROUP_ID and vid_id:
                    self.bot.send_video(
                        config.DISCUSSION_GROUP_ID,
                        vid_id,
                        caption=cap,
                        reply_to_message_id=disc_id
                    )
                if is_claimed:
                    self.bot.send_message(chat_id, "👨‍💻 *Xabaringiz texnik mutaxassisimizga yetkazildi.*", reply_to_message_id=reply_to_id)
                return

            # 6. Hujjat / Fayl (PDF, ZIP, rasm fayl va boshqalar) yuborilganda:
            if "document" in message:
                doc = message["document"]
                doc_id = doc.get("file_id")
                doc_name = doc.get("file_name", "Fayl")
                desc = f"Fayl: {doc_name} ({raw_text})" if raw_text else f"Fayl: {doc_name}"
                ticket = ticket_service.add_client_message(user_id, desc, media_type="document", file_id=doc_id, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                cap = f"📁 *Mijoz ({first_name}, ID: `{user_id}`):* {doc_name}" + (f"\n{raw_text}" if raw_text else "")
                if claimed_cid and doc_id:
                    self.bot.send_document(claimed_cid, doc_id, caption=cap)
                elif config.DISCUSSION_GROUP_ID and doc_id:
                    self.bot.send_document(
                        config.DISCUSSION_GROUP_ID,
                        doc_id,
                        caption=cap,
                        reply_to_message_id=disc_id
                    )
                if is_claimed:
                    self.bot.send_message(chat_id, "👨‍💻 *Xabaringiz texnik mutaxassisimizga yetkazildi.*", reply_to_message_id=reply_to_id)
                return

            # 7. Stiker yuborilganda:
            if "sticker" in message:
                stk_id = message["sticker"]["file_id"]
                disc_id = ticket.get("group_discussion_id") if ticket else None
                if claimed_cid and stk_id:
                    self.bot.api_request("sendSticker", {"chat_id": claimed_cid, "sticker": stk_id})
                elif config.DISCUSSION_GROUP_ID and stk_id:
                    payload = {
                        "chat_id": config.DISCUSSION_GROUP_ID,
                        "sticker": stk_id
                    }
                    if disc_id:
                        payload["reply_to_message_id"] = disc_id
                    res = self.bot.api_request("sendSticker", payload)
                    if not res.get("ok") and disc_id:
                        payload.pop("reply_to_message_id", None)
                        self.bot.api_request("sendSticker", payload)
                return

            # 8. Matnli xabar yuborilganda:
            if raw_text:
                ticket = ticket_service.add_client_message(user_id, raw_text, media_type=None, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                client_fwd = f"💬 *Mijoz ({first_name}, ID: `{user_id}`):*\n\n{raw_text}"
                if claimed_cid:
                    try:
                        self.bot.send_message(claimed_cid, client_fwd)
                    except Exception as chat_err:
                        print(f"[BRIDGE_CHAT_TEXT] Xatolik: {chat_err}")
                elif config.DISCUSSION_GROUP_ID:
                    try:
                        self.bot.send_message(
                            config.DISCUSSION_GROUP_ID,
                            client_fwd,
                            reply_to_message_id=disc_id
                        )
                    except Exception as disc_err:
                        print(f"[BRIDGE_TEXT] Xatolik: {disc_err}")
                if is_claimed:
                    self.bot.send_message(chat_id, "👨‍💻 *Xabaringiz texnik mutaxassisimizga yetkazildi.*", reply_to_message_id=reply_to_id)
                return


        # Hujjat (Excel/CSV yoki PDF/Rasm kvitansiya) tashlangan bo'lsa
        if "document" in message:
            doc = message["document"]
            file_name = doc.get("file_name", "").lower()
            file_mime = (doc.get("mime_type") or "").lower()

            # 1. Admin tomonidan Excel/CSV baza yangilanishi
            if file_name.endswith(".xlsx") or file_name.endswith(".csv"):
                temp_path = os.path.join(config.DATA_DIR, f"temp_{int(time.time())}_{file_name}")
                if self.bot.download_file(doc["file_id"], temp_path):
                    count = excel_service.update_excel_file(temp_path)
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                    resp = (
                        f"📊 *Excel oylik abonent hisob-kitob jadvali muvaffaqiyatli yangilandi!*\n\n"
                        f"📁 Fayl nomi: `{file_name}`\n"
                        f"👥 Bazadagi jami tashkilotlar soni: *{count} ta*"
                    )
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                    return
                else:
                    self.bot.send_message(chat_id, "❌ Faylni yuklab olishda xatolik yuz berdi.", reply_to_message_id=reply_to_id)
                    return

            # 2. PDF yoki hujjat ko'rinishidagi rasm / kvitansiya
            is_pdf_or_image = (
                file_name.endswith(".pdf") or
                any(file_name.endswith(ext) for ext in [".jpg", ".jpeg", ".png", ".webp", ".bmp"]) or
                ("pdf" in file_mime) or ("image" in file_mime)
            )

            if is_pdf_or_image:
                session = session_mgr.get_session(user_id, chat_id=chat_id, first_name=first_name, username=username)
                doc_file_id = doc["file_id"]
                ext = ".pdf" if (file_name.endswith(".pdf") or "pdf" in file_mime) else ".jpg"
                temp_doc_path = os.path.join(config.DATA_DIR, f"doc_{int(time.time())}_{user_id}{ext}")
                is_down = self.bot.download_file(doc_file_id, temp_doc_path)

                if is_down:
                    receipt_check = {"is_receipt": False}
                    try:
                        receipt_check = receipt_service.process_file(temp_doc_path, session=session)
                    except Exception as err:
                        print(f"[RECEIPT_DOC] Tahlilda xatolik: {err}")

                    if receipt_check.get("is_transfer_screen"):
                        self.send_download_receipt_guide(chat_id, reply_to_id=reply_to_id, is_invalid_screen=True)
                        if os.path.exists(temp_doc_path):
                            try:
                                os.remove(temp_doc_path)
                            except Exception:
                                pass
                        return

                    if receipt_check.get("is_foreign_receipt"):
                        f_info = receipt_check.get("foreign_info", {})
                        rec_name = f_info.get("receiver", "Boshqa tashkilot")
                        amt = f_info.get("amount", "Ko'rsatilmagan")
                        foreign_msg = (
                            f"⚠️ *Diqqat: Ushbu to'lov «Mars Elektron Texnika»ga ham, «Yangi Texnologiyalar» DUK ga ham tegishli emasdek ko'rinmoqda.*\n\n"
                            f"📌 *Kvitansiyadagi qabul qiluvchi:* {rec_name}\n"
                            f"💵 *Summa:* {amt}\n\n"
                            f"🏢 *«Mars Elektron Texnika» (Oylik to'lov):* `20208000800208044003`\n"
                            f"📟 *«Yangi Texnologiyalar» DUK (Yillik to'lov):* `20210000100431200010`\n\n"
                            f"Iltimos, to'lov rekvizitlarini tekshiring yoki adminga murojaat qiling."
                        )
                        self.bot.send_message(chat_id, foreign_msg, reply_to_message_id=reply_to_id)
                        if os.path.exists(temp_doc_path):
                            try:
                                os.remove(temp_doc_path)
                            except Exception:
                                pass
                        return

                    if receipt_check.get("is_receipt"):
                        # To'lov kvitansiyasi aniqlandi
                        org_info = receipt_check.get("org_info")

                        # 1. Agar kvitansiyadan tashkilot topilgan bo'lsa va Excelda mavjud bo'lsa:
                        if org_info and org_info.get("found"):
                            org_name = org_info["org_name"]
                            inn = org_info["inn"]
                            id_type = org_info.get("id_type", "STIR / INN")
                            balans_str = org_info["balance_str"]
                            uname_str = f"@{username}" if username else "Mavjud emas"

                            # Texnik va adminlarga kvitansiyani jo'natish
                            target_ids = list(set([config.TECHNICIAN_TELEGRAM_ID] + config.ADMIN_TELEGRAM_IDS))
                            tech_caption = (
                                f"🧾 *Yangi to'lov kvitansiyasi (Fayl/PDF) keldi:*\n\n"
                                f"🏢 Tashkilot: *{org_name}*\n"
                                f"📑 {id_type}: `{inn}`\n"
                                f"💳 Oylik abonent balansi: {balans_str}\n"
                                f"👤 Yuboruvchi: {first_name} ({uname_str})\n"
                                f"🆔 ID: `{user_id}`"
                            )
                            admin_messages = []
                            for adm_id in target_ids:
                                try:
                                    res_alert = self.bot.send_document(adm_id, doc_file_id, caption=tech_caption)
                                    if res_alert.get("ok"):
                                        alert_mid = res_alert["result"]["message_id"]
                                        admin_messages.append({"chat_id": adm_id, "message_id": alert_mid, "is_photo": False})
                                except Exception as e_alert:
                                    print(f"[KVITANSIYA_DOC_ALERT] Alert yuborishda xatolik: {e_alert}")

                            ticket = ticket_service.register_ticket(
                                tech_msg_id=admin_messages[0]["message_id"] if admin_messages else None,
                                client_data={
                                    "user_id": user_id,
                                    "chat_id": chat_id,
                                    "message_id": message_id,
                                    "first_name": first_name,
                                    "org_name": org_name,
                                    "inn": inn,
                                    "type": "kvitansiya",
                                    "is_receipt": True
                                },
                                base_card=tech_caption,
                                admin_messages=admin_messages
                            )

                            # Texniklar kanaliga (@mars_tex_xizmat) ham yuborish
                            try:
                                card_kb = ticket_service.get_channel_keyboard(ticket)
                                card_text = ticket_service.format_channel_card(ticket)
                                chan_id = config.TECHNICIAN_CHANNEL_ID
                                c_res = self.bot.send_document(chan_id, doc_file_id, caption=card_text, reply_markup=card_kb)
                                if not c_res.get("ok"):
                                    c_res = self.bot.send_message(chan_id, card_text, reply_markup=card_kb)
                                if c_res.get("ok"):
                                    c_mid = c_res["result"]["message_id"]
                                    ticket["channel_message_id"] = c_mid
                                    ticket["is_photo"] = False
                                    ticket_service.tickets[str(c_mid)] = ticket
                                    ticket_service.save_tickets()
                            except Exception as chan_e:
                                print(f"[KVITANSIYA_DOC_CHANNEL] Xatolik: {chan_e}")

                            # Mijozga qisqa va aniq javob
                            client_resp = "🧾 *To'lov kvitansiyangiz mas'ul texnik mutaxassisimizga yetkazildi. Iltimos, kutib turing!*"
                            session.state = "ADMIN_BOGLANISH"
                            session.inn = inn
                            session.org_name = org_name
                            session.pending_receipt = None
                            session_mgr.save_sessions()
                            self.bot.send_message(chat_id, client_resp, reply_to_message_id=reply_to_id)
                        else:
                            # 2. Tashkilot ma'lumotlari kvitansiyaning «To'lov maqsadi» yoki «Yuboruvchi» bo'limidan topilmadi yoki Excelda yo'q
                            session.pending_receipt = {
                                "file_id": doc_file_id,
                                "is_doc": True,
                                "file_name": file_name,
                                "message_id": message_id
                            }
                            session.state = "AWAITING_RECEIPT_INN"
                            session_mgr.save_sessions()
                            client_resp = (
                                "🧾 *To'lov kvitansiyangiz qabul qilindi.*\n\n"
                                "⚠️ Kvitansiyadagi «To'lov maqsadi» yoki «Yuboruvchi» bo'limidan tashkilotingiz ma'lumotlarini topa olmadim.\n\n"
                                "Iltimos, to'lovni hisobga olishimiz uchun tashkilotingizning 9 xonali *STIR (INN)* yoki 14 xonali *JSHSHIR* raqamini yuboring."
                            )
                            self.bot.send_message(chat_id, client_resp, reply_to_message_id=reply_to_id)

                        if os.path.exists(temp_doc_path):
                            try:
                                os.remove(temp_doc_path)
                            except Exception:
                                pass
                        return
                    else:
                        # Kvitansiya bo'lmasa, agar rasm fayl bo'lsa, kassa apparati nosozligi deb tekshiramiz
                        if not file_name.endswith(".pdf"):
                            try:
                                from image_analyzer import analyze_pos_image
                                analysis = analyze_pos_image(temp_doc_path)
                                if analysis.get("status") == "VALID_POS":
                                    session.last_photo_file_id = doc_file_id
                                    session.last_photo_caption = message.get("caption", "")
                                    session.last_photo_text = analysis.get("text", "")
                                    session.last_msg_id = message_id
                                    session_mgr.save_sessions()
                                    if os.path.exists(temp_doc_path):
                                        os.remove(temp_doc_path)
                                    # Quyida has_new_photo logikasiga o'tadi
                            except Exception:
                                pass

                    if os.path.exists(temp_doc_path):
                        try:
                            os.remove(temp_doc_path)
                        except Exception:
                            pass

                if session and session.state == "ADMIN_BOGLANISH":
                    doc_id = doc.get("file_id")
                    doc_name = doc.get("file_name", "Fayl")
                    cap = message.get("caption", "").strip()
                    desc = f"Fayl: {doc_name} ({cap})" if cap else f"Fayl: {doc_name}"
                    ticket = ticket_service.add_client_message(user_id, desc, media_type="document", file_id=doc_id, chat_id=chat_id, message_id=message_id)
                    disc_id = ticket.get("group_discussion_id") if ticket else None
                    if disc_id and config.DISCUSSION_GROUP_ID and doc_id:
                        try:
                            self.bot.send_document(
                                config.DISCUSSION_GROUP_ID,
                                doc_id,
                                caption=f"📁 *Mijoz ({first_name}) dan fayl:* {doc_name}\n{cap}".strip(),
                                reply_to_message_id=disc_id
                            )
                        except Exception as e:
                            print(f"[DISC_DOC] Xatolik: {e}")
                    if not ticket or not ticket.get("claimed_by"):
                        resp = (
                            "👨‍💻 *Faylingiz mas'ul texnik mutaxassislar guruhiga yetkazildi.*\n\n"
                            "Iltimos, mutaxassisimiz javobini kutib turing!"
                        )
                        self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                    return

                self.bot.send_message(chat_id, "⚠️ Iltimos, to'lov kvitansiyasini (rasm/PDF) yoki kassa apparati nosozlik rasmini yuboring.", reply_to_message_id=reply_to_id)
                return

        # Ovozli xabar (Voice / Audio) yuborilgan bo'lsa
        if "voice" in message or "audio" in message:
            session = session_mgr.get_session(user_id, chat_id=chat_id, first_name=first_name, username=username)
            if session and session.state == "ADMIN_BOGLANISH":
                voice_id = (message.get("voice") or message.get("audio", {})).get("file_id")
                ticket = ticket_service.add_client_message(user_id, "Ovozli xabar", media_type="voice", file_id=voice_id, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                if disc_id and config.DISCUSSION_GROUP_ID and voice_id:
                    try:
                        self.bot.api_request("sendVoice", {
                            "chat_id": config.DISCUSSION_GROUP_ID,
                            "voice": voice_id,
                            "caption": f"🎤 *Mijoz ({first_name}) dan ovozli xabar*",
                            "reply_to_message_id": disc_id
                        })
                    except Exception as e:
                        print(f"[DISC_VOICE] Xatolik: {e}")
                if not ticket or not ticket.get("claimed_by"):
                    resp = (
                        "👨‍💻 *Ovozli xabaringiz mas'ul texnik mutaxassislar guruhiga yetkazildi.*\n\n"
                        "Iltimos, mutaxassisimiz javobini kutib turing!"
                    )
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            else:
                resp = (
                    "🎤 *Kechirasiz, men ovozli xabarlarni tinglay olmayman.*\n\n"
                    "Iltimos, murojaatingizni *yozma ravishda* yozing yoki apparatingiz chiqargan xatolikni *rasmga olgan holda* yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        # Dumaloq video (Video note) yuborilgan bo'lsa
        if "video_note" in message:
            session = session_mgr.get_session(user_id, chat_id=chat_id, first_name=first_name, username=username)
            if session and session.state == "ADMIN_BOGLANISH":
                vnote_id = message["video_note"]["file_id"]
                ticket = ticket_service.add_client_message(user_id, "Dumaloq video xabar", media_type="video", file_id=vnote_id, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                if disc_id and config.DISCUSSION_GROUP_ID and vnote_id:
                    try:
                        self.bot.api_request("sendVideoNote", {
                            "chat_id": config.DISCUSSION_GROUP_ID,
                            "video_note": vnote_id,
                            "reply_to_message_id": disc_id
                        })
                    except Exception as e:
                        print(f"[DISC_VNOTE] Xatolik: {e}")
                if not ticket or not ticket.get("claimed_by"):
                    resp = (
                        "👨‍💻 *Video xabaringiz mas'ul texnik mutaxassislar guruhiga yetkazildi.*\n\n"
                        "Iltimos, mutaxassisimiz javobini kutib turing!"
                    )
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            else:
                resp = (
                    "⭕ *Kechirasiz, men dumaloq video xabarlarni ko'ra olmayman.*\n\n"
                    "Iltimos, murojaatingizni *yozma ravishda* yozing yoki apparatingiz chiqargan xatolikni *rasmga olgan holda* yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        # Video yoki animatsiya yuborilgan bo'lsa
        if "video" in message or "animation" in message:
            session = session_mgr.get_session(user_id, chat_id=chat_id, first_name=first_name, username=username)
            if session and session.state == "ADMIN_BOGLANISH":
                vid_cap = message.get("caption", "").strip()
                desc = f"Video: {vid_cap}" if vid_cap else "Video"
                vid_id = message.get("video", {}).get("file_id") or message.get("animation", {}).get("file_id")
                ticket = ticket_service.add_client_message(user_id, desc, media_type="video", file_id=vid_id, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                if disc_id and config.DISCUSSION_GROUP_ID and vid_id:
                    try:
                        self.bot.send_video(
                            config.DISCUSSION_GROUP_ID,
                            vid_id,
                            caption=f"📹 *Mijoz ({first_name}) dan video:*\n{vid_cap}".strip(),
                            reply_to_message_id=disc_id
                        )
                    except Exception as e:
                        print(f"[DISC_VIDEO] Xatolik: {e}")
                if not ticket or not ticket.get("claimed_by"):
                    resp = (
                        "👨‍💻 *Video xabaringiz mas'ul texnik mutaxassislar guruhiga yetkazildi.*\n\n"
                        "Iltimos, mutaxassisimiz javobini kutib turing!"
                    )
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            else:
                resp = (
                    "📹 *Kechirasiz, men videolarni ko'ra olmayman.*\n\n"
                    "Iltimos, murojaatingizni *yozma ravishda* yozing yoki apparatingiz chiqargan xatolikni *rasmga olgan holda* yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        # Stiker yuborilgan bo'lsa
        if "sticker" in message:
            session = session_mgr.get_session(user_id, chat_id=chat_id, first_name=first_name, username=username)
            if not session or session.state != "ADMIN_BOGLANISH":
                resp = "😊 Iltimos, murojaatingizni yozma ravishda yozing yoki apparatingizdagi nosozlik rasmini yuboring."
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        # Joylashuv (lokatsiya) yuborilgan bo'lsa
        if "location" in message:
            resp = (
                f"📍 Joylashuv qabul qilindi.\n\n"
                f"Bizning rasmiy ofisimiz manzili:\n"
                f"🏢 **Qashqadaryo viloyati, Shahrisabz shahar, Sheroziy ko'chasi 1-uy**.\n\n"
                f"Kassa apparatingizni tekshirish uchun esa tashkilotingizning 9 xonali STIR (INN) raqamini yuboring."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # Kontakt (telefon raqam) yuborilgan bo'lsa
        if "contact" in message:
            resp = (
                f"📞 Kontakt ma'lumotingiz qabul qilindi.\n\n"
                f"Kassa apparatingiz bo'yicha yordam berishimiz uchun tashkilotingizning 9 xonali STIR (INN) raqamini yoki apparat ekranidagi xatolik rasmini yuboring."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 8 soatlik sessiyani olish
        session = session_mgr.get_session(user_id, chat_id=chat_id, first_name=first_name, username=username)
        self.bot.set_active_session(session)

        # Agar mijoz rasm yuborgan bo'lsa (Kvitansiya yoki Kassa xatoligi ekrani)
        has_new_photo = False
        if "photo" in message:
            photo_arr = message.get("photo", [])
            if photo_arr:
                file_id = photo_arr[-1]["file_id"]
                # Rasm tahlili jarayonida foydalanuvchiga bot ishlayotganini ko'rsatish (typing indikatori)
                self.bot.api_request("sendChatAction", {"chat_id": chat_id, "action": "typing"})

                # Rasmni yuklab olamiz
                temp_img_path = os.path.join(config.DATA_DIR, f"check_{int(time.time())}_{user_id}.jpg")
                is_downloaded = self.bot.download_file(file_id, temp_img_path)

                if is_downloaded:
                    if session and getattr(session, "state", "NORMAL") == "AWAITING_NETWORK_PHOTO":
                        session.state = "NORMAL"
                        session_mgr.save_sessions()
                        caption_txt = message.get("caption") or "Internet/tarmoq muammosi (ekran rasmi ilova qilindi)"
                        self.notify_technician(
                            chat_id, message_id, session, first_name, username, user_id,
                            caption_txt, is_ikpu=False
                        )
                        try:
                            if os.path.exists(temp_img_path):
                                os.remove(temp_img_path)
                        except Exception:
                            pass
                        return

                    # Rasm qaysi toifaga tegishli ekanligini (KVITANSIYA, KASSA_APARAT yoki BOSHQA) aniqlaymiz
                    from image_analyzer import classify_image_type
                    img_classification = classify_image_type(temp_img_path)
                    img_category = img_classification.get("category", "BOSHQA")

                    # 1. BOSHQA (Kassa apparati ham, to'lov kvitansiyasi ham emas - odam, tabiat, mashina, skrinshot va h.k.)
                    if img_category == "BOSHQA":
                        raw_text = receipt_service.extract_text_from_file(temp_img_path)
                        if receipt_service.is_transfer_screenshot(raw_text):
                            self.send_download_receipt_guide(chat_id, reply_to_id=reply_to_id, is_invalid_screen=True)
                            if os.path.exists(temp_img_path):
                                try:
                                    os.remove(temp_img_path)
                                except Exception:
                                    pass
                            return

                        resp = (
                            "⚠️ *Iltimos, kassa apparati nosozligi aks etgan ekranni yoki to'lov kvitansiyasini yuboring.*\n\n"
                            "Siz yuborgan rasm kassa apparatiga ham, to'lov chekiga ham o'xshamaydi."
                        )
                        self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                        if os.path.exists(temp_img_path):
                            try:
                                os.remove(temp_img_path)
                            except Exception:
                                pass
                        return

                    # 2. KVITANSIYA bo'lsa (Click, Payme, bank kvitansiyasi, bankomat cheki)
                    if img_category == "KVITANSIYA":
                        try:
                            receipt_check = receipt_service.process_file(temp_img_path, session=session)
                        except Exception as r_err:
                            print(f"[RECEIPT_PHOTO] Tahlilda xatolik: {r_err}")
                            receipt_check = {"is_receipt": False}

                        # A) Agar mobil ilova o'tkazma ekrani / to'lov tafsilotlari skrinshoti bo'lsa:
                        if receipt_check.get("is_transfer_screen"):
                            self.send_download_receipt_guide(chat_id, reply_to_id=reply_to_id, is_invalid_screen=True)
                            if os.path.exists(temp_img_path):
                                try:
                                    os.remove(temp_img_path)
                                except Exception:
                                    pass
                            return

                        # B) Agar begona tashkilotga to'langan bo'lsa:
                        if receipt_check.get("is_foreign_receipt"):
                            f_info = receipt_check.get("foreign_info", {})
                            rec_name = f_info.get("receiver", "Boshqa tashkilot")
                            amt = f_info.get("amount", "Ko'rsatilmagan")
                            foreign_msg = (
                                f"⚠️ *Diqqat: Ushbu to'lov «Mars Elektron Texnika»ga ham, «Yangi Texnologiyalar» DUK ga ham tegishli emasdek ko'rinmoqda.*\n\n"
                                f"📌 *Kvitansiyadagi qabul qiluvchi:* {rec_name}\n"
                                f"💵 *Summa:* {amt}\n\n"
                                f"🏢 *«Mars Elektron Texnika» (Oylik to'lov):* `20208000800208044003`\n"
                                f"📟 *«Yangi Texnologiyalar» DUK (Yillik to'lov):* `20210000100431200010`\n\n"
                                f"Iltimos, to'lov rekvizitlarini tekshiring yoki adminga murojaat qiling."
                            )
                            self.bot.send_message(chat_id, foreign_msg, reply_to_message_id=reply_to_id)
                            if os.path.exists(temp_img_path):
                                try:
                                    os.remove(temp_img_path)
                                except Exception:
                                    pass
                            return

                        # C) Haqiqiy to'lov kvitansiyasi (yoki bankomat cheki) ekanligi tasdiqlansa:
                        if receipt_check.get("is_receipt"):
                            # Rasm to'lov kvitansiyasi ekanligi tasdiqlandi!
                            org_info = receipt_check.get("org_info")

                            # 1. Agar kvitansiyadan tashkilot topilgan bo'lsa va Excelda mavjud bo'lsa:
                            if org_info and org_info.get("found"):
                                org_name = org_info["org_name"]
                                inn = org_info["inn"]
                                id_type = org_info.get("id_type", "STIR / INN")
                                balans_str = org_info["balance_str"]
                                uname_str = f"@{username}" if username else "Mavjud emas"

                                # Texnik va adminlarga kvitansiyani jo'natish
                                target_ids = list(set([config.TECHNICIAN_TELEGRAM_ID] + config.ADMIN_TELEGRAM_IDS))
                                tech_caption = (
                                    f"🧾 *Yangi to'lov kvitansiyasi keldi:*\n\n"
                                    f"🏢 Tashkilot: *{org_name}*\n"
                                    f"📑 {id_type}: `{inn}`\n"
                                    f"💳 Oylik abonent balansi: {balans_str}\n"
                                    f"👤 Yuboruvchi: {first_name} ({uname_str})\n"
                                    f"🆔 ID: `{user_id}`"
                                )
                                admin_messages = []
                                for adm_id in target_ids:
                                    try:
                                        res_alert = self.bot.send_photo(adm_id, file_id, caption=tech_caption)
                                        if res_alert.get("ok"):
                                            alert_mid = res_alert["result"]["message_id"]
                                            admin_messages.append({"chat_id": adm_id, "message_id": alert_mid, "is_photo": True})
                                    except Exception as e_alert:
                                        print(f"[KVITANSIYA_PHOTO_ALERT] Alert yuborishda xatolik: {e_alert}")

                                ticket = ticket_service.register_ticket(
                                    tech_msg_id=admin_messages[0]["message_id"] if admin_messages else None,
                                    client_data={
                                        "user_id": user_id,
                                        "chat_id": chat_id,
                                        "message_id": message_id,
                                        "first_name": first_name,
                                        "org_name": org_name,
                                        "inn": inn,
                                        "type": "kvitansiya"
                                    },
                                    base_card=tech_caption,
                                    admin_messages=admin_messages
                                )

                                # Texniklar kanaliga (@mars_tex_xizmat) yuborish
                                try:
                                    card_kb = ticket_service.get_channel_keyboard(ticket)
                                    card_text = ticket_service.format_channel_card(ticket)
                                    chan_id = config.TECHNICIAN_CHANNEL_ID
                                    c_res = self.bot.send_photo(chan_id, file_id, caption=card_text, reply_markup=card_kb)
                                    if not c_res.get("ok"):
                                        c_res = self.bot.send_message(chan_id, card_text, reply_markup=card_kb)
                                    if c_res.get("ok"):
                                        c_mid = c_res["result"]["message_id"]
                                        ticket["channel_message_id"] = c_mid
                                        ticket["is_photo"] = True
                                        ticket_service.tickets[str(c_mid)] = ticket
                                        ticket_service.save_tickets()
                                except Exception as chan_e:
                                    print(f"[KVITANSIYA_CHANNEL_ALERT] Xatolik: {chan_e}")

                                # Mijozga qisqa va aniq javob
                                client_resp = "🧾 *To'lov kvitansiyangiz mas'ul texnik mutaxassisimizga yetkazildi. Iltimos, kutib turing!*"
                                session.state = "ADMIN_BOGLANISH"
                                session.inn = inn
                                session.org_name = org_name
                                session.pending_receipt = None
                                session_mgr.save_sessions()
                                self.bot.send_message(chat_id, client_resp, reply_to_message_id=reply_to_id)
                            else:
                                # 2. Tashkilot ma'lumotlari kvitansiyaning «To'lov maqsadi» yoki «Yuboruvchi» bo'limidan topilmadi yoki Excelda yo'q
                                session.pending_receipt = {
                                    "file_id": file_id,
                                    "is_doc": False,
                                    "file_name": "photo.jpg",
                                    "message_id": message_id
                                }
                                session.state = "AWAITING_RECEIPT_INN"
                                session_mgr.save_sessions()
                                client_resp = (
                                    "🧾 *To'lov kvitansiyangiz qabul qilindi.*\n\n"
                                    "⚠️ Kvitansiyadagi «To'lov maqsadi» yoki «Yuboruvchi» bo'limidan tashkilotingiz ma'lumotlarini topa olmadim.\n\n"
                                    "Iltimos, to'lovni hisobga olishimiz uchun tashkilotingizning 9 xonali *STIR (INN)* yoki 14 xonali *JSHSHIR* raqamini yuboring."
                                )
                                self.bot.send_message(chat_id, client_resp, reply_to_message_id=reply_to_id)

                            if os.path.exists(temp_img_path):
                                try:
                                    os.remove(temp_img_path)
                                except Exception:
                                    pass
                            return
                        else:
                            # Agar rasm to'lov kvitansiyasi emas (to'lov cheki, rekvizitlar yoki tafsilotlar skrinshoti bo'lsa):
                            self.send_download_receipt_guide(chat_id, reply_to_id=reply_to_id, is_invalid_screen=True)
                            if os.path.exists(temp_img_path):
                                try:
                                    os.remove(temp_img_path)
                                except Exception:
                                    pass
                            return

                    # 3. KASSA_APARAT bo'lsa (Kassa apparati ekrani yoki xatolik oynasi)
                    analysis = img_classification.get("pos_analysis") or {"status": "VALID_POS"}
                    if os.path.exists(temp_img_path):
                        try:
                            os.remove(temp_img_path)
                        except Exception:
                            pass

                    # Aparat ekrani to'liq ko'rinmagan bo'lsa (tepa qismidagi internet va soat ko'rinmagan bo'lsa)
                    if analysis.get("status") == "TOP_BAR_MISSING":
                        resp = "⚠️ Iltimos, aparatning yuqori qismidagi internet va soat ko'rinib turadigan joylarini ham o'z ichiga olgan holda ekranni to'liq rasmga olib tashlang."
                        self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                        return

                    # Kassa apparati va to'liq ekrani tasdiqlandi
                    session.last_photo_file_id = file_id
                    session.last_photo_caption = message.get("caption", "")
                    session.last_photo_text = analysis.get("text", "")
                    session.last_msg_id = message_id
                    has_new_photo = True
                    session_mgr.save_sessions()

        text = message.get("text", "") or message.get("caption", "")
        norm_text = self.normalize_text(text) if text else ""
        if text and session:
            session.add_dialog_message("user", text)
        is_both_clean = (session.oylik_holat == "toza" and session.fm_holat == "toza")

        # 0.5. Sun'iy intellekt (Gemini AI) orqali xabar tahlili (FAQAT sof matnli xabarlar uchun!)
        # Mijoz rasm yuborgan bo'lsa yoki klaviatura tugmasini bosgan bo'lsa, sun'iy intellekt aralashmaydi — botning o'zi tahlil qiladi.
        ai_result = None
        ai_intent = None
        is_slash_cmd = bool(text and text.strip().startswith("/"))
        is_btn_click = self.is_keyboard_button_text(text, norm_text)
        if text and not has_new_photo and not is_slash_cmd and not is_btn_click:
            ai_result = ai_service.analyze_message(text, session=session)
            ai_intent = ai_result.get("intent") if ai_result else None
            if ai_result:
                norm_req = ai_result.get("normalized_request")
                if norm_req:
                    print(f"[AI_RESULT] Niyat: {ai_intent} | Mazmun: {norm_req}")
                else:
                    print(f"[AI_RESULT] Niyat: {ai_intent}")

        # 1. Agar rasm yuborilgan bo'lsa (Botning o'zi tahlil qiladi):
        if has_new_photo:
            # Agar mijoz allaqachon texnikka yetkazilib, javob kutayotgan bo'lsa:
            if session.state == "ADMIN_BOGLANISH":
                caption_text = message.get("caption", "").strip()
                desc = f"Rasm: {caption_text}" if caption_text else "Rasm"
                photo_file_id = getattr(session, "last_photo_file_id", None)
                ticket = ticket_service.add_client_message(user_id, desc, media_type="photo", file_id=photo_file_id, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                if disc_id and config.DISCUSSION_GROUP_ID and photo_file_id:
                    try:
                        self.bot.send_photo(
                            config.DISCUSSION_GROUP_ID,
                            photo_file_id,
                            caption=f"📷 *Mijoz ({first_name}) dan yangi rasm:*\n{caption_text}".strip(),
                            reply_to_message_id=disc_id
                        )
                    except Exception as disc_err:
                        print(f"[DISC_PHOTO] Xatolik: {disc_err}")
                if not ticket or not ticket.get("claimed_by"):
                    resp = (
                        f"👨‍💻 *Yangi rasm qabul qilindi va mas'ul texniklar guruhiga yetkazildi.*\n\n"
                        f"Iltimos, mutaxassisimiz javobini kutib turing!"
                    )
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

            # 0. IKPU xatoligi tekshiruvi:
            photo_ocr = getattr(session, "last_photo_text", "")
            caption_text = message.get("caption", "")
            is_ikpu_photo = self.is_ikpu_error_text(photo_ocr) or self.is_ikpu_error_text(caption_text)

            if is_ikpu_photo:
                session.ikpu_error_active = True
                # Agar mijozga avval video yuborilgan bo'lsa va endi qaytadan rasm yuborayotgan bo'lsa:
                if getattr(session, "ikpu_video_sent", False):
                    # Istisno tariqasida darrov texnik bilan bog'laymiz!
                    self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text="Aparatda IKPU xatoligi (Qayta rasm yuborildi, video foyda bermadi)", is_ikpu_exception=True)
                    return
                else:
                    # Birinchi marta: video qo'llanmani avtomatik yuboramiz!
                    session.ikpu_video_sent = True
                    session_mgr.save_sessions()
                    self.send_ikpu_solution_media(chat_id, reply_to_id=reply_to_id)
                    return

            # 0.1. Soat / vaqt muammosi tekshiruvi (caption yoki OCR, jumladan 36888 / ERROR_RECEIPT_TIME_PAST):
            is_time_past = self.is_time_past_error(photo_ocr) or self.is_time_past_error(caption_text)
            is_clock_photo = is_time_past or (caption_text and self.is_clock_problem_query(self.normalize_text(caption_text), caption_text)) or self.is_clock_problem_query(self.normalize_text(photo_ocr), photo_ocr)
            if is_clock_photo:
                session.clock_video_sent = True
                session_mgr.save_sessions()
                self.send_clock_solution_media(chat_id, reply_to_id=reply_to_id, is_time_past_error=is_time_past)
                return

            # 0.15. Quvvat / yonmayotgani muammosi (caption orqali) -> INN so'ramasdan yo'riqnoma berish:
            if caption_text:
                cap_sem = ai_service.detect_semantic_intent(caption_text, session=session)
                if cap_sem and cap_sem.get("intent") == "POS_POWER_ISSUE":
                    self.execute_ai_action_plan(
                        {"intent": "POS_POWER_ISSUE", "next_action": "HANDLE_POS_POWER_ISSUE"},
                        session, chat_id, message_id, reply_to_id,
                        user_id, first_name, username, caption_text, self.normalize_text(caption_text), message
                    )
                    return

            # 0.2. 406 yoki Day Limit (oflayn rejim / 36889) xatoligi tekshiruvi (Yillik to'lovni tekshirish talabi):
            is_offline_limit_photo = self.is_offline_limit_error(photo_ocr) or self.is_offline_limit_error(caption_text)
            if is_offline_limit_photo:
                session.unclear_count = 0
                session.offline_limit_error_active = True
                session_mgr.save_sessions()

                # 1) Agar yillikdan allaqachon qarzdorligi aniqlangan bo'lsa:
                if session.fm_holat == "qarzdor":
                    resp = (
                        f"⚠️ Kassa aparatingiz ishlashi uchun yillik fiskal modul to'lovini amalga oshirishingiz lozim. "
                        f"To'lov amalga oshirilgach apparat faoliyati tiklanadi.\n\n"
                        f"To'lov qilish bo'yicha video qo'llanma va hisob raqam rekvizitini yubormoqdaman 👇"
                    )
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                    self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
                    return

                # 2) Agar yillik toza bo'lsa va oylik ham toza bo'lsa:
                if session.fm_holat == "toza" and session.oylik_holat == "toza":
                    self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text)
                    return

                # 3) Agar yillik to'lov hali tekshirilmagan bo'lsa:
                resp = (
                    "⚠️ *Kassa apparatingiz ekranidagi ushbu nosozlik (406 / Day Limit xatoligi)* odatda apparatning **yillik fiskal modul to'lovi** muddati tugaganida yoki to'lov qilinmaganida yuzaga keladi.\n\n"
                    "Kassa apparatingiz ishlashi uchun **yillik fiskal modul to'lovingizni tekshirishingiz lozim**.\n\n"
                    "Iltimos, apparatingiz chiqargan chekning pastki qismidagi **FM raqamini** yuboring yoki quyidagi **«📟 Yillik fiskal modul to'lovini tekshirish»** tugmasini bosing."
                )
                session.state = "AWAITING_FM"
                session_mgr.save_sessions()
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_offline_limit_keyboard())
                return

            # 0.3. Agar rasm tagiga (caption) STIR yoki JSHSHIR raqami birga yozilgan bo'lsa:
            caption_inn = self.extract_inn(caption_text) if caption_text else None
            if caption_inn:
                self.process_inn_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, caption_inn)
                return

            # Texnikka ulanish shartlari tekshiruvi:
            # A) Agar INN yoki oylik to'lov hali tekshirilmagan bo'lsa:
            if not session.inn or not session.oylik_holat:
                resp = (
                    f"📷 *Aparatingiz ekranidagi nosozlik rasmi qabul qilindi.*\n\n"
                    f"Kassa apparatidagi muammoni aniqlash uchun, avvalo, apparatning to'lovlari holatini tekshirishimiz lozim.\n\n"
                    f"Kassa apparatingizni tekshirish uchun tashkilotingizning 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqamini yuboring.\n\n"
                    f"ℹ️ *Ma'lumot uchun:* Tashkilotingiz INN yoki JSHSHIR raqami aparatingiz chiqargan chekda *STIR* deb yozilgan bo'limida ko'rsatilgan."
                )
                session.state = "AWAITING_INN"
                session_mgr.save_sessions()
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

            # B) Agar oylikdan qarzdor bo'lsa:
            if session.oylik_holat == "qarzdor":
                pay_prompt_text = (
                    f"⚠️ *Kassa aparatingiz ishlashi uchun oylik abonent to'lovidan qarzdorlikni to'lashingiz lozim.*\n\n"
                    f"Qarzdorlik bartaraf etilgach, apparat faoliyati tiklanadi.\n"
                    f"Oylik abonent to'lovi hisob raqami va to'lov qo'llanmasi quyida yuborildi 👇"
                )
                self.bot.send_message(chat_id, pay_prompt_text, reply_to_message_id=reply_to_id)
                self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
                return

            # C) Agar oylik toza bo'lsa:
            if session.oylik_holat == "toza":
                self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text)
                return

        if not text:
            return

        # Reply yoki mention orqali botga murojaat qilinganligini aniqlash
        reply_to = message.get("reply_to_message", {})
        is_reply_to_bot = False
        if reply_to:
            from_reply = reply_to.get("from", {})
            if from_reply.get("id") == 8927157387 or (from_reply.get("username") or "").lower() == "txkmrobot" or from_reply.get("is_bot"):
                is_reply_to_bot = True

        is_mention = ("@txkmrobot" in text.lower()) or ("mars bot" in text.lower()) or ("txkm" in text.lower()) or ("robot" in text.lower())
        entities = message.get("entities", [])
        for ent in entities:
            if ent.get("type") == "mention":
                offset = ent.get("offset", 0)
                length = ent.get("length", 0)
                mention_text = text[offset:offset+length].lower()
                if "txkm" in mention_text or "mars" in mention_text or "robot" in mention_text:
                    is_mention = True

        # 0.9. /salombot, /salom bot va boshqa unutish buyruqlari: mijoz bilan bo'lgan avvalgi barcha suhbatni butunlay unutish
        if self.is_forget_or_reset(norm_text, text=text):
            self.execute_full_reset(user_id, chat_id, first_name, reply_to_id=reply_to_id)
            return

        # 0.92. Agar mijoz allaqachon mas'ul texnik bilan bog'langan bo'lsa (ADMIN_BOGLANISH yoki faol ochiq tiket):
        # Texnik javob bermaguncha mijoz NIMA DEB YOZISHIDAN QAT'IY NAZAR (matn, raqam, STIR, FM, tugma)
        # uning murojaati bekor qilinmaydi, xabari kartochkaga kiritiladi va faqat texnik javobini kutish aytiladi!
        active_ticket_live = ticket_service.find_ticket_by_user_id(user_id)
        if session.state == "ADMIN_BOGLANISH" or (active_ticket_live and active_ticket_live.get("status") != "closed"):
            session.state = "ADMIN_BOGLANISH"
            if text and not text.startswith("/"):
                ticket = ticket_service.add_client_message(user_id, text, media_type=None, chat_id=chat_id, message_id=message_id)
                disc_id = ticket.get("group_discussion_id") if ticket else None
                if disc_id and config.DISCUSSION_GROUP_ID:
                    try:
                        self.bot.send_message(
                            config.DISCUSSION_GROUP_ID,
                            f"💬 *Mijoz ({first_name}, ID: `{user_id}`):*\n{text}",
                            reply_to_message_id=disc_id
                        )
                    except Exception as disc_err:
                        print(f"[DISC_POST] Xatolik: {disc_err}")

            session.unclear_count = 0
            session_mgr.save_sessions()
            cur_ticket = ticket or active_ticket_live
            is_claimed_live = bool(cur_ticket and cur_ticket.get("claimed_by"))
            if is_claimed_live:
                resp = "👨‍💻 *Xabaringiz texnik mutaxassisimizga yetkazildi.*"
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 0.95. Klaviaturadagi tayyor tugmalar bosilganda (Sun'iy intellektsiz, botning o'zi bevosita javob beradi)
        if self.is_keyboard_button_text(text, norm_text):
            session.unclear_count = 0
            t_low = text.lower()
            # A) Yillik fiskal modul to'lovini tekshirish
            if any(k in t_low or k in norm_text for k in ["fiskal modul to'lovini tekshir", "fiskal modul tolovini tekshir"]):
                fm_to_use = getattr(session, "fm_number", None) if session else None
                inn_to_use = self.resolve_inn(session, text=text, message=message, chat_id=chat_id, user_id=user_id)
                if not fm_to_use and inn_to_use:
                    info = excel_service.find_by_identifier(inn_to_use)
                    if info and info.get("active_count") == 1 and info.get("pos_list"):
                        cand = info["pos_list"][0].get("pos_id", "")
                        if cand and self.is_valid_fm_value(cand):
                            fm_to_use = cand

                if fm_to_use and self.is_valid_fm_value(fm_to_use):
                    self.process_fm_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, fm_to_use)
                    return

                session.state = "AWAITING_FM"
                session.last_intent = "check_yearly"
                if inn_to_use:
                    session.inn = inn_to_use
                session_mgr.save_sessions()
                resp = (
                    "Yillik fiskal modul to'lovingizni tekshirib berishimni istasangiz, aparatingizning fiskal modul raqamini yuboring.\n\n"
                    "ℹ️ *Ma'lumot uchun:* Fiskal modul raqami aparatingiz chiqargan chekning pastki qismida **FM raqami** deb yozilgan bo'limda ko'rsatiladi."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

            # B) Oylik abonent to'lovi hisob raqami (rekvizit va video)
            if any(k in t_low or k in norm_text for k in ["oylik abonent to'lov", "oylik abonent tolov", "oylik to'lov hisob raqami", "oylik tolov hisob raqami", "oylik to'lov rekviziti"]):
                session.state = "NORMAL"
                session.last_topic = "pay_monthly"
                session_mgr.save_sessions()
                self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
                return

            # C) Yillik fiskal modul to'lovi hisob raqami
            if any(k in t_low or k in norm_text for k in ["yillik fiskal modul to'lov", "yillik fiskal modul tolov", "yillik to'lov hisob raqami", "yillik tolov hisob raqami", "yillik to'lov rekviziti"]):
                session.state = "NORMAL"
                session.last_topic = "pay_yearly"
                session_mgr.save_sessions()
                self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
                return

            # D) To'lovlar tarixi va hisoboti
            if any(k in t_low or k in norm_text for k in [
                "to'lovlar tarixi", "tolovlar tarixi", "tulovlar tarixi",
                "to'lov tarixi", "tolov tarixi", "tulov tarixi",
                "to'lovlarim tarixi", "to'lov tarixim",
                "to'lov hisoboti", "tolov hisoboti", "to'lovlar hisoboti",
                "hisobot", "tarix"
            ]):
                self.handle_payment_history(chat_id, message_id, reply_to_id, session, text=text, message=message, user_id=user_id)
                return

            # E) Mas'ul texnik bilan bog'lanish
            if any(k in t_low or k in norm_text for k in ["mas'ul texnik bilan bog'lan", "masul texnik bilan bog'lan", "texnik bilan bog'lan"]):
                if not getattr(session, "last_photo_file_id", None):
                    resp = "Agar aparatingiz baribir ishlamayotgan bo'lsa, aparat ekrani to'liq ko'ringan holda rasm olib tashlang men sizni masul texnik bilan bog'layman."
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
                    return
                self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text)
                return

            # F) Soat va vaqtni to'g'rilash
            if any(k in t_low or k in norm_text for k in [
                "soat va vaqtni to'g'rilash", "soat va vaqtni togirlish", "soat va vaqtni to'g'irlash",
                "soatni to'g'rilash", "soatni togirlish", "soatni to'g'irlash"
            ]):
                if session:
                    session.clock_video_sent = True
                    session_mgr.save_sessions()
                self.send_clock_solution_media(chat_id, reply_to_id=reply_to_id, is_time_past_error=False)
                return

        # 1. /start yoki /help buyruqlari
        if text.startswith("/start") or text.startswith("/help"):
            session.unclear_count = 0
            session_mgr.save_sessions()
            resp = (
                f"Assalomu alaykum, *{first_name}*!\n\n"
                f"Men *{config.COMPANY_NAME}* ning online nazorat kassa apparatlari (NKA) bo'yicha texnik xizmat ko'rsatuvchi rasmiy telegram botiman.\n\n"
                f"🔧 *Bot imkoniyatlari:*\n"
                f"• Aparatdagi muammolarni aniqlash va bartaraf etish\n"
                f"• Oylik abonent to'lovini tekshirish (STIR / INN bo'yicha)\n"
                f"• Oylik to'lov qilish rekvizitlari va video darsligi\n"
                f"• Yillik Fiskal Modul to'lovini tekshirish (FM raqami bo'yicha)\n"
                f"• Yillik to'lov rekvizitlari va qo'llanmasi\n"
                f"• Mas'ul texnik xodim (admin) bilan bog'lanish\n\n"
                f"Savolingiz yoki murojaatingizni yozib qoldirishingiz mumkin!"
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 1.5. Suhbatni unutish / tozalash (FAQAT /salombot buyrug'i orqali)
        if self.is_forget_or_reset(norm_text, text=text) or ai_intent == "FORGET":
            self.execute_full_reset(user_id, chat_id, first_name, reply_to_id=reply_to_id)
            return

        # 1.6. Kutish holatidagi mijozning "hoz tashlayman", "hozir tashlab yuboraman", "kutib turing" va h.k. murojaatlari
        if self.is_waiting_promise(norm_text, text=text, session=session) or ai_intent == "WAITING_PROMISE":
            current_state = getattr(session, "state", "NORMAL") if session else "NORMAL"
            recent_summary = session.get_dialog_summary(4).lower() if (session and hasattr(session, "get_dialog_summary")) else ""
            fm_holat = getattr(session, "fm_holat", None) if session else None
            oylik_holat = getattr(session, "oylik_holat", None) if session else None

            if session and current_state == "NORMAL":
                if (fm_holat == "toza" and oylik_holat != "toza") or "stir" in recent_summary or "inn" in recent_summary:
                    session.state = "AWAITING_INN"
                elif "fiskal modul" in recent_summary or "fm raqami" in recent_summary:
                    session.state = "AWAITING_FM"

            resp = "Bemalol, men kutib turaman."
            if session:
                session.add_dialog_message("bot", resp, intent="WAITING_PROMISE")
                session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return
            return

        # 1.65. FM yoki STIR chekning qayerida yozilganligini, qayerdan topishni so'rash
        if session and getattr(session, "state", "NORMAL") == "AWAITING_DEBT_TYPE":
            if any(k in norm_text for k in ["oylik", "abonent", "abanent", "oylikni", "oylikdan"]):
                saved_inn = self.resolve_inn(session, text="", message=message, chat_id=chat_id, user_id=user_id)
                if saved_inn:
                    session.state = "NORMAL"
                    session_mgr.save_sessions()
                    self.process_inn_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, saved_inn, norm_text=norm_text)
                    return
                session.state = "AWAITING_INN"
                session_mgr.save_sessions()
                resp = (
                    "Oylik abonent to'lovini tekshirishim uchun tashkilotingizning **INN (STIR)** yoki **JSHSHIR** raqamini yuboring.\n\n"
                    "ℹ️ *Ma'lumot uchun:* INN/JSHSHIR raqami apparatingiz chiqargan chekda **STIR** deb yozilgan bo'limda ko'rsatilgan."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            elif any(k in norm_text for k in ["yillik", "fiskal", "fiscal", "modul", "fm"]):
                saved_fm = getattr(session, "fm", None)
                if saved_fm:
                    session.state = "NORMAL"
                    session_mgr.save_sessions()
                    self.process_fm_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, saved_fm)
                    return
                session.state = "AWAITING_FM"
                session_mgr.save_sessions()
                resp = (
                    "Yillik fiskal modul to'lovini tekshirishim uchun apparatingizning **Fiskal modul (FM)** raqamini yuboring.\n\n"
                    "ℹ️ *Ma'lumot uchun:* FM raqami apparatingiz chiqargan har qanday chekning eng pastki qismida **FM raqami** deb yozilgan bo'limda ko'rsatilgan bo'ladi (boshida ikkita harf va davomida 10 ta raqam)."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        if session and getattr(session, "state", "NORMAL") in ("AWAITING_INN", "AWAITING_INN_HISTORY"):
            if any(k in norm_text for k in ["jshshir", "jshshr", "pinfl", "shaxsiy raqam", "inn", "stir"]) and not re.search(r"\d{9,14}", text or ""):
                if session.state == "AWAITING_INN_HISTORY":
                    resp = "Ha, albatta! INN yoki JSHSHIR (PINFL) raqamingizni yuboring, shu bo'yicha ham to'lovlar tarixini tekshirib beraman."
                else:
                    resp = "Ha, albatta! INN yoki JSHSHIR (PINFL) raqamingizni yuboring, shu bo'yicha ham tekshirib beraman."
                session.add_dialog_message("bot", resp, intent="WAITING_PROMISE")
                session_mgr.save_sessions()
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            elif any(k in norm_text for k in ["fm", "fiskal", "fiscal"]) and not re.search(r"\d{9,14}", text or ""):
                resp = (
                    "Yo'q, oylik abonent to'lovini tekshirishim uchun aynan **INN (STIR)** yoki **JSHSHIR** raqamingiz kerak bo'ladi.\n\n"
                    "ℹ️ *Ma'lumot uchun:* INN/JSHSHIR raqami apparatingiz chiqargan chekda **STIR** deb yozilgan bo'limda ko'rsatilgan."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        if session and getattr(session, "state", "NORMAL") == "AWAITING_FM":
            if any(k in norm_text for k in ["inn", "stir", "jshshir", "jshshr", "pinfl"]) and not re.search(r"[A-Za-z]{2}\d{8,12}", text or ""):
                resp = (
                    "Yo'q, yillik fiskal modulni tekshirishim uchun aynan **Fiskal modul (FM)** raqami kerak bo'ladi.\n\n"
                    "ℹ️ *Ma'lumot uchun:* FM raqami apparatingiz chiqargan har qanday chekning eng pastki qismida **FM raqami** deb yozilgan bo'limda ko'rsatilgan bo'ladi (boshida ikkita harf va davomida 10 ta raqam)."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        # 1.66. Umumiy "qarzim qancha / qarzim borakanmi" savoli (oylik yoki yillik ekani aniqlanmagan bo'lsa)
        if session and getattr(session, "state", "NORMAL") in ("NORMAL", "START"):
            if any(k in norm_text for k in ["qarzim qancha", "qancha qarzim", "qarzim bormi", "qarzim borakanmi", "qarzim bor ekanmi", "qarzdorligim qancha", "qarzdorligim bormi"]):
                if not any(k in norm_text for k in ["oylik", "abonent", "yillik", "fiskal", "fiscal"]):
                    session.state = "AWAITING_DEBT_TYPE"
                    session_mgr.save_sessions()
                    resp = "Qaysi qarzni nazarda tutyapsiz: **oylik abonent to'lovi**mi yoki **yillik fiskal modul to'lovi**mi?"
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                    return

        where_check_words = ["qayerda", "qayerida", "qayerdan", "qayeri", "qattda", "qattan", "topolmay", "topmadim", "qanday bilsam", "qayerda yozilgan"]
        if any(w in norm_text for w in where_check_words):
            if any(f in norm_text for f in ["fm", "fiskal", "modul"]):
                session.state = "AWAITING_FM"
                session_mgr.save_sessions()
                resp = (
                    f"ℹ️ **Fiskal modul (FM) raqami qayerda yozilgan?**\n\n"
                    f"Apparatingiz chiqargan har qanday kassa chekining eng pastki qismida **FM raqami** deb yozilgan bo'limda ko'rsatiladi (boshida 2 ta harf va 10 ta raqam bo'ladi, masalan: `UZ...`, `VG...` yoki `LG...`).\n\n"
                    f"Iltimos, apparatingiz chiqargan chekning pastki qismidagi **FM raqamini** yozib yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            elif any(i in norm_text for i in ["inn", "stir", "jshshir"]):
                session.state = "AWAITING_INN"
                session_mgr.save_sessions()
                resp = (
                    f"ℹ️ **STIR (INN) raqami qayerda yozilgan?**\n\n"
                    f"Tashkilotingizning 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqami kassa apparatingiz chiqargan chekning pastki yoki yuqori qismida **STIR** deb yozilgan bo'limda ko'rsatilgan bo'ladi.\n\n"
                    f"Iltimos, chekdagi 9 xonali **STIR** raqamini yozib yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        # Identifikatorlarni chuqur tahlil qilish va aniq ajratish (INN, JSHSHIR, FM, POS_ID, BANK_ACCOUNT, PHONE, MFO)
        ident_info = self.classify_identifier(text)
        ident_type = ident_info.get("type")
        ident_val = ident_info.get("value")

        found_inn = self.extract_inn(text)
        found_fm = self.extract_fm(text, is_awaiting_fm=(session.state == "AWAITING_FM"))

        # 1. Agar bot aynan FM (yillik fiskal modul) kutayotgan bo'lsa (AWAITING_FM):
        if session.state == "AWAITING_FM":
            if any(w in norm_text for w in ["qayerda", "qayerida", "qayerdan", "qayeri", "qattda", "qattan", "topolmay", "topmadim", "qanday bilsam", "qayerda yozilgan"]):
                resp = (
                    f"ℹ️ **Fiskal modul (FM) raqami qayerda yozilgan?**\n\n"
                    f"Apparatingiz chiqargan har qanday kassa chekining eng pastki qismida **FM raqami** deb yozilgan bo'limda ko'rsatiladi (boshida 2 ta harf va 10 ta raqam bo'ladi, masalan: `UZ...`, `VG...` yoki `LG...`).\n\n"
                    f"Iltimos, apparatingiz chiqargan chekning pastki qismidagi **FM raqamini** yozib yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

            if found_fm or ident_type == "FM":
                fm_code = found_fm or ident_val
                self.process_fm_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, fm_code)
                return
            elif ident_type == "INN":
                resp = (
                    f"⚠️ **Siz 9 xonali STIR (INN) raqamini yubordingiz:** `{ident_val}`\n\n"
                    f"Yillik fiskal modul to'lovini tekshirish uchun esa kassa chekining eng pastki qismida ko'rsatilgan **FM raqami** kerak.\n\n"
                    f"Iltimos, apparatingiz chiqargan chekning pastki qismidagi **FM raqamini** yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            elif ident_type == "JSHSHIR":
                resp = (
                    f"⚠️ **Siz 14 xonali JSHSHIR raqamini yubordingiz:** `{ident_val}`\n\n"
                    f"Yillik fiskal modul to'lovini tekshirish uchun kassa chekining eng pastki qismidagi **FM raqami** kerak.\n\n"
                    f"Iltimos, chekdagi **FM raqamini** yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            elif ident_type == "POS_ID":
                resp = (
                    f"⚠️ **Siz kassa apparatining terminal raqamini (POS ID) yubordingiz:** `{ident_val}`\n\n"
                    f"Yillik fiskal modul to'lovini tekshirish uchun esa chekning eng pastki qismidagi **FM raqami** kerak.\n\n"
                    f"Iltimos, chekdagi FM raqamini yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            elif ident_type == "BANK_ACCOUNT":
                resp = (
                    f"⚠️ **Siz 20 xonali bank hisob raqamini (X/R) yubordingiz:** `{ident_val}`\n\n"
                    f"Bu to'lov uchun hisob raqamdir. Yillik to'lovni tekshirish uchun esa kassa chekidagi **FM raqami** kerak.\n\n"
                    f"Iltimos, chekdagi FM raqamini yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        # 2. Agar bot oylik tekshirish uchun STIR kutayotgan bo'lsa (AWAITING_INN):
        if session.state == "AWAITING_INN":
            if any(w in norm_text for w in ["qayerda", "qayerida", "qayerdan", "qayeri", "qattda", "qattan", "topolmay", "topmadim", "qanday bilsam", "qayerda yozilgan"]):
                resp = (
                    f"ℹ️ **STIR (INN) raqami qayerda yozilgan?**\n\n"
                    f"Tashkilotingizning 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqami kassa apparatingiz chiqargan chekning pastki yoki yuqori qismida **STIR** deb yozilgan bo'limda ko'rsatilgan bo'ladi.\n\n"
                    f"Iltimos, chekdagi 9 xonali **STIR** raqamini yozib yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

            if ident_type in ["INN", "JSHSHIR"] or found_inn:
                inn_code = found_inn or ident_val
                self.process_inn_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, inn_code)
                return
            elif ident_type == "FM":
                self.process_fm_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, ident_val)
                return
            elif ident_type == "POS_ID":
                resp = (
                    f"⚠️ **Siz kassa apparatining terminal raqamini (POS ID) yubordingiz:** `{ident_val}`\n\n"
                    f"Tashkilotingizning oylik abonent to'lovini tekshirishimiz uchun esa 9 xonali **STIR (INN)** yoki 14 xonali **JSHSHIR** raqamini yuboring (u kassa chekida STIR deb yozilgan bo'limda ko'rsatiladi)."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return
            elif ident_type == "BANK_ACCOUNT":
                resp = (
                    f"⚠️ **Siz 20 xonali bank hisob raqamini (X/R) yubordingiz:** `{ident_val}`\n\n"
                    f"Bu to'lov hisob raqamidir. Tashkilotingiz oylik abonent to'lovini tekshirish uchun 9 xonali **STIR (INN)** yoki 14 xonali **JSHSHIR** raqamini yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        # 3. Har qanday boshqa holatda aniq identifikatorlar:
        if found_inn or ident_type in ["INN", "JSHSHIR"]:
            inn_code = found_inn or ident_val
            # Multi-savol tekshiruvi: Xabarda INN dan tashqari yana mustaqil savol bormi?
            clean_sub = re.sub(rf"\b{inn_code}\b", "", text).strip(" ,;?!-_\n\t")
            sub_parts = ai_service.split_multi_queries(clean_sub) if hasattr(ai_service, 'split_multi_queries') else []
            extra_sub_plan = None
            extra_sub_text = None
            for sub_p in sub_parts:
                if not re.search(r"^(?:tekshir\w*|kor\w*|qara\w*|inn|stir|jshshir|raqam|shu|boladimi|bormi|oylik\s*qarz\w*|oylik\w*)\s*$", sub_p.strip().lower()):
                    p_plan = ai_service.analyze_single_message(sub_p, session=session) if hasattr(ai_service, 'analyze_single_message') else None
                    if p_plan and p_plan.get("next_action") not in ["CHECK_MONTHLY", "PROCESS_POS_ISSUE"]:
                        extra_sub_plan = p_plan
                        extra_sub_text = sub_p
                        break

            if extra_sub_plan:
                # 1-savol: INN bo'yicha tashkilot va oylik tekshiruvi
                self.process_inn_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, inn_code, prefix="1️⃣ *1-savolingiz (Oylik to'lov) bo'yicha:*\n\n")
                time.sleep(1.0)
                # 2-savol: Qo'shimcha savolga to'liq javob berish
                self.execute_ai_action_plan(
                    extra_sub_plan, session, chat_id, message_id, reply_to_id,
                    user_id, first_name, username, extra_sub_text, self.normalize_text(extra_sub_text), message,
                    prefix=f"2️⃣ *2-savolingiz («{extra_sub_text[:35]}...») bo'yicha:*\n\n"
                )
                return
            else:
                self.process_inn_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, inn_code)
                if found_fm and found_fm != inn_code:
                    self.process_fm_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, found_fm)
                return

        if found_fm or ident_type == "FM":
            fm_code = found_fm or ident_val
            self.process_fm_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, fm_code)
            return

        if ident_type == "BANK_ACCOUNT":
            resp = (
                f"💳 **Siz 20 xonali bank hisob raqamini (X/R) yubordingiz:** `{ident_val}`\n\n"
                f"Ushbu raqam to'lov qilish uchun hisob raqamdir.\n\n"
                f"• Tashkilotingizning **oylik abonent to'lovini** tekshirish uchun: 9 xonali **STIR (INN)** yoki 14 xonali **JSHSHIR** yuboring.\n"
                f"• Apparatingizning **yillik to'lovini** tekshirish uchun: kassa chekidagi **FM raqami**ni yuboring."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        if ident_type == "POS_ID":
            resp = (
                f"📟 **Siz kassa apparatining terminal raqamini (POS ID) yubordingiz:** `{ident_val}`\n\n"
                f"• Tashkilotingizning **oylik abonent to'lovini** tekshirish uchun 9 xonali **STIR (INN)** yoki 14 xonali **JSHSHIR** yuboring.\n"
                f"• Apparatingizning **yillik fiskal modul to'lovini** tekshirish uchun esa chekning pastki qismidagi **FM raqami**ni yuboring."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # AI VA BOT INTEGRATSIYASI: Sun'iy intellekt harakatlar rejasini markaziy ijro etish
        # Mijoz shevada, imlo xatolar bilan yoki so'zlashuv tilida yozgan har qanday murojaatni
        # AI tahlil qilgan action_plan bo'yicha botning ma'lumotlar bazasi va servislari orqali to'liq hal qilish:
        if ai_result and ai_result.get("next_action"):
            handled = self.execute_ai_action_plan(
                ai_result, session, chat_id, message_id, reply_to_id,
                user_id, first_name, username, text, norm_text, message
            )
            if handled:
                return

        # 1.8. IKPU xatoligi haqida matn yozilgan bo'lsa:
        if self.is_ikpu_error_text(text) or self.is_ikpu_error_text(norm_text) or ai_intent == "IKPU_ERROR":
            session.unclear_count = 0
            session.ikpu_error_active = True
            if getattr(session, "ikpu_video_sent", False):
                # Video allaqachon yuborilgan bo'lsa, istisno tariqasida darrov texnikka ulaymiz!
                self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text, is_ikpu_exception=True)
                return
            else:
                # Birinchi marta: video qo'llanmani avtomatik yuboramiz!
                session.ikpu_video_sent = True
                session_mgr.save_sessions()
                self.send_ikpu_solution_media(chat_id, reply_to_id=reply_to_id)
                return

        # 1.9. Agar avval IKPU videosi yuborilgan bo'lsa va mijoz foydasi bo'lmadi / tuzalmadi / muammo qoldi deb yozsa:
        if getattr(session, "ikpu_error_active", False) and getattr(session, "ikpu_video_sent", False):
            if (self.is_not_resolved_or_complaint(norm_text) or 
                self.is_technician_request(norm_text) or 
                self.is_still_not_working(norm_text, session)):
                session.unclear_count = 0
                self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text, is_ikpu_exception=True)
                return

        # 1.10. Kassa apparati soati yoki vaqti noto'g'ri / soatni to'g'irlash so'rovi (yoki 36888 / ERROR_RECEIPT_TIME_PAST xatoligi):
        is_time_past_msg = self.is_time_past_error(text) or self.is_time_past_error(norm_text)
        if is_time_past_msg or self.is_clock_problem_query(norm_text, text) or ai_intent == "CLOCK_PROBLEM":
            session.unclear_count = 0
            session.clock_video_sent = True
            session_mgr.save_sessions()
            self.send_clock_solution_media(chat_id, reply_to_id=reply_to_id, is_time_past_error=is_time_past_msg)
            return

        # 1.11. Agar soat bo'yicha parol so'ralsa yoki "parol noto'g'ri" desa:
        if self.is_clock_password_query(norm_text, text):
            session.unclear_count = 0
            session_mgr.save_sessions()
            resp = (
                f"🔐 *Kassa apparatida soatni sozlash parollari:*\n\n"
                f"Agar aparatingiz soatni to'g'irlash jarayonida parol so'rasa yoki *«Parol noto'g'ri»* desa, quyidagi parollarni terib ko'ring:\n"
                f"1️⃣ `12341234`\n"
                f"2️⃣ `123498765`\n\n"
                f"ℹ️ *Eslatma:* Agar ikkala parol ham to'g'ri kelmasa yoki boshqa xatolik bersa, bemalol xabar qoldiring — sizga texnik xodimimiz yordam beradi."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 1.12. 406 yoki Day Limit (oflayn rejim / 36889) xatoligi haqida matn yozilgan bo'lsa:
        if self.is_offline_limit_error(text) or self.is_offline_limit_error(norm_text):
            session.unclear_count = 0
            session.offline_limit_error_active = True
            session_mgr.save_sessions()

            # 1) Agar yillikdan qarzdor bo'lsa:
            if session.fm_holat == "qarzdor":
                resp = (
                    f"⚠️ Kassa aparatingiz ishlashi uchun yillik fiskal modul to'lovini amalga oshirishingiz lozim. "
                    f"To'lov amalga oshirilgach apparat faoliyati tiklanadi.\n\n"
                    f"To'lov qilish bo'yicha video qo'llanma va hisob raqam rekvizitini yubormoqdaman 👇"
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
                return

            # 2) Agar oylikdan qarzdor bo'lsa:
            if session.oylik_holat == "qarzdor":
                resp = (
                    f"⚠️ Kassa aparatingiz ishlashi uchun oylik abonent to'lovidan qarzdorlikni to'lashingiz lozim.\n\n"
                    f"To'lov qilish bo'yicha hisob raqam rekvizitini yubormoqdaman 👇"
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
                return

            # 3) Agar ikkalasi ham toza bo'lsa:
            if session.fm_holat == "toza" and session.oylik_holat == "toza":
                if getattr(session, "last_photo_file_id", None):
                    self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text)
                    return
                else:
                    resp = (
                        f"✅ *Kassa aparatingizning oylik va yillik to'lovlarida qarzdorlik yo'q (ikkalasi ham toza).*\n\n"
                        f"📷 Ekranda ko'rsatilayotgan ushbu nosozlikni bartaraf etish uchun mas'ul texnik mutaxassisimizga yetkazishimiz lozim. "
                        f"Iltimos, aparat ekranidagi xatolikni (soat va interneti ko'ringan holda) **rasmga olib yuboring** — darhol texnikka ulaymiz."
                    )
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                    return

            # 4) Agar yillik toza, lekin oylik hali tekshirilmagan bo'lsa:
            if session.fm_holat == "toza" and session.oylik_holat != "toza":
                resp = (
                    f"✅ *Yillik fiskal modul to'lovingiz toza (qarzdorlik yo'q).*\n\n"
                    f"🔍 Kassa apparatingizdagi ushbu xatolik bo'yicha mas'ul texnik mutaxassisimizga ulashimiz uchun tashkilotingizning **oylik abonent to'lovini** ham tekshirishimiz lozim.\n\n"
                    f"Iltimos, tashkilotingizning 9 xonali *STIR (INN)* yoki 14 xonali *JSHSHIR* raqamini yuboring."
                )
                session.state = "AWAITING_INN"
                session_mgr.save_sessions()
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

            # 5) Yillik hali tekshirilmagan bo'lsa -> mijozga tushuntirish va yillikni tekshirish tugmasi beriladi
            resp = self.get_offline_limit_explanation_text()
            session.state = "AWAITING_FM"
            session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_offline_limit_keyboard())
            return

        # 2. Salomlashish
        if self.is_greeting(norm_text) or ai_intent == "GREETING":
            session.unclear_count = 0
            session_mgr.save_sessions()
            resp = (
                f"Assalomu alaykum! Men *{config.COMPANY_NAME}* ning kassa apparatlariga (SmartOne / P3) texnik xizmat ko'rsatuvchi rasmiy botiman.\n\n"
                f"Vazifam — kassa apparatingiz ishlashini, oylik abonent va yillik fiskal modul to'lovlarini tekshirish hamda to'lov rekvizitlarini taqdim etish.\n\n"
                f"Sizga qanday yordam kerak?"
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 2.5. Bot kimligi, vazifasi yoki nima qila olishi haqida so'ralganda
        if self.is_bot_intro_query(norm_text):
            session.unclear_count = 0
            session_mgr.save_sessions()
            resp = self.get_duty_explanation_text(session)
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 3. Admin / Texnik bilan bog'lanish yoki "Baribir ishlamayapti" murojaatlari
        # A) Agar ma'lumotlar allaqachon texnikka yetkazilgan bo'lsa va javob kutilayotgan bo'lsa:
        if session.state == "ADMIN_BOGLANISH" and (self.is_technician_request(norm_text) or self.is_still_not_working(norm_text, session) or any(w in norm_text for w in ["admin", "texnik", "qachon", "javob", "kutayapman", "kutib", "alo", "tezroq", "nima boldi", "nima bo'ldi", "kutaman", "kutib turaymi"])):
            resp = (
                f"👨‍💻 *Iltimos, kutib turing!*\n\n"
                f"Ma'lumotlaringiz allaqachon mas'ul texnik mutaxassisimizga yetkazilgan. "
                f"Mutaxassisimiz tez orada vaziyatni o'rganib chiqib sizga javob beradi yoki siz bilan bog'lanadi. Sabr qilishingizni so'raymiz!"
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        if self.is_technician_request(norm_text) or self.is_still_not_working(norm_text, session) or ai_intent == "OPERATOR":
            # Mijoz rasm tashlamagan bo'lsa, hech qanday holatda texnikka bog'lanmaydi
            if not getattr(session, "last_photo_file_id", None):
                resp = "Agar aparatingiz baribir ishlamayotgan bo'lsa, aparat ekrani to'liq ko'ringan holda rasm olib tashlang men sizni masul texnik bilan bog'layman."
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

            self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text)
            return

        # 3.7. Agar avval rekvizit so'ralib, oylik yoki yillik tanlashi kutilayotgan bo'lsa
        if session.state == "AWAITING_REKVIZIT_CHOICE":
            # Oylik tanlansa
            if any(w in norm_text for w in ["oylik", "1", "bir", "birinchi", "abonent"]):
                session.state = "NORMAL"
                session.unclear_count = 0
                session_mgr.save_sessions()
                self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
                return
            # Yillik tanlansa
            elif any(w in norm_text for w in ["yillik", "2", "ikki", "ikkinchi", "fiskal", "modul", "fm"]):
                session.state = "NORMAL"
                session.unclear_count = 0
                session_mgr.save_sessions()
                self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
                return

        # 3.75. Yagona darcha / Davlat xizmatlari markazi bo'yicha murojaat (tel raqami, bog'lash va h.k.)
        if self.is_yagona_darcha_query(norm_text, session):
            session.unclear_count = 0
            session_mgr.save_sessions()
            resp = self.get_duty_explanation_text(session)
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 3.8. Shunchaki "rekvizit" / "rekvizet" deb so'ralganda (oylik yoki yillik ekanligini so'rash)
        if self.is_general_rekvizit_query(norm_text) or ai_intent == "GENERAL_REKVIZIT":
            session.unclear_count = 0
            resp = (
                f"💳 *Sizga qaysi to'lov rekviziti kerak?*\n\n"
                f"1️⃣ *Oylik abonent to'lovi* rekviziti\n"
                f"2️⃣ *Yillik Fiskal Modul (FM)* to'lovi rekviziti\n\n"
                f"Iltimos, *[Oylik to'lov rekviziti]* yoki *[Yillik to'lov rekviziti]* deb yozing."
            )
            session.state = "AWAITING_REKVIZIT_CHOICE"
            session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 3.85. Kelgusi oylar (yanvar va h.k.) yoki oldindan to'lov qilib qo'yish so'rovi (ADVANCE_PAYMENT_INQUIRY)
        if self.is_advance_payment_query(norm_text, text=text) or ai_intent == "ADVANCE_PAYMENT_INQUIRY":
            session.unclear_count = 0
            session.state = "NORMAL"
            session.last_topic = "pay_monthly"
            session_mgr.save_sessions()
            resp = (
                "Ha, bemalol! Klaviyaturangizdagi [💳 Oylik abonent to'lovi hisob raqami] tugmasini bosing "
                "yoki menga «Oylik to'lov to'lash» deb yozing."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 3.9. Mijoz to'lov amalga oshirganligini bildirsa (to'ladim, to'lov qildim, pul o'tkazdim va h.k.) -> Faqat to'lov kvitansiyasini so'rash
        if self.is_payment_made_notification(norm_text) or ai_intent == "PAYMENT_MADE":
            session.unclear_count = 0
            session.state = "AWAITING_RECEIPT"
            session_mgr.save_sessions()
            resp = (
                f"🧾 *To'lovingizni hisobga olishimiz uchun, iltimos, to'lov kvitansiyasini (chek rasmi yoki PDF shaklida) yuboring.*"
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 3.95. To'lov kvitansiyasini qanday yuklab olish/olish haqida so'ralsa (Post 151 darsligi)
        if self.is_receipt_download_query(norm_text) or ai_intent == "DOWNLOAD_RECEIPT_GUIDE":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_download_receipt_guide(chat_id, reply_to_id=reply_to_id, is_invalid_screen=False)
            return

        # 3.96. Barcha video darsliklar ro'yxati yoki alohida darslik so'rovlari:
        if ai_intent == "ALL_VIDEO_GUIDES":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_all_video_guides_catalog(chat_id, reply_to_id=reply_to_id)
            return

        if ai_intent == "GUIDE_DATA_LOAD":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 138,
                "Ma'lumotlarni yuklash (sinxronizatsiya) videosi",
                "Serverdan kassa apparatiga ma'lumotlarni (tovarlar va narxlarni) yuklash bo'yicha video qo'llanma."
            )
            return

        if ai_intent == "GUIDE_ADD_PRODUCT":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 15,
                "Tovarlarni qo'shish va MXIK kod kiritish videosi",
                "Kassa apparatiga yangi tovar qo'shish hamda MXIK (IKPU) kodini to'g'ri kiritish bo'yicha video qo'llanma."
            )
            return

        if ai_intent == "GUIDE_CHANGE_PRICE":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 140,
                "Tovar narxini o'zgartirish videosi",
                "Kassadagi mavjud tovarlar narxini tahrirlash va yangilash bo'yicha video qo'llanma."
            )
            return

        if ai_intent == "GUIDE_CANCEL_CHECK":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 53,
                "Tovarni qaytarish (atkaz qilish) va qayta urish videosi",
                "Xato urilgan tovarni bekor qilish (atkaz qilish) va chekni to'g'ri qayta urish bo'yicha video qo'llanma."
            )
            return

        if ai_intent == "GUIDE_PRINT_CHECK_Z":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 2,
                "Chek urish hamda X va Z hisobot olish videosi",
                "Savdo chekini urish hamda smena oxirida X va Z hisobotlarini chiqarish bo'yicha video qo'llanma."
            )
            return

        if ai_intent == "GUIDE_UPDATE_APP":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 142,
                "Kassa dasturini yangilash videosi",
                "Kassa apparatidagi savdo dasturini eng so'nggi versiyaga yangilash bo'yicha video qo'llanma."
            )
            return

        if ai_intent == "GUIDE_SCANNER_2D":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 27,
                "2D skaner ishlatish va tovar kiritish videosi",
                "2D shtrix-kod skanerini ulash, tovarlarni skaner orqali tezkor kiritish va sotish bo'yicha video qo'llanma."
            )
            return

        if ai_intent == "GUIDE_DISABLE_MARKING":
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 139,
                "Markirovkani o'chirish videosi",
                "Kassa apparatida markirovka talabini vaqtinchalik o'chirish / sozlash bo'yicha video qo'llanma."
            )
            return

        # 4. Oylar kesimida to'lovlar tarixi / qaysi oylar to'langanligi hisoboti (tarix so'ralganda yoki to'lovdan norozilik bildirilganda)
        if self.is_payment_history_query(norm_text, session) or ai_intent == "PAYMENT_HISTORY":
            self.handle_payment_history(chat_id, message_id, reply_to_id, session, text=text, message=message, user_id=user_id)
            return

        # 4.8. Boshqa to'lov usullari (shotdan / hisob raqamdan o'tkazish, Payme, Uzum, Alif orqali to'lash yoki boshqa dastur videosi so'ralganda)
        if self.is_payment_method_inquiry(norm_text, text=text) or ai_intent == "PAYMENT_METHOD_INQUIRY":
            self.handle_payment_method_inquiry(chat_id, reply_to_id=reply_to_id, session=session, text=text, norm_text=norm_text)
            return

        # 5. Oylik to'lovni TO'LASH / REKVIZIT / QANDAY TO'LASH so'rovi (Click video va rekviziti)
        if self.is_monthly_pay_info(norm_text, session=session) or ai_intent == "PAY_MONTHLY":
            session.state = "NORMAL"
            session.unclear_count = 0
            session.last_topic = "pay_monthly"
            session_mgr.save_sessions()
            self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
            return

        # 6. Yillik to'lovni TO'LASH / REKVIZIT / QANDAY TO'LASH so'rovi (video va rekvizit)
        if self.is_yearly_pay_info(norm_text, session=session) or ai_intent == "PAY_YEARLY":
            session.state = "NORMAL"
            session.unclear_count = 0
            session.last_topic = "pay_yearly"
            session_mgr.save_sessions()
            self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
            return

        # 7. Oylik to'lovni TEKSHIRISH so'rovi (qancha qarzdorlik borligini bilish)
        if self.is_monthly_check_query(norm_text) or ai_intent == "CHECK_MONTHLY":
            session.unclear_count = 0
            session.last_topic = "check_monthly"
            resp = (
                f"Tashkilotingizning INN yoki JSHSHIR raqamini yuboring.\n\n"
                f"ℹ️ *Ma'lumot uchun:* Tashkilotingiz INN yoki JSHSHIR raqami aparatingiz chiqargan chekda *STIR* deb yozilgan bo'limida ko'rsatilgan."
            )
            session.state = "AWAITING_INN"
            session.last_intent = "check_monthly"
            session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 7.8. Yillik fiskal modul to'lovi qachongacha yetishi / qachon kelishi/tugashi so'rovi
        if self.is_yearly_expiration_query(norm_text) or ai_intent == "CHECK_YEARLY_EXPIRATION":
            self.send_yearly_limitation_explanation(
                chat_id, reply_to_id, session=session,
                first_name=first_name, username=username, user_id=user_id,
                text=text, norm_text=norm_text
            )
            return

        # 8. Yillik to'lovni TEKSHIRISH so'rovi (fiskal modul muddatini bilish)
        if self.is_yearly_check_query(norm_text) or ai_intent == "CHECK_YEARLY":
            self.send_yearly_limitation_explanation(
                chat_id, reply_to_id, session=session,
                first_name=first_name, username=username, user_id=user_id,
                text=text, norm_text=norm_text
            )
            return

        # 8.5. Aparat ishlamayapti / o'chibdi / ko'rib bering / nosozlik
        new_pos_intents = {"POS_PRINTER_ISSUE", "POS_NETWORK_ISSUE", "POS_APP_UPDATE_ISSUE", "POS_SHIFT_ISSUE", "POS_RETURN_ISSUE", "POS_PHYSICAL_DAMAGE", "POS_REGISTRATION", "CONTRACT_DOCS"}
        if (self.is_pos_problem(norm_text) or ai_intent == "POS_BROKEN") and ai_intent not in new_pos_intents:
            session.unclear_count = 0
            session.last_intent = "pos_broken"

            # A) Agar oylik abonentdan qarzi bo'lsa
            if session.oylik_holat == "qarzdor":
                resp = (
                    f"⚠️ Kassa aparatingiz ishlashi uchun avvalo mavjud oylik abonent qarzdorligini to'lashingiz lozim. "
                    f"To'lov amalga oshirilgach apparat faoliyati tiklanadi.\n\n"
                    f"To'lov qilish bo'yicha video qo'llanma va hisob raqam rekvizitini yubormoqdaman:"
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
                session_mgr.save_sessions()
                return

            # B) Agar yillik fiskal moduldan qarzdor bo'lsa
            if session.fm_holat == "qarzdor":
                resp = (
                    f"⚠️ Kassa aparatingiz ishlashi uchun yillik fiskal modul to'lovini amalga oshirishingiz lozim. "
                    f"To'lov amalga oshirilgach apparat faoliyati tiklanadi.\n\n"
                    f"To'lov qilish bo'yicha video qo'llanma va hisob raqam rekvizitini yubormoqdaman:"
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
                session_mgr.save_sessions()
                return

            # C) Agar oylik toza bo'lsa
            if session.oylik_holat == "toza":
                if getattr(session, "last_photo_file_id", None):
                    self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text)
                    return
                else:
                    resp = (
                        f"✅ *Kassa aparatingizning oylik abonent to'lovida qarzdorlik yo'q, aparatingiz oylik abonent tomonlama faol holatda.*\n\n"
                        f"📷 Sizni mas'ul texnik mutaxassisimiz bilan bog'lashimiz uchun kassa apparatingiz chiqargan xatolikni aparat ekrani to'liq ko'ringan holda (tepasidagi soat va interneti bilan) **rasmga olib yuboring**."
                    )
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                    session_mgr.save_sessions()
                    return

            # E) Agar hali INN / oylik tekshirilmagan bo'lsa
            resp = (
                f"Aparatingiz ishlamayotganining sababini aniqlab ko'rishim uchun tashkilotingizning 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqamini yuboring.\n\n"
                f"ℹ️ *Ma'lumot uchun:* Tashkilotingiz INN yoki JSHSHIR raqami kassa aparatingiz chiqargan chekning pastki qismida *STIR* deb yozilgan bo'limda ko'rsatilgan bo'ladi."
            )
            session.state = "AWAITING_INN"
            session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        # 9 & 10. Matn ichidagi STIR (INN) yoki FM raqamlari har qanday vaziyatda yuqorida birinchi navbatda avtomatik tekshirildi

        # Agar sessiya kutilayotgan holatda bo'lsa
        if session.state == "AWAITING_RECEIPT":
            session.unclear_count = 0
            if any(w in norm_text for w in ["qanday", "qanaqa", "qayerdan", "qayerda", "topmadim", "topolmadim", "olaman", "olish", "yuklash", "yulash", "tashlash", "bilmayman", "video", "vedio", "darslik"]):
                session_mgr.save_sessions()
                self.send_download_receipt_guide(chat_id, reply_to_id=reply_to_id, is_invalid_screen=False)
                return
            session_mgr.save_sessions()
            resp = (
                f"🧾 *To'lovingizni hisobga olishimiz uchun, iltimos, to'lov kvitansiyasini (chek rasmi yoki PDF shaklida) yuboring.*"
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        if session.state == "AWAITING_RECEIPT_INN":
            session.unclear_count = 0
            session_mgr.save_sessions()
            resp = (
                f"🧾 To'lov kvitansiyangizni texnik mutaxassisimizga yetkazishimiz uchun tashkilotingizning 9 xonali *STIR (INN)* yoki 14 xonali *JSHSHIR* raqamini yuboring."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        if session.state == "AWAITING_INN":
            session.unclear_count = 0
            session_mgr.save_sessions()
            if getattr(session, "last_intent", None) == "check_monthly":
                intro_line = "Oylik abonent to'lovi holatini tekshirishim uchun tashkilotingizning 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqamini yuboring."
            elif getattr(session, "last_topic", None) == "payment_history":
                intro_line = "To'lovlar tarixini chiqarib berishim uchun tashkilotingizning 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqamini yuboring."
            else:
                intro_line = "Kassa apparatingiz holatini tekshirib berishim uchun tashkilotingizning 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqamini yuboring."
            resp = (
                f"{intro_line}\n\n"
                f"ℹ️ *Ma'lumot uchun:* Tashkilotingiz INN yoki JSHSHIR raqami kassa aparatingiz chiqargan chekning pastki qismida *STIR* deb yozilgan bo'limda ko'rsatilgan bo'ladi."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

        if session.state == "AWAITING_FM":
            # Agar mijoz FM raqami o'rniga boshqa narsa yozsa, uni AWAITING_FM dan chiqaramiz va qayta FM talab qilmaymiz
            session.state = "NORMAL"
            session.unclear_count = 0
            session_mgr.save_sessions()

        # 11. Agar sun'iy intellekt (Gemini AI) muloyim va to'liq javob tayyorlagan bo'lsa:
        if ai_result and ai_result.get("ai_reply"):
            session.unclear_count = 0
            session_mgr.save_sessions()
            self.bot.send_message(chat_id, ai_result["ai_reply"], reply_to_message_id=reply_to_id)
            return

        # Bot vazifasiga kirmaydigan yoki tushunarsiz murojaatlar:
        # Faqat bizning sohamizga (kassa apparat, to'lov, chek va hk) tegishli bo'lsagina istisno tariqasida texnikka ulaymiz:
        session.unclear_count = 0
        session_mgr.save_sessions()
        if self.is_domain_relevant(text, norm_text=norm_text):
            self.notify_technician(
                chat_id, message_id, session, first_name, username, user_id,
                text=text, is_unclear_exception=True
            )
        else:
            resp = (
                "Men faqat online nazorat kassa apparatlari (SmartOne / P3) va uning to'lovlari bo'yicha yordam bera olaman.\n\n"
                "Iltimos, kassa apparatingiz, to'lovlaringiz yoki chek bo'yicha savolingiz bo'lsa yozing yoki apparat ekranidagi xatolikni rasmga olib yuboring."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
        return

    def run(self):
        """Botni ishga tushirish (Long polling)"""
        print("=" * 60)
        print(f"🚀 {config.COMPANY_NAME} Telegram Boti ishga tushdi!")
        print("Telegram guruhda admin qilinganida barcha mijozlarga")
        print("o'z xabarlariga reply tariqasida javob beradi.")
        print("8 soatlik suhbat sessiyalari faol.")
        print("=" * 60)

        # Telegram serveridagi eski kutib qolgan barcha xabarlarni tozalash (drop pending updates)
        try:
            self.bot.api_request("deleteWebhook", {"drop_pending_updates": True})
            print("[POLLING] Telegram serveridagi eski xabarlar navbati tozalandi.")
            self.ensure_clean_menu_button(force_commands=True)
            self._last_menu_guard_ts = time.time()
        except Exception:
            pass

        # Eski xabarlarni tozalash (faqat yangilarini olish)
        updates = self.bot.get_updates(offset=-1, timeout=1)
        if updates.get("ok") and updates["result"]:
            self.bot.offset = updates["result"][-1]["update_id"] + 1

        # Userbot fon monitoring xizmatini ishga tushirish (txkmbot)
        # 'Абонент тулови' guruhidan yangi Excel hisob-kitoblarni avtomatik kanalga forward qilish
        try:
            if not os.environ.get("NO_USERBOT"):
                ofd_bridge.start_background()
        except Exception as e_ub:
            print(f"[USERBOT] Boshlashda xatolik: {e_ub}")

        while True:
            try:
                # 8 soatdan oshgan eski sessiyalarni tozalash
                session_mgr.clean_expired()
                ticket_service.clean_expired()

                # Har 5 daqiqada Telegram menyu tugmasini tekshirish ('Открыть' qaytib chiqmasligi uchun)
                now_ts = time.time()
                if now_ts - self._last_menu_guard_ts >= 300:
                    self._last_menu_guard_ts = now_ts
                    try:
                        mb_res = self.bot.api_request("getChatMenuButton", {})
                        mb_type = (mb_res.get("result") or {}).get("type") if mb_res.get("ok") else None
                        if mb_type and mb_type != "commands":
                            print(f"[MENU_GUARD] Menyu '{mb_type}' ga o'zgargan ekan — 'commands' ga qaytarildi.")
                            self.ensure_clean_menu_button(force_commands=True)
                    except Exception:
                        pass

                updates = self.bot.get_updates(offset=self.bot.offset, timeout=20)
                if not updates.get("ok"):
                    time.sleep(2)
                    continue

                for update in updates.get("result", []):
                    self.bot.offset = update["update_id"] + 1

                    # 1. Telegram kanal posti (yangi fayl yoki tahrirlangan post)
                    channel_post = update.get("channel_post") or update.get("edited_channel_post")
                    if channel_post:
                        self.executor.submit(self._safe_handle_channel_post, channel_post)
                        continue

                    # 2. Guruh yoki shaxsiy chat xabari
                    if "message" in update:
                        self.executor.submit(self._safe_handle_message, update["message"])

                    # 3. Inline tugmalar bosilganda (callback_query)
                    if "callback_query" in update:
                        self.executor.submit(self._safe_handle_callback_query, update["callback_query"])

            except KeyboardInterrupt:
                print("\nBot to'xtatildi.")
                break
            except Exception as e:
                print(f"[EXCEPTION] Asosiy tsiklda xatolik: {e}")
                time.sleep(3)

    def _safe_handle_message(self, message):
        try:
            chat_id = message.get("chat", {}).get("id")
            u_name = message.get("from", {}).get("first_name", "Foydalanuvchi")
            text_preview = (message.get("text") or message.get("caption") or "[Media/Fayl]")[:30]
            print(f"[MSG] Yangi xabar (Chat: {chat_id}, Kimdan: {u_name}): {text_preview}")
            self.handle_message(message)
        except Exception as msg_err:
            print(f"[ERROR] Xabarni ishlashda xatolik: {msg_err}")
        finally:
            self.bot.set_active_session(None)

    def _safe_handle_callback_query(self, callback_query):
        try:
            self.handle_callback_query(callback_query)
        except Exception as cq_err:
            print(f"[ERROR] Callback query ishlashda xatolik: {cq_err}")

    def _safe_handle_channel_post(self, channel_post):
        try:
            self.handle_channel_post(channel_post)
        except Exception as ch_err:
            print(f"[ERROR] Kanal postini qayta ishlashda xatolik: {ch_err}")


if __name__ == "__main__":
    import socket
    import sys
    try:
        _instance_lock_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        _instance_lock_socket.bind(('127.0.0.1', 49153))
        _instance_lock_socket.listen(1)
    except socket.error:
        print("[SINGLE_INSTANCE] ⚠️ bot.py allaqachon orqa fonda ishlab turibdi! Bir vaqtning o'zida ikkita bot ochilishi bloklandi.")
        sys.exit(0)

    engine = MarsBotEngine()
    engine.run()
