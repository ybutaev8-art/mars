"""
Excel, STIR (INN), FM raqamlari va to'lov tarixi handlerlari.
"""
import re
import time
import config
from session_manager import session_mgr
from excel_service import excel_service
from ofd_service import ofd_service
from ofd_bridge import ofd_bridge
from ticket_service import ticket_service


class ExcelHandlersMixin:
    def handle_payment_history(self, chat_id, message_id, reply_to_id, session, text="", message=None, user_id=None):
        """To'lovlar tarixi va oylar kesimidagi hisobotni 8 soatlik xotiradan foydalanib darhol chiqarish"""
        if session:
            session.unclear_count = 0

        inn_to_use = self.resolve_inn(session, text=text, message=message, chat_id=chat_id, user_id=user_id)

        if inn_to_use:
            info = excel_service.find_by_identifier(inn_to_use)
            if info:
                norm_check = self.normalize_text(text) if text else ""
                months_p = r"(?:yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|sentyabr|oktabr|oktyabr|noyabr|dekabr)"
                is_dispute = any(k in norm_check for k in [
                    "yetadigan", "yetardi", "yetadi", "qo'ygandimku", "to'lagandimku", "to'laganmanku",
                    "noto'g'ri", "notugri", "noyugri", "xato", "adash", "qayerga ketdi", "pulim qani", "nega qarz", "nimaga qarz",
                    "ko'rinmay", "korinmay", "chiqmay", "tushmagan", "to'lanmagan", "tulanmagan"
                ]) or bool(re.search(rf"\b{months_p}\w*\b", norm_check) and re.search(r"\b(t(?:o'?|o|u)la\w*|pul\w*)\b", norm_check))
                if is_dispute:
                    if session and getattr(session, "history_shown", False):
                        resp = (
                            "Agar biror oydagi qilgan to'lovingiz to'lov tarixida ko'rinmagan bo'lsa, "
                            "aynan o'sha oyda to'lagan to'lovingizning to'lov kvitansiyasini (chek rasmi yoki PDF shaklida) bizga yuboring. "
                            "Mutaxassislarimiz to'lovingizni tekshirib, darhol hisobga kiritib berishadi."
                        )
                    else:
                        table_txt = excel_service.get_payment_history_text(info)
                        resp = (
                            f"{table_txt}\n\n"
                            f"Agar biror oydagi qilgan to'lovingiz to'lov tarixida ko'rinmagan bo'lsa, "
                            f"aynan o'sha oyda to'lagan to'lovingizning to'lov kvitansiyasini (chek rasmi yoki PDF shaklida) bizga yuboring. Mutaxassislarimiz to'lovingizni tekshirib, darhol hisobga kiritib berishadi."
                        )
                    if session:
                        session.state = "AWAITING_RECEIPT"
                        session.history_shown = True
                        session.last_topic = "payment_dispute"
                        session.add_dialog_message("bot", resp, intent="PAYMENT_DISPUTE")
                        session_mgr.save_sessions()
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                    return

                if session:
                    session.inn = inn_to_use
                    session.org_name = info.get("org_name")
                    session.state = "NORMAL"
                    session.history_shown = True
                    session.last_topic = "payment_history"
                    session_mgr.save_sessions()
                if chat_id:
                    session_mgr.set_chat_info(chat_id, inn=inn_to_use, org_name=info.get("org_name"))

                resp = excel_service.get_payment_history_text(info)
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                if session:
                    session.add_dialog_message("bot", resp, intent="PAYMENT_HISTORY")

                debt_val = info.get("debt", 0) or info.get("debt_amount", 0) or 0
                if info.get("is_debtor") or (isinstance(debt_val, (int, float)) and debt_val > 0):
                    if session:
                        session.oylik_holat = "qarzdor"
                        session_mgr.save_sessions()
                    self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
                return

        # Agar INN mutlaqo xotirada mavjud bo'lmasa yoki topilmasa:
        resp = (
            "Yil davomida qaysi oylar uchun qancha to'lov qilinganligini tekshirish uchun "
            "tashkilotingizning INN yoki JSHSHIR raqamini yuboring.\n\n"
            "ℹ️ *Ma'lumot uchun:* Tashkilotingiz INN yoki JSHSHIR raqami aparatingiz chiqargan chekda *STIR* deb yozilgan bo'limida ko'rsatilgan."
        )
        if session:
            session.state = "AWAITING_INN_HISTORY"
            session_mgr.save_sessions()
        self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)

    def send_yearly_limitation_explanation(
        self, chat_id, reply_to_id, session=None,
        first_name="Foydalanuvchi", username="", user_id=None,
        text="", norm_text=""
    ):
        """Yillik fiskal modul to'lovi qachongacha yetishi/kelishi so'ralganda qisqa va tushunarli javob berish"""
        if session:
            session.unclear_count = 0
            session.last_topic = "check_yearly"

        # Matnda yoki sessiyada FM raqami bormi?
        found_fm = self.extract_fm(text) if text else None
        fm_to_use = found_fm or (getattr(session, "fm_number", None) if session else None)
        inn_to_use = getattr(session, "inn", None) if session else None
        if not inn_to_use:
            inn_to_use = self.resolve_inn(session, text=text, chat_id=chat_id, user_id=user_id)
        if not fm_to_use and inn_to_use:
            info = excel_service.find_by_identifier(inn_to_use)
            if info and info.get("active_count") == 1 and info.get("pos_list"):
                cand = info["pos_list"][0].get("pos_id", "")
                if cand and self.is_valid_fm_value(cand):
                    fm_to_use = cand

        if fm_to_use and self.is_valid_fm_value(fm_to_use):
            resp = (
                f"Hozir apparatingizning yillik fiskal modul holatini tekshirib bermoqdaman 👇"
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
            self.process_fm_check(chat_id, reply_to_id, reply_to_id, session, first_name, username, user_id, text, norm_text, fm_to_use)
            return

        resp = (
            "Yillik fiskal modul to'lovingizni tekshirib berishimni istasangiz, aparatingizning fiskal modul raqamini yuboring.\n\n"
            "ℹ️ *Ma'lumot uchun:* Fiskal modul raqami aparatingiz chiqargan chekning pastki qismida **«FM raqami»** deb yozilgan bo'limda ko'rsatiladi."
        )
        if session:
            session.state = "AWAITING_FM"
            session.last_intent = "check_yearly"
            if inn_to_use:
                session.inn = inn_to_use
            session.add_dialog_message("bot", resp, intent="CHECK_YEARLY")
            session_mgr.save_sessions()

        self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)


    def process_inn_check(self, chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, found_inn, prefix=""):
        """Mijoz yuborgan STIR (INN) yoki JSHSHIR bo'yicha oylik abonent to'lovini tekshirish"""
        orig_send = self.bot.send_message
        def send_p(c, t, *args, **kwargs):
            if prefix and isinstance(t, str) and not t.startswith(prefix):
                t = f"{prefix}{t}"
            return orig_send(c, t, *args, **kwargs)
        self.bot.send_message = send_p
        try:
            return self._process_inn_check_body(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, found_inn)
        finally:
            self.bot.send_message = orig_send

    def _process_inn_check_body(self, chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, found_inn):
        session.unclear_count = 0
        if self.is_offline_limit_error(text) or self.is_offline_limit_error(norm_text):
            session.offline_limit_error_active = True

        # 0. Agar to'lov kvitansiyasi uchun INN/JSHSHIR kutilayotgan bo'lsa:
        pending_rec = getattr(session, "pending_receipt", None)
        if pending_rec:
            info = excel_service.find_by_identifier(found_inn)
            if not info:
                resp = (
                    f"❌ *{found_inn}* raqami bo'yicha tashkilot ma'lumotlari hisob-kitob jadvalidan topilmadi.\n\n"
                    f"Iltimos, kassa apparatingiz chekidagi 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqamini tekshirib, qaytadan yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

            # Tashkilot Exceldan topildi!
            org_name = info["org_name"]
            inn = found_inn
            id_type = info.get("id_type", "STIR / INN")

            has_debt = info.get("has_debt", False)
            total_debt = info.get("total_debt", 0.0)
            has_advance = info.get("has_advance", False)
            advance_amount = info.get("advance_amount", 0.0)
            if has_debt and total_debt > 0:
                balans_str = f"⚠️ Qarzdorlik: *{total_debt:,.0f} so'm*".replace(",", " ")
            elif has_advance and advance_amount > 0:
                balans_str = f"💰 Ortiqcha to'lov (avans): *{advance_amount:,.0f} so'm*".replace(",", " ")
            else:
                balans_str = "✅ Qarzdorlik yo'q (0 so'm)"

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
            rec_file_id = pending_rec["file_id"]
            is_doc = pending_rec.get("is_doc", False)

            admin_messages = []
            for adm_id in target_ids:
                try:
                    if is_doc:
                        res_alert = self.bot.send_document(adm_id, rec_file_id, caption=tech_caption)
                    else:
                        res_alert = self.bot.send_photo(adm_id, rec_file_id, caption=tech_caption)
                    if res_alert.get("ok"):
                        alert_mid = res_alert["result"]["message_id"]
                        admin_messages.append({"chat_id": adm_id, "message_id": alert_mid, "is_photo": not is_doc})
                except Exception as e_alert:
                    print(f"[KVITANSIYA_PENDING_ALERT] Alert yuborishda xatolik: {e_alert}")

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
                if is_doc:
                    c_res = self.bot.send_document(chan_id, rec_file_id, caption=card_text, reply_markup=card_kb)
                else:
                    c_res = self.bot.send_photo(chan_id, rec_file_id, caption=card_text, reply_markup=card_kb)
                if not c_res.get("ok"):
                    c_res = self.bot.send_message(chan_id, card_text, reply_markup=card_kb)
                if c_res.get("ok"):
                    c_mid = c_res["result"]["message_id"]
                    ticket["channel_message_id"] = c_mid
                    ticket["is_photo"] = not is_doc
                    ticket_service.tickets[str(c_mid)] = ticket
                    ticket_service.save_tickets()
            except Exception as chan_e:
                print(f"[KVITANSIYA_CHANNEL_ALERT] Xatolik: {chan_e}")

            # Mijozga qisqa va muloyim javob
            client_resp = "🧾 *To'lov kvitansiyangiz mas'ul texnik mutaxassisimizga yetkazildi. Iltimos, kutib turing!*"
            session.state = "ADMIN_BOGLANISH"
            session.inn = inn
            session.org_name = org_name
            session.pending_receipt = None
            session_mgr.save_sessions()
            self.bot.send_message(chat_id, client_resp, reply_to_message_id=reply_to_id)
            return

        # Yangi INN yoki JSHSHIR yuborilganda:
        # AGAR MIJOZ TEXNIK BILAN BOG'LANGAN BO'LSA (ADMIN_BOGLANISH yoki ochiq tiket):
        # Murojaat bekor qilinmaydi! Texnik bilan aloqa va tiket saqlanadi.
        active_ticket = ticket_service.find_ticket_by_user_id(user_id)
        is_connected_to_tech = bool(session.state == "ADMIN_BOGLANISH" or (active_ticket and active_ticket.get("status") != "closed"))

        is_history_req = (session.state == "AWAITING_INN_HISTORY" or (self.is_payment_history_query(norm_text, session) and not norm_text.strip().isdigit()))
        
        is_different_inn = bool(session.inn and str(session.inn).strip() != str(found_inn).strip())

        # Faqat yangi / boshqa INN/JSHSHIR yuborilgandagina avvalgi rasm va xotira tozalanadi!
        # Agar yangi INN bo'lmasa (bir xil INN yoki rasm yuborilgandan keyingi birinchi INN):
        # 8 soatlik xotiradagi rasm (last_photo_file_id) va FM ma'lumotlari aslo unutilmaydi!
        if not is_connected_to_tech:
            if is_different_inn:
                saved_photo_id = None
                saved_photo_cap = None
                saved_photo_txt = None
                saved_msg_id = None
                preserve_photo = False
                preserve_fm = False
                session.last_photo_file_id = None
                session.last_photo_caption = None
                session.last_photo_text = None
                session.last_msg_id = None
                session.fm_number = None
                session.fm_holat = None
                session.offline_limit_error_active = False
                session.ikpu_error_active = False
                session.ikpu_video_sent = False
                session.ikpu_exception_active = False
                session.pending_tech_connect = False
                session.reset_for_new_target(preserve_photo=False, preserve_fm=False, preserve_inn=False)
                ticket_service.user_tickets.pop(str(user_id), None)
                ticket_service.save_tickets()
            else:
                saved_photo_id = getattr(session, "last_photo_file_id", None)
                saved_photo_cap = getattr(session, "last_photo_caption", None)
                saved_photo_txt = getattr(session, "last_photo_text", None)
                saved_msg_id = getattr(session, "last_msg_id", None)
                preserve_photo = bool(saved_photo_id)
                preserve_fm = bool(session.fm_number or session.fm_holat is not None or getattr(session, "offline_limit_error_active", False))
                session.reset_for_new_target(preserve_photo=preserve_photo, preserve_fm=preserve_fm, preserve_inn=True)
                if saved_photo_id:
                    session.last_photo_file_id = saved_photo_id
                    session.last_photo_caption = saved_photo_cap
                    session.last_photo_text = saved_photo_txt
                    session.last_msg_id = saved_msg_id

        if self.is_offline_limit_error(text) or self.is_offline_limit_error(norm_text):
            session.offline_limit_error_active = True

        inn_to_check = found_inn

        # Agar mijoz aynan to'lovlar tarixini ko'rish uchun INN yuborgan bo'lsa
        if is_history_req:
            info = excel_service.find_by_identifier(inn_to_check)
            if info:
                session.inn = inn_to_check
                session.org_name = info["org_name"]
                session.state = "NORMAL"
                session_mgr.save_sessions()
                resp = excel_service.get_payment_history_text(info)
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

        # Excel bazadan tekshiramiz
        info = excel_service.find_by_inn(inn_to_check)

        if info:
            session.inn = inn_to_check
            session.org_name = info["org_name"]

            # Agar apparat (yoki barcha apparatlar) ro'yxatdan chiqarilgan bo'lsa
            if info["active_count"] == 0:
                session.oylik_holat = "ruyxatdan_chiqarilgan"
                session.state = "NORMAL"
                session_mgr.save_sessions()
                resp = (
                    f"🏢 *Tashkilot:* {info['org_name']}\n"
                    f"📑 *{info['id_type']}:* `{inn_to_check}`\n\n"
                    f"❌ *Ro'yxatdan chiqarilgan (kassa apparati faoliyati to'xtatilgan)*"
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return

            pos_lines = []
            for idx, p in enumerate(info["pos_list"], 1):
                if p["color_type"] == "red":
                    pos_lines.append(f"  {idx}-aparat: ❌ *Ro'yxatdan chiqarilgan* (kassa apparati faoliyati to'xtatilgan)")
                elif p["color_type"] == "yellow":
                    pos_lines.append(f"  {idx}-aparat: 📱 *P3 model kassa apparati*")
                else:
                    pos_lines.append(f"  {idx}-aparat: 📟 *SmartOne model kassa apparati*")
            pos_details_text = "\n".join(pos_lines)

            # Faol apparatlar soniga qarab so'z shakli
            if info["active_count"] == 1:
                pay_prompt_text = "Kassa aparatingiz ishlashi uchun oylik abonent qarzdorligingizni to'lashingiz so'raladi."
            else:
                pay_prompt_text = "Kassa aparatlaringiz ishlashi uchun oylik abonent qarzdorligingizni to'lashingiz so'raladi."

            if info["inactive_count"] > 0:
                pos_count_text = f"📌 *Faol kassa apparatlari soni:* *{info['active_count']} ta* (Jami: {info['total_pos_count']} ta, {info['inactive_count']} tasi ro'yxatdan chiqarilgan)"
            else:
                pos_count_text = f"📌 *Faol kassa apparatlari soni:* *{info['active_count']} ta*"

            buttons_markup = {
                "keyboard": [
                    [{"text": "📊 To'lovlar tarixi va hisoboti"}],
                    [{"text": "📟 Yillik fiskal modul to'lovini tekshirish"}],
                    [{"text": "💳 Oylik abonent to'lovi hisob raqami"}],
                    [{"text": "🧾 Yillik fiskal modul to'lovi hisob raqami"}]
                ],
                "resize_keyboard": True,
                "one_time_keyboard": False,
                "selective": True
            }
            session_mgr.set_chat_info(chat_id, inn=inn_to_check, org_name=info["org_name"])

            if info["has_debt"]:
                session.oylik_qarz = info["total_debt"]
                session.oylik_holat = "qarzdor"
                session.state = "DEBT_EXISTS"

                fee_info_text = (
                    f"💳 *Oylik abonent tarifi:* Har bir apparat uchun 100 000 so'm/oy\n"
                    f"🗓 *Shu oyning oxirigacha to'lanishi kerak:* *{info['shu_oy_oxirigacha_text']} so'm*\n"
                    f"📅 *Yil oxirigacha to'lanishi kerak bo'lgan jami summa:* *{info['yil_oxirigacha_text']} so'm*"
                )

                resp = (
                    f"🏢 *Tashkilot:* {info['org_name']}\n"
                    f"📑 *STIR / INN:* `{inn_to_check}`\n"
                    f"{pos_count_text}\n\n"
                    f"📋 *Apparatlar modeli va holati:*\n{pos_details_text}\n\n"
                    f"⚠️ *DIQQAT:* Sizda oylik abonent to'lovidan *{info['total_debt_text']} so'm* qarzdorlik mavjud!\n\n"
                    f"{fee_info_text}\n\n"
                    f"{pay_prompt_text}"
                )
                session_mgr.save_sessions()
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=buttons_markup)
                self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
                return
            else:
                session.oylik_qarz = 0
                session.oylik_holat = "toza"
                session.state = "NORMAL"

                if info.get("has_advance"):
                    fee_info_text = info["advance_text"]
                else:
                    next_months = info["next_months_count"]
                    if next_months > 0:
                        fee_info_text = (
                            f"💳 *Oylik abonent tarifi:* Har bir apparat uchun 100 000 so'm/oy\n"
                            f"🗓 *Shu oyning oxirigacha to'lanishi kerak:* *0 so'm (joriy oy to'langan)*\n"
                            f"📅 *Keyingi oydan boshlab yil oxirigacha ({next_months} oy uchun):* *{info['yil_oxirigacha_text']} so'm*"
                        )
                    else:
                        fee_info_text = (
                            f"💳 *Oylik abonent tarifi:* Har bir apparat uchun 100 000 so'm/oy\n"
                            f"🗓 *Shu oyning oxirigacha to'lanishi kerak:* *0 so'm*\n"
                            f"📅 *Joriy yil uchun barcha oylik abonent to'lovlari to'liq to'langan.*"
                        )

                # Agar mijoz avval texnikka ulanishni so'ragan yoki IKPU istisnosi faol bo'lsa:
                is_ikpu_active = getattr(session, "ikpu_exception_active", False)
                if getattr(session, "pending_tech_connect", False) or is_ikpu_active:
                    session.pending_tech_connect = False
                    reason = getattr(session, "pending_tech_reason", None) or ("Aparatda IKPU xatoligi" if is_ikpu_active else text)
                    session_mgr.save_sessions()
                    self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text=reason, is_ikpu_exception=is_ikpu_active)
                    return

                photo_ocr = getattr(session, "last_photo_text", "")
                caption_text = getattr(session, "last_photo_caption", "")
                is_offline = (
                    getattr(session, "offline_limit_error_active", False)
                    or self.is_offline_limit_error(photo_ocr)
                    or self.is_offline_limit_error(caption_text)
                )
                if is_offline or session.fm_holat == "toza":
                    if is_offline:
                        session.offline_limit_error_active = True
                    if session.fm_holat == "toza":
                        session_mgr.save_sessions()
                        if getattr(session, "last_photo_file_id", None):
                            self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text)
                            return
                        else:
                            resp = (
                                f"🏢 *Tashkilot:* {info['org_name']}\n"
                                f"📑 *STIR / INN:* `{inn_to_check}`\n"
                                f"{pos_count_text}\n\n"
                                f"✅ *Kassa aparatingizning oylik va yillik to'lovlarida qarzdorlik yo'q (ikkalasi ham toza).*\n\n"
                                f"📷 Ekranda ko'rsatilayotgan ushbu nosozlikni bartaraf etish uchun mas'ul texnik mutaxassisimizga yetkazishimiz lozim. "
                                f"Iltimos, aparat ekranidagi xatolikni (soat va interneti ko'ringan holda) **rasmga olib yuboring** — darhol texnikka ulaymiz."
                            )
                            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=buttons_markup)
                            return
                    elif session.fm_holat == "qarzdor":
                        session_mgr.save_sessions()
                        self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
                        return
                    else:
                        resp = (
                            f"🏢 *Tashkilot:* {info['org_name']}\n"
                            f"📑 *STIR / INN:* `{inn_to_check}`\n"
                            f"{pos_count_text}\n\n"
                            f"✅ *Sizda oylik abonent to'lovidan qarzdorlik mavjud emas, aparatingiz oylik abonent tomonlama faol holatda.*\n\n"
                            f"{self.get_offline_limit_explanation_text()}\n\n"
                            f"{fee_info_text}"
                        )
                        session.state = "AWAITING_FM"
                        session_mgr.save_sessions()
                        self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=buttons_markup)
                        return
                elif getattr(session, "last_photo_file_id", None):
                    session_mgr.save_sessions()
                    self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text)
                    return
                else:
                    resp = (
                        f"🏢 *Tashkilot:* {info['org_name']}\n"
                        f"📑 *STIR / INN:* `{inn_to_check}`\n"
                        f"{pos_count_text}\n\n"
                        f"📋 *Apparatlar modeli va holati:*\n{pos_details_text}\n\n"
                        f"✅ *Sizda oylik abonent to'lovidan qarzdorlik mavjud emas, aparatingiz oylik abonent tomonlama faol holatda.*\n\n"
                        f"📷 Agar kassa apparatingizda biror nosozlik yoki xatolik bo'lsa, apparat chiqargan xatolikni aparat ekrani to'liq ko'ringan holda (tepasidagi soat va interneti bilan) **rasmga olib yuboring** — sizni mas'ul texnik mutaxassisimiz bilan bog'laymiz.\n\n"
                        f"Agar apparatingizning yillik fiskal modul to'lovini ham tekshirmoqchi bo'lsangiz, 📟 **Yillik fiskal modul to'lovini tekshirish** tugmasini bosing.\n\n"
                        f"{fee_info_text}"
                    )
                    session_mgr.save_sessions()
                    self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=buttons_markup)
                    return
        else:
            session.inn = None
            session.org_name = None
            session.oylik_holat = None
            session.state = "AWAITING_INN"
            session_mgr.save_sessions()
            resp = (
                f"🏢 *STIR / INN:* `{inn_to_check}`\n\n"
                f"⚠️ Ushbu INN yoki JSHSHIR bo'yicha hisob-kitob jadvalidan ma'lumot topilmadi.\n"
                f"Iltimos, raqamni to'g'ri kiritganingizni chekdagi *STIR* bo'limidan tekshirib, qaytadan yuboring."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return

    def process_fm_check(self, chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, found_fm):
        """Mijoz yuborgan FM raqami bo'yicha yillik fiskal modul to'lovini tekshirish"""
        session.unclear_count = 0
        if self.is_offline_limit_error(text) or self.is_offline_limit_error(norm_text):
            session.offline_limit_error_active = True

        fm_to_check = found_fm
        session.fm_number = fm_to_check

        # Agar avval sessionda INN bo'lmasa, FM bo'yicha bazadan tashkilotni aniqlash
        if not session.inn:
            excel_fm_info = excel_service.find_by_fm(fm_to_check)
            if excel_fm_info and excel_fm_info.get("inn"):
                session.inn = excel_fm_info.get("inn")
                session.org_name = excel_fm_info.get("org_name")

        # OFD boti orqali tekshirish
        res = ofd_service.check_fm(fm_to_check, session)
        session.fm_holat = res["status"]
        session.state = "NORMAL"
        session_mgr.save_sessions()

        if res.get("status") in ["qarzdor", "tekshirildi"]:
            self.bot.send_message(chat_id, res["text"], reply_to_message_id=reply_to_id)
            self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
        elif res.get("status") == "toza":
            self.bot.send_message(chat_id, res["text"], reply_to_message_id=reply_to_id)

            # Agar oylik holat hali ma'lum bo'lmasa, lekin session.inn mavjud bo'lsa, bazadan oylik holatni tekshirib olamiz!
            if session.inn and session.oylik_holat is None:
                info_check = excel_service.get_client_info(session.inn)
                if info_check:
                    session.oylik_holat = info_check.get("holat")
                    session.oylik_qarz = info_check.get("qoldiq")
                    session_mgr.save_sessions()

            if session.oylik_holat == "toza":
                if getattr(session, "last_photo_file_id", None):
                    self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text="Aparat nosozligi rasmi yuborilgan (Ikkala to'lov toza)")
                    return
                elif getattr(session, "offline_limit_error_active", False):
                    resp_photo = (
                        f"✅ *Kassa aparatingizning oylik va yillik to'lovlarida qarzdorlik yo'q (ikkalasi ham toza).*\n\n"
                        f"📷 Ekranda ko'rsatilayotgan ushbu nosozlikni bartaraf etish uchun mas'ul texnik mutaxassisimizga yetkazishimiz lozim. "
                        f"Iltimos, aparat ekranidagi xatolikni (soat va interneti ko'ringan holda) **rasmga olib yuboring** — darhol texnikka ulaymiz."
                    )
                    self.bot.send_message(chat_id, resp_photo, reply_to_message_id=reply_to_id)
                    return
            elif session.oylik_holat == "qarzdor":
                resp_qarzdor = (
                    f"⚠️ *Yillik to'lov toza, ammo tashkilotingizda oylik abonent to'lovidan qarzdorlik mavjud.*\n\n"
                    f"Aparatingiz to'liq ishlashi va texnik xizmat ko'rsatishimiz uchun oylik abonent to'lovini amalga oshirishingiz lozim."
                )
                self.bot.send_message(chat_id, resp_qarzdor, reply_to_message_id=reply_to_id)
                self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
                return
            else:
                if getattr(session, "last_photo_file_id", None) or getattr(session, "offline_limit_error_active", False):
                    resp_inn = (
                        f"✅ *Yillik fiskal modul to'lovingiz toza (qarzdorlik yo'q).*\n\n"
                        f"🔍 Kassa apparatingizdagi ushbu xatolik bo'yicha mas'ul texnik mutaxassisimizga ulashimiz uchun tashkilotingizning **oylik abonent to'lovini** ham tekshirishimiz lozim.\n\n"
                        f"Iltimos, tashkilotingizning 9 xonali *STIR (INN)* yoki 14 xonali *JSHSHIR* raqamini yuboring."
                    )
                    session.state = "AWAITING_INN"
                    session_mgr.save_sessions()
                    self.bot.send_message(chat_id, resp_inn, reply_to_message_id=reply_to_id)
                    return
        else:
            self.bot.send_message(chat_id, res["text"], reply_to_message_id=reply_to_id)
        return

