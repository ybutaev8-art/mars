"""
Telegram Bot API mijozi (urllib asosida).
"""
import os
import json
import threading
import urllib.request
import urllib.parse
import uuid
import config
from session_manager import session_mgr


class TelegramBot:
    def __init__(self, token=config.BOT_TOKEN):
        self.token = token
        self.api_url = f"https://api.telegram.org/bot{self.token}"
        self.offset = 0
        self._tl = threading.local()

    def set_active_session(self, session):
        """Joriy oqim uchun faol mijoz sessiyasini bog'lash (bot javoblarini suhbat tarixiga yozish uchun)"""
        self._tl.session = session

    def api_request(self, method, data=None):
        """Telegram Bot API so'rov yuborish"""
        url = f"{self.api_url}/{method}"
        try:
            if data:
                json_data = json.dumps(data).encode("utf-8")
                req = urllib.request.Request(
                    url, 
                    data=json_data, 
                    headers={"Content-Type": "application/json"}
                )
            else:
                req = urllib.request.Request(url)

            with urllib.request.urlopen(req, timeout=35) as response:
                result = json.loads(response.read().decode("utf-8"))
                return result
        except Exception as e:
            # Kutubxona ulanish xatolari yoki timeout
            return {"ok": False, "error": str(e)}

    def send_message(self, chat_id, text, reply_to_message_id=None, parse_mode="Markdown", reply_markup=None):
        """Xabar yuborish (reply_to_message_id bilan mijozga belgilab javob yozish)"""
        payload = {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": True
        }
        if reply_to_message_id:
            payload["reply_to_message_id"] = reply_to_message_id
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if reply_markup:
            payload["reply_markup"] = reply_markup

        res = self.api_request("sendMessage", payload)
        # Agar Markdown formatlashda yoki reply_to da xatolik yuz bersa
        if not res.get("ok"):
            if reply_to_message_id:
                payload.pop("reply_to_message_id", None)
                res = self.api_request("sendMessage", payload)
            if not res.get("ok") and parse_mode:
                payload.pop("parse_mode", None)
                res = self.api_request("sendMessage", payload)
        if res.get("ok") and text:
            sess = getattr(self._tl, "session", None)
            if sess and str(chat_id) in [str(getattr(sess, "chat_id", "")), str(getattr(sess, "user_id", ""))]:
                hist = getattr(sess, "dialog_history", None) or []
                snippet = str(text)[:300]
                if not hist or not (hist[-1].get("role") == "bot" and hist[-1].get("text") == snippet):
                    sess.add_dialog_message("bot", text)
                    session_mgr.save_sessions()
        return res

    def edit_message_text(self, chat_id, message_id, text, parse_mode="Markdown", reply_markup=None):
        """Xabar matnini tahrirlash"""
        payload = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "disable_web_page_preview": True
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if reply_markup:
            payload["reply_markup"] = reply_markup
        res = self.api_request("editMessageText", payload)
        if not res.get("ok") and parse_mode:
            payload.pop("parse_mode", None)
            res = self.api_request("editMessageText", payload)
        return res

    def edit_message_caption(self, chat_id, message_id, caption, parse_mode="Markdown", reply_markup=None):
        """Rasm yoki media xabar sarlavhasi (caption)ni tahrirlash"""
        payload = {
            "chat_id": chat_id,
            "message_id": message_id,
            "caption": caption
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if reply_markup:
            payload["reply_markup"] = reply_markup
        res = self.api_request("editMessageCaption", payload)
        if not res.get("ok") and parse_mode:
            payload.pop("parse_mode", None)
            res = self.api_request("editMessageCaption", payload)
        return res

    def edit_ticket_card(self, chat_id, message_id, new_content, is_photo=False, reply_markup=None):
        """Murojaat kartochkasini tahrirlash (photo caption yoki text orqali)"""
        if is_photo:
            res = self.edit_message_caption(chat_id, message_id, new_content, reply_markup=reply_markup)
            if res.get("ok"):
                return res
            return self.edit_message_text(chat_id, message_id, new_content, reply_markup=reply_markup)
        else:
            res = self.edit_message_text(chat_id, message_id, new_content, reply_markup=reply_markup)
            if res.get("ok"):
                return res
            return self.edit_message_caption(chat_id, message_id, new_content, reply_markup=reply_markup)

    def delete_message(self, chat_id, message_id):
        """Xabarni o'chirish"""
        return self.api_request("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

    def answer_callback_query(self, callback_query_id, text=None, show_alert=False):
        """Callback query ga javob berish (loading aylanmasini to'xtatish)"""
        payload = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text
        if show_alert:
            payload["show_alert"] = show_alert
        return self.api_request("answerCallbackQuery", payload)

    def send_photo(self, chat_id, photo, caption=None, reply_to_message_id=None, parse_mode="Markdown", reply_markup=None):
        """Rasm yuborish (file_id yoki mahalliy fayl orqali)"""
        # 1. Agar photo file_id yoki URL bo'lsa
        if isinstance(photo, str) and (not os.path.isfile(photo)):
            payload = {
                "chat_id": chat_id,
                "photo": photo
            }
            if caption:
                payload["caption"] = caption
            if reply_to_message_id:
                payload["reply_to_message_id"] = reply_to_message_id
            if parse_mode:
                payload["parse_mode"] = parse_mode
            if reply_markup:
                payload["reply_markup"] = reply_markup
            res = self.api_request("sendPhoto", payload)
            if not res.get("ok"):
                if reply_to_message_id:
                    payload.pop("reply_to_message_id", None)
                    res = self.api_request("sendPhoto", payload)
                if not res.get("ok") and parse_mode:
                    payload.pop("parse_mode", None)
                    res = self.api_request("sendPhoto", payload)
            return res

        # 2. Agar photo mahalliy fayl yo'li bo'lsa, multipart orqali yuklash
        if os.path.isfile(photo):
            try:
                boundary = uuid.uuid4().hex
                body = bytearray()
                body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'.encode('utf-8'))
                if caption:
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'.encode('utf-8'))
                if reply_to_message_id:
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="reply_to_message_id"\r\n\r\n{reply_to_message_id}\r\n'.encode('utf-8'))
                if parse_mode:
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="parse_mode"\r\n\r\n{parse_mode}\r\n'.encode('utf-8'))
                if reply_markup:
                    rm_json = json.dumps(reply_markup) if not isinstance(reply_markup, str) else reply_markup
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="reply_markup"\r\n\r\n{rm_json}\r\n'.encode('utf-8'))
                with open(photo, 'rb') as f:
                    content_bytes = f.read()
                filename = os.path.basename(photo)
                body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="{filename}"\r\nContent-Type: image/png\r\n\r\n'.encode('utf-8'))
                body.extend(content_bytes)
                body.extend(f'\r\n--{boundary}--\r\n'.encode('utf-8'))

                req = urllib.request.Request(
                    f"{self.api_url}/sendPhoto",
                    data=bytes(body),
                    headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
                )
                with urllib.request.urlopen(req, timeout=35) as resp:
                    return json.loads(resp.read().decode('utf-8'))
            except Exception as e:
                return {"ok": False, "error": str(e)}
        return {"ok": False, "error": "Invalid photo"}

    def send_document(self, chat_id, document, caption=None, reply_to_message_id=None, parse_mode="Markdown", reply_markup=None):
        """Hujjat (PDF yoki fayl) yuborish (file_id yoki mahalliy fayl orqali)"""
        if isinstance(document, str) and (not os.path.isfile(document)):
            payload = {
                "chat_id": chat_id,
                "document": document
            }
            if caption:
                payload["caption"] = caption
            if reply_to_message_id:
                payload["reply_to_message_id"] = reply_to_message_id
            if parse_mode:
                payload["parse_mode"] = parse_mode
            if reply_markup:
                payload["reply_markup"] = reply_markup
            res = self.api_request("sendDocument", payload)
            if not res.get("ok"):
                if reply_to_message_id:
                    payload.pop("reply_to_message_id", None)
                    res = self.api_request("sendDocument", payload)
                if not res.get("ok") and parse_mode:
                    payload.pop("parse_mode", None)
                    res = self.api_request("sendDocument", payload)
            return res

        if os.path.isfile(document):
            try:
                boundary = uuid.uuid4().hex
                body = bytearray()
                body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'.encode('utf-8'))
                if caption:
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'.encode('utf-8'))
                if reply_to_message_id:
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="reply_to_message_id"\r\n\r\n{reply_to_message_id}\r\n'.encode('utf-8'))
                if parse_mode:
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="parse_mode"\r\n\r\n{parse_mode}\r\n'.encode('utf-8'))
                if reply_markup:
                    rm_json = json.dumps(reply_markup) if not isinstance(reply_markup, str) else reply_markup
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="reply_markup"\r\n\r\n{rm_json}\r\n'.encode('utf-8'))
                with open(document, 'rb') as f:
                    content_bytes = f.read()
                filename = os.path.basename(document)
                body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode('utf-8'))
                body.extend(content_bytes)
                body.extend(f'\r\n--{boundary}--\r\n'.encode('utf-8'))

                req = urllib.request.Request(
                    f"{self.api_url}/sendDocument",
                    data=bytes(body),
                    headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
                )
                with urllib.request.urlopen(req, timeout=35) as resp:
                    return json.loads(resp.read().decode('utf-8'))
            except Exception as e:
                return {"ok": False, "error": str(e)}
        return {"ok": False, "error": "Invalid document"}

    def send_video(self, chat_id, video, caption=None, reply_to_message_id=None, parse_mode="Markdown", reply_markup=None):
        """Video yoki animatsiya (GIF) yuborish"""
        payload = {
            "chat_id": chat_id,
            "video": video
        }
        if caption:
            payload["caption"] = caption
        if reply_to_message_id:
            payload["reply_to_message_id"] = reply_to_message_id
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if reply_markup:
            payload["reply_markup"] = reply_markup
        res = self.api_request("sendVideo", payload)
        if not res.get("ok"):
            if reply_to_message_id:
                payload.pop("reply_to_message_id", None)
                res = self.api_request("sendVideo", payload)
            if not res.get("ok"):
                payload["animation"] = payload.pop("video")
                res = self.api_request("sendAnimation", payload)
        return res

    def send_location(self, chat_id, latitude, longitude, reply_to_message_id=None):
        """Telegram orqali xaritadagi lokatsiyani (GPS koordinatalar) yuborish"""
        payload = {
            "chat_id": chat_id,
            "latitude": latitude,
            "longitude": longitude
        }
        if reply_to_message_id:
            payload["reply_to_message_id"] = reply_to_message_id
        res = self.api_request("sendLocation", payload)
        if not res.get("ok") and reply_to_message_id:
            payload.pop("reply_to_message_id", None)
            res = self.api_request("sendLocation", payload)
        return res

    def send_venue(self, chat_id, latitude, longitude, title, address, reply_to_message_id=None):
        """Telegram orqali nom va manzil bilan joylashuv (venue) yuborish"""
        payload = {
            "chat_id": chat_id,
            "latitude": latitude,
            "longitude": longitude,
            "title": title,
            "address": address
        }
        if reply_to_message_id:
            payload["reply_to_message_id"] = reply_to_message_id
        res = self.api_request("sendVenue", payload)
        if not res.get("ok") and reply_to_message_id:
            payload.pop("reply_to_message_id", None)
            res = self.api_request("sendVenue", payload)
        return res

    def copy_message(self, chat_id, from_chat_id, message_id, caption=None, reply_to_message_id=None, parse_mode=None):
        """Xabarni kanaldan yoki chatdan nusxalab, mijozning xabariga reply (javob tariqasida) qilib yuborish"""
        payload = {
            "chat_id": chat_id,
            "from_chat_id": from_chat_id,
            "message_id": message_id
        }
        if reply_to_message_id:
            payload["reply_to_message_id"] = reply_to_message_id
        if caption:
            payload["caption"] = caption
        if parse_mode:
            payload["parse_mode"] = parse_mode
        res = self.api_request("copyMessage", payload)
        # Agar reply_to_message_id xatolik bersa (masalan xabar o'chirilgan bo'lsa), unsiz qayta urinamiz
        if not res.get("ok") and reply_to_message_id:
            payload.pop("reply_to_message_id", None)
            res = self.api_request("copyMessage", payload)
        return res

    def forward_message(self, chat_id, from_chat_id, message_id):
        """Xabarni kanaldan yoki boshqa chatdan to'g'ridan-to'g'ri uzatish (Forward) qilib yuborish"""
        payload = {
            "chat_id": chat_id,
            "from_chat_id": from_chat_id,
            "message_id": message_id
        }
        return self.api_request("forwardMessage", payload)

    def get_updates(self, offset=None, timeout=25):
        """Yangi xabarlarni qabul qilish (Guruh xabarlari, Kanal postlari va Callback query)"""
        params = {
            "timeout": timeout,
            "allowed_updates": ["message", "edited_message", "channel_post", "edited_channel_post", "callback_query"]
        }
        if offset is not None:
            params["offset"] = offset
        return self.api_request("getUpdates", params)

    def download_file(self, file_id, dest_path):
        """Telegramdan fayl yuklab olish (masalan yangi Excel fayl)"""
        file_info = self.api_request("getFile", {"file_id": file_id})
        if file_info.get("ok"):
            file_path = file_info["result"]["file_path"]
            download_url = f"https://api.telegram.org/file/bot{self.token}/{file_path}"
            urllib.request.urlretrieve(download_url, dest_path)
            return True
        return False

