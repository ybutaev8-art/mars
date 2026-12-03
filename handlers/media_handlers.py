"""
Media va video qo'llanmalarni yuborish handlerlari.
"""
import os
import json
import config

MEDIA_CACHE_FILE = os.path.join(config.DATA_DIR, "media_cache.json")


def load_media_cache():
    if os.path.exists(MEDIA_CACHE_FILE):
        try:
            with open(MEDIA_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[CACHE] Media cache o'qishda xatolik: {e}")
    return {}


def save_media_cache(cache):
    try:
        with open(MEDIA_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[CACHE] Media cache saqlashda xatolik: {e}")


class MediaHandlersMixin:
    def send_download_receipt_guide(self, chat_id, reply_to_id=None, is_invalid_screen=False):
        """Click dasturida to'lov kvitansiyasini yuklab olish videosini (post 151) yuborish"""
        channel_id = getattr(config, "MATERIALS_CHANNEL_ID", -1001641871516)
        video_msg_id = 151

        if is_invalid_screen:
            resp_invalid = (
                "🧾 *Siz yuborgan rasm rasmiy to'lov kvitansiyasi emas, balki to'lov tafsilotlari (ekran skrinshoti yoki rekvizit) hisoblanadi.*\n\n"
                "To'lovni kassa apparatingizga to'liq qabul qilishimiz uchun rasmiy to'lov kvitansiyasi kerak bo'ladi.\n\n"
                "Iltimos, quyidagi video qo'llanmada ko'rsatilgandek ilovangizdan kvitansiyani yuklab olib botga yuboring 👇"
            )
            self.bot.send_message(chat_id, resp_invalid, reply_to_message_id=reply_to_id)

        sent = False
        try:
            # Post 151 ni asl holida mijozga nusxalash (kanalning o'z asl sarlavhasi bilan, ortiqcha takroriy xabarsiz)
            res = self.bot.copy_message(chat_id, from_chat_id=channel_id, message_id=video_msg_id, reply_to_message_id=reply_to_id)
            if res.get("ok"):
                sent = True
        except Exception as e:
            print(f"[GUIDE_151] copy_message xatolik: {e}")

        if not sent:
            try:
                # Forward orqali urinish
                fwd = self.bot.forward_message(chat_id, from_chat_id=channel_id, message_id=video_msg_id)
                if fwd.get("ok"):
                    sent = True
            except Exception as e_fwd:
                print(f"[GUIDE_151] forward_message xatolik: {e_fwd}")

        if not sent:
            # Faqat video yuborilmagan taqdirdagina havola matni yuboriladi
            self.bot.send_message(
                chat_id,
                "📹 [Click dasturida to'lov kvitansiyasini yuklab olish bo'yicha video qo'llanma](https://t.me/POS_Terminal_UzSmart_Bank/151)",
                reply_to_message_id=reply_to_id
            )

    def send_monthly_payment_media(self, chat_id, reply_to_id=None):
        """Oylik to'lov rekviziti va video qo'llanmasini (@POS_Terminal_UzSmart_Bank post 148 va 85) mijozga yuborish"""
        cache = load_media_cache()
        channel_id = getattr(config, "MATERIALS_CHANNEL_ID", -1001641871516)
        # Oylik abonent to'lash videosi doimo post 148, rekvizit doimo post 85
        oylik_vid = cache.get("oylik_video_msg_id") or 148
        if oylik_vid == 151:
            oylik_vid = 148
        oylik_rek = cache.get("oylik_rekvizit_msg_id") or 85
        if oylik_rek in [50, 0, None]:
            oylik_rek = 85
        post_ids = [oylik_vid, oylik_rek]
        seen = set()
        unique_post_ids = [x for x in post_ids if not (x in seen or seen.add(x))]

        sent_any = False
        for msg_id in unique_post_ids:
            try:
                res = self.bot.copy_message(chat_id, from_chat_id=channel_id, message_id=msg_id, reply_to_message_id=reply_to_id)
                if res.get("ok"):
                    sent_any = True
                else:
                    fwd_res = self.bot.forward_message(chat_id, from_chat_id=channel_id, message_id=msg_id)
                    if fwd_res.get("ok"):
                        sent_any = True
            except Exception as e:
                print(f"[MEDIA] Post #{msg_id} yuborishda xatolik: {e}")

        if not sent_any:
            resp_text = (
                f"{config.REKVIZIT_OYLIK}\n\n"
                f"📹 *Oylik to'lov video qo'llanmasi:* https://t.me/POS_Terminal_UzSmart_Bank/148"
            )
            self.bot.send_message(chat_id, resp_text, reply_to_message_id=reply_to_id)

    def send_yearly_payment_media(self, chat_id, reply_to_id=None):
        """Yillik to'lov rekviziti va video qo'llanmasini yangi kanaldan (@POS_Terminal_UzSmart_Bank) mijozga yuborish"""
        cache = load_media_cache()
        channel_id = getattr(config, "MATERIALS_CHANNEL_ID", -1001641871516)
        # @POS_Terminal_UzSmart_Bank kanalidan: post 145 (yillik fiskal modul to'lovi videosi), post 34 (rekvizit)
        post_ids = [cache.get("yillik_video_msg_id") or 145, cache.get("yillik_rekvizit_msg_id") or 34]
        seen = set()
        unique_post_ids = [x for x in post_ids if not (x in seen or seen.add(x))]

        sent_any = False
        for msg_id in unique_post_ids:
            try:
                res = self.bot.copy_message(chat_id, from_chat_id=channel_id, message_id=msg_id, reply_to_message_id=reply_to_id)
                if res.get("ok"):
                    sent_any = True
                else:
                    fwd_res = self.bot.forward_message(chat_id, from_chat_id=channel_id, message_id=msg_id)
                    if fwd_res.get("ok"):
                        sent_any = True
            except Exception as e:
                print(f"[MEDIA] Yillik post #{msg_id} yuborishda xatolik: {e}")

        if not sent_any:
            resp = (
                f"📹 *Yillik Fiskal Modul to'lovini to'lash bo'yicha video darslik:*\n"
                f"{config.VIDEO_YILLIK_URL}\n\n"
                f"{config.REKVIZIT_YILLIK}"
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)

    def send_ikpu_solution_media(self, chat_id, reply_to_id=None):
        """IKPU xatoligi bo'yicha video qo'llanmani (post #138 - ma'lumotlarni yuklash) mijozga reply qilib yuborish"""
        cache = load_media_cache()
        channel_id = cache.get("channel_id") or getattr(config, "MATERIALS_CHANNEL_ID", -1001641871516)
        post_id = cache.get("ikpu_video_msg_id") or 138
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
            print(f"[IKPU_MEDIA] Video #{post_id} yuborishda xatolik: {e}")

        resp_text = (
            f"⚠️ *Kassa apparatingizda 'Проверка кода ИКПУ устарела' (IKPU kodi eskirgan) xatoligi yuz bergan.*\n\n"
            f"📹 Ushbu xatolikni bartaraf etish uchun yuqoridagi video qo'llanmada ko'rsatilganidek **kassa apparatiga ma'lumotlarni (IKPU bazasini) qayta yuklang**.\n\n"
            f"ℹ️ *Eslatma:* Agar ma'lumotlarni yuklaganingizdan keyin ham xatolik bartaraf bo'lmasa yoki yordam kerak bo'lsa, xabar qoldiring — sizni darhol mas'ul texnik mutaxassisimizga ulaymiz."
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

