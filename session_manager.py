"""
Suhbat sessiyalarini boshqarish moduli (Har bir mijoz uchun 8 soatlik kontekst)
"""
import os
import json
import time
import threading
from datetime import datetime, timedelta
import config

SESSIONS_FILE = os.path.join(config.DATA_DIR, "sessions.json")

class UserSession:
    def __init__(self, user_id, chat_id=None, first_name="", username=""):
        self.user_id = str(user_id)
        self.chat_id = chat_id
        self.first_name = first_name
        self.username = username
        self.created_at = time.time()
        self.last_activity = time.time()
        self.state = "START"  # START, AWAITING_INN, AWAITING_FM, OYLIK_TOZA, ADMIN_BOGLANISH
        self._inn = None
        self.is_reset_fresh = False
        self.org_name = None
        self.oylik_qarz = None
        self.oylik_holat = None  # "qarzdor", "toza"
        self.fm_number = None
        self.fm_holat = None    # "qarzdor", "toza", "tekshirildi"
        self.last_intent = None
        self.last_topic = None
        self.unclear_count = 0
        self.last_photo_file_id = None
        self.last_photo_caption = None
        self.last_photo_text = None
        self.last_msg_id = None
        self.ikpu_video_sent = False
        self.ikpu_error_active = False
        self.offline_limit_error_active = False
        self.pending_receipt = None
        self.history_shown = False
        self.dialog_history = []  # 8 soatlik to'liq suhbat xabarlari (role, text, intent, timestamp)

    @property
    def inn(self):
        return getattr(self, "_inn", None)

    @inn.setter
    def inn(self, val):
        self._inn = val
        if val:
            self.is_reset_fresh = False

    def add_dialog_message(self, role: str, text: str, intent: str = None):
        """Mijoz yoki botning xabarini 8 soatlik suhbat tarixiga qo'shish"""
        if not hasattr(self, "dialog_history") or self.dialog_history is None:
            self.dialog_history = []
        if not text:
            return
        entry = {
            "role": role,  # "user" yoki "bot"
            "text": str(text)[:300],  # xotira va tezlik uchun ixcham saqlash
            "intent": intent,
            "timestamp": time.time()
        }
        self.dialog_history.append(entry)
        # Oxirgi 20 ta xabarni saqlash 8 soatlik dinamik kontekst uchun yetarli
        if len(self.dialog_history) > 20:
            self.dialog_history = self.dialog_history[-20:]

    def get_recent_dialog(self, limit: int = 10) -> list:
        """Oxirgi suhbat xabarlarini olish"""
        if not hasattr(self, "dialog_history") or not self.dialog_history:
            return []
        return self.dialog_history[-limit:]

    def get_dialog_summary(self, limit: int = 6) -> str:
        """AI tahlili uchun 8 soatlik suhbat oqimining qisqacha kontekst matni"""
        history = self.get_recent_dialog(limit)
        if not history:
            return ""
        lines = []
        for h in history:
            role_name = "Mijoz" if h.get("role") == "user" else "Bot"
            lines.append(f"{role_name}: {h.get('text', '')}")
        return "\n".join(lines)

    def reset_for_new_target(self, preserve_photo=False, preserve_fm=False, preserve_inn=False):
        """Mijoz yangi INN yoki yangi FM kiritganda avvalgi suhbat va aparat xotirasini tozalash (agar preserve_photo=True bo'lsa rasm saqlanadi, preserve_fm=True bo'lsa FM va oflayn xatolik saqlanadi, preserve_inn=True bo'lsa INN va tashkilot saqlanadi)"""
        saved_pid = self.last_photo_file_id if preserve_photo else None
        saved_pcap = self.last_photo_caption if preserve_photo else None
        saved_ptxt = self.last_photo_text if preserve_photo else None
        saved_mid = self.last_msg_id if preserve_photo else None
        saved_fm = self.fm_number if preserve_fm else None
        saved_fm_h = self.fm_holat if preserve_fm else None
        saved_off = self.offline_limit_error_active if preserve_fm else False
        saved_inn = self.inn if preserve_inn else None
        saved_org = self.org_name if preserve_inn else None

        self.state = "START"
        self.inn = saved_inn
        self.org_name = saved_org
        self.oylik_qarz = None
        self.oylik_holat = None
        self.fm_number = saved_fm
        self.fm_holat = saved_fm_h
        self.last_intent = None
        self.last_topic = None
        self.unclear_count = 0
        self.last_photo_file_id = saved_pid
        self.last_photo_caption = saved_pcap
        self.last_photo_text = saved_ptxt
        self.last_msg_id = saved_mid
        self.ikpu_video_sent = False
        self.ikpu_error_active = False
        self.offline_limit_error_active = saved_off
        self.pending_receipt = None
        if not preserve_inn:
            self.history_shown = False
            self.dialog_history = []
        self.update_activity()

    def update_activity(self):
        self.last_activity = time.time()

    def is_expired(self, ttl_hours=config.SESSION_TTL_HOURS):
        return (time.time() - self.last_activity) > (ttl_hours * 3600)

    def to_dict(self):
        return {
            "user_id": self.user_id,
            "chat_id": self.chat_id,
            "first_name": self.first_name,
            "username": self.username,
            "created_at": self.created_at,
            "last_activity": self.last_activity,
            "state": self.state,
            "inn": self.inn,
            "org_name": self.org_name,
            "oylik_qarz": self.oylik_qarz,
            "oylik_holat": self.oylik_holat,
            "fm_number": self.fm_number,
            "fm_holat": self.fm_holat,
            "last_intent": self.last_intent,
            "last_topic": getattr(self, "last_topic", None),
            "unclear_count": getattr(self, "unclear_count", 0),
            "last_photo_file_id": getattr(self, "last_photo_file_id", None),
            "last_photo_caption": getattr(self, "last_photo_caption", None),
            "last_msg_id": getattr(self, "last_msg_id", None),
            "ikpu_video_sent": getattr(self, "ikpu_video_sent", False),
            "ikpu_error_active": getattr(self, "ikpu_error_active", False),
            "offline_limit_error_active": getattr(self, "offline_limit_error_active", False),
            "pending_receipt": getattr(self, "pending_receipt", None),
            "history_shown": getattr(self, "history_shown", False),
            "is_reset_fresh": getattr(self, "is_reset_fresh", False),
            "dialog_history": getattr(self, "dialog_history", []),
        }

    @classmethod
    def from_dict(cls, data):
        session = cls(data.get("user_id"), data.get("chat_id"), data.get("first_name", ""), data.get("username", ""))
        session.created_at = data.get("created_at", time.time())
        session.last_activity = data.get("last_activity", time.time())
        session.state = data.get("state", "START")
        session.inn = data.get("inn")
        session.org_name = data.get("org_name")
        session.unclear_count = data.get("unclear_count", 0)
        session.oylik_qarz = data.get("oylik_qarz")
        session.oylik_holat = data.get("oylik_holat")
        session.fm_number = data.get("fm_number")
        session.fm_holat = data.get("fm_holat")
        session.last_intent = data.get("last_intent")
        session.last_topic = data.get("last_topic")
        session.last_photo_file_id = data.get("last_photo_file_id")
        session.last_photo_caption = data.get("last_photo_caption")
        session.last_msg_id = data.get("last_msg_id")
        session.ikpu_video_sent = data.get("ikpu_video_sent", False)
        session.ikpu_error_active = data.get("ikpu_error_active", False)
        session.offline_limit_error_active = data.get("offline_limit_error_active", False)
        session.pending_receipt = data.get("pending_receipt")
        session.history_shown = data.get("history_shown", False)
        session.is_reset_fresh = data.get("is_reset_fresh", False)
        session.dialog_history = data.get("dialog_history", [])
        return session


