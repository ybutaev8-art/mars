"""
Telegram tugma (callback_query) va kanal postlari (channel_post) handlerlari.
"""
import os
import time
import config
from session_manager import session_mgr
from excel_service import excel_service
from ticket_service import ticket_service
from handlers.media_handlers import load_media_cache, save_media_cache


class CallbackHandlersMixin:
    def handle_channel_post(self, post):
        """Telegram kanalga tashlangan yangi hisob-kitob jadvallari, video va rasmlarni avtomatik qabul qilish"""
        chat_id = post["chat"]["id"]
        chat_title = post["chat"].get("title", "Telegram Kanal")
        cache = load_media_cache()

        # 1. Yangi hisob-kitob jadvali (Excel/CSV fayl)
        if "document" in post:
            doc = post["document"]
            file_name = doc.get("file_name", "").lower()
            if file_name.endswith(".xlsx") or file_name.endswith(".csv") or file_name.endswith(".xls"):
                timestamp = int(time.time())
                temp_path = os.path.join(config.DATA_DIR, f"channel_{timestamp}_{file_name}")
                print(f"[KANAL] 📥 Yangi hisob-kitob jadvali qabul qilindi: {file_name} (Kanal: '{chat_title}')")
                
                if self.bot.download_file(doc["file_id"], temp_path):
                    count = excel_service.update_excel_file(temp_path)
                    print(f"[KANAL] ✅ Baza muvaffaqiyatli yangilandi! Jami: {count} ta tashkilot ma'lumotlari yuklandi.")
                    try:
                        self.bot.send_message(
                            chat_id, 
                            f"✅ *Oylik abonent hisob-kitob jadvali muvaffaqiyatli yangilandi!*\n\n"
                            f"📁 Fayl: `{file_name}`\n"
                            f"👥 Bazadagi jami tashkilotlar: *{count} ta*\n"
                            f"🤖 Bot endi aynan ushbu yangi hisob-kitob bo'yicha mijozlarga javob beradi."
                        )
                    except Exception:
                        pass
                else:
                    print(f"[KANAL] ❌ Faylni yuklab olishda xatolik yuz berdi: {file_name}")

        # 2. Yangi Video yoki animatsiya (Qo'llanmalar va darsliklar)
        # Faqat rasmiy qo'llanmalar kanali (@POS_Terminal_UzSmart_Bank) dan bo'lsa qabul qilinadi
        is_materials_channel = (
            chat_id == config.MATERIALS_CHANNEL_ID or 
            post.get("chat", {}).get("username") == "POS_Terminal_UzSmart_Bank"
        )

        if is_materials_channel and ("video" in post or "animation" in post):
            media_obj = post.get("video") or post.get("animation")
            file_id = media_obj.get("file_id")
            caption = (post.get("caption", "") or "").strip()
            c_low = caption.lower()
            cache["channel_id"] = config.MATERIALS_CHANNEL_ID
            mid = post["message_id"]

            if any(k in c_low for k in ["kvitansiya", "kvitansa", "tasdiqlangandan", "yuklab olish", "yuklash"]) or mid == 151:
                cache["receipt_download_video_msg_id"] = mid
                cache["receipt_download_video_file_id"] = file_id
                print(f"[KANAL] 🎬 Kvitansiya yuklash video qo'llanmasi post ID #{mid} saqlandi!")
            elif any(k in c_low for k in ["yillik", "fiskal modul", "feskal modul", "ofd"]) or mid == 145:
                cache["yillik_video_msg_id"] = mid
                cache["yillik_video_file_id"] = file_id
                print(f"[KANAL] 🎬 Yillik to'lov video qo'llanmasi post ID #{mid} saqlandi!")
            elif any(k in c_low for k in ["sana", "vaqt", "soat"]) or mid == 141:
                cache["clock_video_msg_id"] = mid
                print(f"[KANAL] 🎬 Soat / sana sozlash video qo'llanmasi post ID #{mid} saqlandi!")
            elif any(k in c_low for k in ["ikpu", "mxik", "o'lchov", "olchov", "dastur"]) or mid == 126:
                cache["ikpu_video_msg_id"] = mid
                print(f"[KANAL] 🎬 IKPU / dastur video qo'llanmasi post ID #{mid} saqlandi!")
            elif any(k in c_low for k in ["oylik", "abanit", "abonent", "100 000", "100000"]) or mid == 148:
                cache["oylik_video_msg_id"] = 148 if mid == 148 else mid
                cache["oylik_video_file_id"] = file_id
                cache["oylik_video_caption"] = caption or config.VIDEO_OYLIK_CAPTION
                print(f"[KANAL] 🎬 Oylik to'lov video qo'llanmasi post ID #{mid} saqlandi!")
            else:
                print(f"[KANAL] ℹ️ Boshqa video post #{mid} keldi.")
            save_media_cache(cache)

        # 3. Yangi Rasm yoki Matn (Click rekvizit rasmi / matni)
        # Faqat rasmiy qo'llanmalar kanali (@POS_Terminal_UzSmart_Bank) dan bo'lsa va rekvizitga oid bo'lsa qabul qilinadi
        if is_materials_channel and ("photo" in post or "text" in post):
            caption = (post.get("caption", "") or post.get("text", "")).strip()
            c_low = caption.lower()
            cache["channel_id"] = config.MATERIALS_CHANNEL_ID
            mid = post["message_id"]
            if any(k in c_low for k in ["inn", "jshshir", "chek"]):
                cache["inn_jshshir_msg_id"] = mid
                save_media_cache(cache)
                print(f"[KANAL] 🖼 Post ID #{mid} INN/JSHSHIR namunasi sifatida saqlandi!")
            elif any(k in c_low for k in ["abanet", "abonent", "oylik", "20208000800208044003", "mars elektron", "clik", "click"]) or mid == 85:
                cache["oylik_rekvizit_msg_id"] = mid
                if "photo" in post:
                    photo_arr = post.get("photo", [])
                    if photo_arr:
                        cache["oylik_photo_file_id"] = photo_arr[-1]["file_id"]
                cache["oylik_photo_caption"] = caption or config.REKVIZIT_OYLIK
                save_media_cache(cache)
                print(f"[KANAL] 🖼 Post ID #{mid} oylik rekvizit sifatida saqlandi!")
            elif any(k in c_low for k in ["yillik", "fiskal modul", "yangi texnologiyalar", "20210000100431200010"]) or mid == 34:
                cache["yillik_rekvizit_msg_id"] = mid
                save_media_cache(cache)
                print(f"[KANAL] 🖼 Post ID #{mid} yillik rekvizit sifatida saqlandi!")

    def handle_callback_query(self, callback_query):
        """Inline tugmalar bosilganda qayta ishlash"""
        cq_id = callback_query.get("id")
        data = callback_query.get("data", "")
        message = callback_query.get("message", {})
        chat_id = message.get("chat", {}).get("id")
        message_id = message.get("message_id")
        from_user = callback_query.get("from", {})
        user_id = from_user.get("id")

        if not chat_id:
            return

        # 0.0. Murojaatni qabul qilish (Texnik tomonidan)
        if data.startswith("claim_ticket_"):
            target_uid = data.replace("claim_ticket_", "")
            ticket = ticket_service.find_ticket_by_user_id(target_uid)
            if not ticket:
                self.bot.answer_callback_query(cq_id, "⚠️ Murojaat topilmadi!", show_alert=True)
                return

            claimed_by = ticket.get("claimed_by")
            tech_name = from_user.get("first_name", "") + (" " + from_user.get("last_name", "") if from_user.get("last_name") else "")
            tech_name = tech_name.strip() or f"Texnik {user_id}"
            tech_username = from_user.get("username", "")

            if claimed_by:
                c_name = claimed_by.get("name", "Boshqa texnik")
                self.bot.answer_callback_query(cq_id, f"⚠️ Ushbu murojaatni allaqachon {c_name} qabul qilgan!", show_alert=True)
                return

            # Qabul qilish
            ticket["claimed_by"] = {
                "user_id": user_id,
                "name": tech_name,
                "username": tech_username,
                "time": time.time()
            }
            ticket_service.save_tickets()

            # Kanal postini tahrirlash:
            chan_id = config.TECHNICIAN_CHANNEL_ID
            chan_msg_id = ticket.get("channel_message_id")
            if chan_id and chan_msg_id:
                updated_text = ticket_service.format_channel_card(ticket)
                new_kb = ticket_service.get_channel_keyboard(ticket)
                is_photo = ticket.get("is_photo", False)
                self.bot.edit_ticket_card(chan_id, chan_msg_id, updated_text, is_photo=is_photo, reply_markup=new_kb)

            self.bot.answer_callback_query(cq_id, "✅ Murojaat sizga biriktirildi!\n'💬 Fikr bildirish' tugmasini bosib mijozga javob yozing.", show_alert=True)

            # Mijozga xabar berish
            if not ticket.get("accept_notified"):
                ticket["accept_notified"] = True
                try:
                    self.bot.send_message(
                        target_uid,
                        "👨‍💻 *Murojaatingizni mas'ul texnik mutaxassisimiz qabul qildi, tez orada javob yozadi!*"
                    )
                except Exception:
                    pass
                ticket_service.save_tickets()

            # Muhokama guruhiga bildirishnoma
            disc_id = ticket.get("group_discussion_id")
            if disc_id and config.DISCUSSION_GROUP_ID:
                try:
                    u_tag = f"@{tech_username}" if tech_username else tech_name
                    self.bot.send_message(
                        config.DISCUSSION_GROUP_ID,
                        f"👨‍💻 *Murojaatni texnik mutaxassis {u_tag} qabul qildi.*\n"
                        f"Mijoz bilan shu yerda sharhlar orqali muloqot qilishingiz mumkin 👇",
                        reply_to_message_id=disc_id
                    )
                except Exception:
                    pass
            return

        if data.startswith("claimed_info_"):
            target_uid = data.replace("claimed_info_", "")
            ticket = ticket_service.find_ticket_by_user_id(target_uid)
            c_name = ticket.get("claimed_by", {}).get("name", "Texnik") if ticket else "Texnik"
            self.bot.answer_callback_query(cq_id, f"ℹ️ Ushbu murojaatni {c_name} qabul qilgan va hozirda xizmat ko'rsatmoqda.", show_alert=True)
            return

        self.bot.answer_callback_query(cq_id)
        session = session_mgr.get_session(user_id) if user_id else None

        # Bot o'z xabariga reply qilmasligi uchun mijozning asl xabariga reply qilamiz
        reply_target_id = message.get("reply_to_message", {}).get("message_id") or message_id

        # 0. Texnik uchun murojaat va medialar tarixi (Telegraph Instant View)
        if data.startswith("view_history_"):
            target_uid = data.replace("view_history_", "")
            ticket = ticket_service.find_ticket_by_user_id(target_uid)
            if ticket:
                tg_url = ticket.get("telegraph_url")
                if not tg_url:
                    from telegraph_service import telegraph_service
                    tg_url = telegraph_service.create_or_update_ticket_page(ticket)
                    ticket["telegraph_url"] = tg_url
                    ticket_service.save_tickets()
                resp = (
                    f"📂 *Murojaat va medialar to'liq tarixi:*\n\n"
                    f"🌐 [Instant View oynasida ochish]({tg_url})\n\n"
                    f"{ticket_service.format_card(ticket)}"
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=message_id)
            return

        # 1. To'lovlar tarixi
        if data.startswith("action_history_") or data == "action_history":
            inn = data.replace("action_history_", "").strip() if data.startswith("action_history_") else None
            if not inn or inn == "None":
                inn = self.resolve_inn(session, text="", message=message, chat_id=chat_id, user_id=user_id)
            if inn:
                info = excel_service.find_by_identifier(inn)
                if info:
                    if session:
                        session.inn = inn
                        session.org_name = info.get("org_name")
                        session.state = "NORMAL"
                        session_mgr.save_sessions()
                    if chat_id:
                        session_mgr.set_chat_info(chat_id, inn=inn, org_name=info.get("org_name"))
                    resp = excel_service.get_payment_history_text(info)
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_target_id)
                    return
            resp = (
                "Yil davomida qaysi oylar uchun qancha to'lov qilinganligini tekshirish uchun "
                "tashkilotingizning INN yoki JSHSHIR raqamini yuboring.\n\n"
                "ℹ️ *Ma'lumot uchun:* Tashkilotingiz INN yoki JSHSHIR raqami aparatingiz chiqargan chekda *STIR* deb yozilgan bo'limida ko'rsatilgan."
            )
            if session:
                session.state = "AWAITING_INN_HISTORY"
                session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_target_id)
            return

        # 2. Yillik fiskal modul to'lovini tekshirish
        if data.startswith("action_check_yearly_") or data == "action_check_yearly":
            passed_inn = data.replace("action_check_yearly_", "").strip() if data.startswith("action_check_yearly_") else None
            inn_to_use = passed_inn if (passed_inn and passed_inn != "None") else self.resolve_inn(session, message=message, chat_id=chat_id, user_id=user_id)

            fm_to_use = getattr(session, "fm_number", None) if session else None
            if not fm_to_use and inn_to_use:
                info = excel_service.find_by_identifier(inn_to_use)
                if info and info.get("active_count") == 1 and info.get("pos_list"):
                    cand = info["pos_list"][0].get("pos_id", "")
                    if cand and self.is_valid_fm_value(cand):
                        fm_to_use = cand

            if fm_to_use and self.is_valid_fm_value(fm_to_use):
                self.process_fm_check(chat_id, message_id, reply_target_id, session, from_user.get("first_name", ""), from_user.get("username", ""), user_id, "", "", fm_to_use)
                return

            if session:
                session.unclear_count = 0
                session.state = "AWAITING_FM"
                session.last_intent = "check_yearly"
                if inn_to_use:
                    session.inn = inn_to_use
                session_mgr.save_sessions()
            resp = (
                "Yillik fiskal modul to'lovingizni tekshirib berishimni istasangiz, aparatingizning fiskal modul raqamini yuboring.\n\n"
                "ℹ️ *Ma'lumot uchun:* Fiskal modul raqami aparatingiz chiqargan chekning pastki qismida **FM raqami** deb yozilgan bo'limda ko'rsatiladi."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_target_id)
            return

        # 3. Oylik abonent to'lovi (rekvizit va video)
        if data.startswith("action_pay_monthly_") or data == "action_pay_monthly":
            if session:
                session.last_topic = "pay_monthly"
                session_mgr.save_sessions()
            self.send_monthly_payment_media(chat_id, reply_to_id=reply_target_id)
            return

        # 4. Yillik fiskal modul to'lovi (rekvizit va video)
        if data.startswith("action_pay_yearly_") or data == "action_pay_yearly":
            if session:
                session.last_topic = "pay_yearly"
                session_mgr.save_sessions()
            self.send_yearly_payment_media(chat_id, reply_to_id=reply_target_id)
            return

        # 5. Mas'ul texnik bilan bog'lanish tugmasi
        if data.startswith("action_contact_tech"):
            first_name = from_user.get("first_name", "")
            username = from_user.get("username", "")
            if session and getattr(session, "last_photo_file_id", None):
                self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text="[Tugma bosildi: Mas'ul texnik bilan bog'lanish]")
            else:
                resp = "Agar aparatingiz baribir ishlamayotgan bo'lsa, aparat ekrani to'liq ko'ringan holda rasm olib tashlang men sizni masul texnik bilan bog'layman."
                self.bot.send_message(chat_id, resp, reply_to_message_id=message_id)
            return