class SessionManager:
    def __init__(self):
        self.sessions = {}
        self.chat_info = {}
        self._lock = threading.Lock()
        self.load_sessions()

    def get_session(self, user_id, chat_id=None, first_name="", username=""):
        user_key = str(user_id)
        with self._lock:
            session = self.sessions.get(user_key)
            
            # Agar mavjud bo'lmasa yoki 8 soatdan oshgan bo'lsa yangilaymiz
            if not session or session.is_expired():
                session = UserSession(user_id, chat_id, first_name, username)
                self.sessions[user_key] = session
            else:
                session.update_activity()
                if chat_id:
                    session.chat_id = chat_id
                if first_name:
                    session.first_name = first_name
                if username:
                    session.username = username
                    
            self.save_sessions_unlocked()
            return session

    def set_chat_info(self, chat_id, inn=None, org_name=None, fm_number=None):
        """Guruh yoki shaxsiy chat bo'yicha INN va FM ma'lumotlarini 8 soatlik umumiy xotirada saqlash"""
        if not chat_id:
            return
        cid_key = str(chat_id)
        with self._lock:
            info = self.chat_info.get(cid_key) or {}
            if inn:
                info["inn"] = str(inn).strip()
            if org_name:
                info["org_name"] = org_name
            if fm_number:
                info["fm_number"] = str(fm_number).strip()
            info["timestamp"] = time.time()
            self.chat_info[cid_key] = info
            self.save_sessions_unlocked()

    def get_chat_info(self, chat_id):
        """Chat (guruh yoki shaxsiy) xotirasidagi ma'lumotlarni olish (8 soatgacha)"""
        if not chat_id:
            return {}
        cid_key = str(chat_id)
        with self._lock:
            info = self.chat_info.get(cid_key)
            if not info:
                return {}
            # 8 soatlik tekshiruv
            if (time.time() - info.get("timestamp", 0)) > (config.SESSION_TTL_HOURS * 3600):
                del self.chat_info[cid_key]
                self.save_sessions_unlocked()
                return {}
            return dict(info)

    def reset_session(self, user_id, chat_id=None):
        """Foydalanuvchi va chat xotirasidagi barcha ma'lumotlarni (sessiya, INN, FM, tashkilot nomi) butunlay tozalash"""
        user_key = str(user_id) if user_id else None
        with self._lock:
            if user_key:
                self.sessions.pop(user_key, None)
                self.chat_info.pop(user_key, None)
            if chat_id:
                cid_key = str(chat_id)
                self.sessions.pop(cid_key, None)
                self.chat_info.pop(cid_key, None)
        self.save_sessions()

    def clean_expired(self):
        with self._lock:
            now = time.time()
            ttl_sec = config.SESSION_TTL_HOURS * 3600

            expired_keys = [k for k, s in self.sessions.items() if s.is_expired()]
            for k in expired_keys:
                del self.sessions[k]

            expired_chat_keys = [
                k for k, ci in self.chat_info.items()
                if (now - ci.get("timestamp", 0)) > ttl_sec
            ]
            for k in expired_chat_keys:
                del self.chat_info[k]

            if expired_keys or expired_chat_keys:
                self.save_sessions_unlocked()

    def reset_all(self):
        with self._lock:
            self.sessions = {}
            self.chat_info = {}
            self.save_sessions_unlocked()
            print("[SESSIONS] Barcha sessiyalar to'liq tozalandi.")

    def save_sessions_unlocked(self):
        try:
            os.makedirs(os.path.dirname(SESSIONS_FILE), exist_ok=True)
            payload = {
                "sessions": {k: s.to_dict() for k, s in self.sessions.items()},
                "chat_info": self.chat_info
            }
            with open(SESSIONS_FILE, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[ERROR] Sessiyani saqlashda xatolik: {e}")

    def save_sessions(self):
        with self._lock:
            self.save_sessions_unlocked()

    def load_sessions(self):
        if not os.path.exists(SESSIONS_FILE):
            return
        try:
            with open(SESSIONS_FILE, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
                
                # Yangi format: {"sessions": {...}, "chat_info": {...}}
                if isinstance(data, dict) and ("sessions" in data or "chat_info" in data):
                    sessions_data = data.get("sessions", {})
                    self.chat_info = data.get("chat_info", {})
                else:
                    sessions_data = data
                    self.chat_info = {}

                for k, v in sessions_data.items():
                    sess = UserSession.from_dict(v)
                    if not sess.is_expired():
                        self.sessions[k] = sess
        except Exception as e:
            print(f"[ERROR] Sessiyalarni yuklashda xatolik: {e}")

# Global sessiya menejeri
session_mgr = SessionManager()
