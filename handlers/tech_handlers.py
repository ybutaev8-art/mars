"""
Texnikga bog'lash va tiketlar bilan ishlash handlerlari.
"""
import time
import config
from session_manager import session_mgr
from ticket_service import ticket_service


class TechHandlersMixin:
    def cross_delete_other(self, ticket, accepted_source):
        """
        Texnik murojaatni qaysi joydan (kanal/guruh yoki shaxsiy chat) qabul qilsa,
        ikkinchi joyga yuborilgan ma'lumotni o'chirib tashlash.
        accepted_source: 'group' yoki 'chat'
        """
        if not ticket:
            return
        if accepted_source == "group":
            # Guruh/kanal orqali qabul qilindi -> Texniklarning shaxsiy chatiga yuborilgan alert xabarlarni o'chirish
            admin_msgs = ticket.get("admin_messages", [])
            for am in admin_msgs:
                try:
                    self.bot.delete_message(am["chat_id"], am["message_id"])
                except Exception as e:
                    print(f"[CROSS_DELETE_CHAT] Xatolik: {e}")
            ticket["admin_messages"] = []
            ticket_service.save_tickets()
        elif accepted_source == "chat":
            # Shaxsiy chat orqali qabul qilindi -> Kanaldagi va muhokama guruhidagi xabarlarni o'chirish
            chan_id = config.TECHNICIAN_CHANNEL_ID
            chan_mid = ticket.get("channel_message_id")
            if chan_id and chan_mid:
                try:
                    self.bot.delete_message(chan_id, chan_mid)
                except Exception as e:
                    print(f"[CROSS_DELETE_CHAN] Xatolik: {e}")
                ticket["channel_message_id"] = None
            disc_mid = ticket.get("group_discussion_id")
            if config.DISCUSSION_GROUP_ID and disc_mid:
                try:
                    self.bot.delete_message(config.DISCUSSION_GROUP_ID, disc_mid)
                except Exception as e:
                    pass
                ticket["group_discussion_id"] = None
            ticket_service.save_tickets()

    def mark_ticket_finished(self, ticket, tech_name, tech_username, status_text="Tugatilgan (Suhbat yakunlandi)"):
        """
        Suhbat tugatilganda texnikka yuborilgan mijoz ma'lumotlarini (kanal va/yoki chatda)
        tahrirlab, tagidan 'Tugatilgan' deb yozib qo'yish.
        """
        if not ticket:
            return
        base = ticket.get("base_card", "").strip()
        u_tag = f"@{tech_username}" if tech_username else tech_name
        finished_tag = f"\n\n━━━━━━━━━━━━━━━━━━━━\n👨‍💻 *Mas'ul mutaxassis:* {u_tag}\n🔴 *Holat:* {status_text}"

        # 1. Kanaldagi kartochkani tahrirlash (agar hali mavjud bo'lsa)
        chan_id = config.TECHNICIAN_CHANNEL_ID
        chan_mid = ticket.get("channel_message_id")
        if chan_id and chan_mid:
            try:
                self.bot.edit_ticket_card(chan_id, chan_mid, f"{base}{finished_tag}", is_photo=ticket.get("is_photo", False))
            except Exception as e:
                print(f"[MARK_FINISHED_CHAN] Xatolik: {e}")

        # 2. Texnikning shaxsiy chatidagi kartochkani tahrirlash (agar hali mavjud bo'lsa)
        admin_msgs = ticket.get("admin_messages", [])
        for am in admin_msgs:
            try:
                self.bot.edit_ticket_card(am["chat_id"], am["message_id"], f"{base}{finished_tag}", is_photo=am.get("is_photo", False))
            except Exception as e:
                print(f"[MARK_FINISHED_CHAT] Xatolik: {e}")

    def notify_technician(self, chat_id, message_id, session, first_name, username, user_id, text, is_ikpu_exception=False, is_unclear_exception=False, prefix=""):
        """Mijozning barcha ma'lumotlari (INN, Tashkilot, oylik holat, FM, yillik holat, rasm)ni texnik (@Yashnarbek_butaev)ga yetkazish"""
        is_ikpu = is_ikpu_exception or getattr(session, "ikpu_exception_active", False)
        is_offline = False

        # 1. TASHKILOT NOMI, INN/JSHSHIR VA OYLIK ABONENT TO'LOVI ANIQLASHTIRILGANLIGINI TEKSHIRISH:
        # Istisno holatlar:
        # - is_unclear_exception: Bot tushunmagan / maxsus savollar bo'yicha istisno tariqasida (bor ma'lumotlar bilan, yoki umuman ma'lumot bo'lmasa ham) to'g'ridan-to'g'ri texnikka ulanadi.
        if not is_unclear_exception:
            has_valid_inn = bool(session.inn and str(session.inn).strip() not in ["Ko'rsatilmagan", "Mavjud emas", "None", "", "Aniqlanmagan"])
            has_valid_org = bool(session.org_name and str(session.org_name).strip() not in ["Mavjud emas", "Ko'rsatilmagan", "None", "", "Aniqlanmagan"])
            is_oylik_toza = (session.oylik_holat == "toza")

            if not (has_valid_inn and has_valid_org and is_oylik_toza):
                # A) Agar oylikdan qarzdor bo'lsa:
                if session.oylik_holat == "qarzdor":
                    pay_prompt_text = (
                        f"⚠️ *Kassa aparatingiz ishlashi va mas'ul texnik mutaxassisimizga ulashimiz uchun oylik abonent to'lovidan qarzdorlikni to'lashingiz lozim.*\n\n"
                        f"Qarzdorlik bartaraf etilgach, apparat faoliyati tiklanadi.\n"
                        f"Oylik abonent to'lovi hisob raqami va to'lov qo'llanmasi quyida yuborildi 👇"
                    )
                    self.bot.send_message(chat_id, pay_prompt_text, reply_to_message_id=message_id)
                    self.send_monthly_payment_media(chat_id, reply_to_id=message_id)
                    return

                # B) Agar INN, tashkilot nomi yoki oylik to'lov hali aniqlanmagan bo'lsa:
                resp = (
                    f"🔍 Kassa apparatingizdagi muammoni aniqlash va sizni mas'ul texnik mutaxassisimiz bilan bog'lashimiz uchun tashkilotingizning **oylik abonent to'lovini** tekshirishimiz lozim.\n\n"
                    f"Iltimos, tashkilotingizning 9 xonali *STIR (INN)* yoki 14 xonali *JSHSHIR* raqamini yuboring.\n\n"
                    f"ℹ️ *Ma'lumot uchun:* Tashkilotingiz INN yoki JSHSHIR raqami kassa chekining yuqori qismidagi *STIR* deb yozilgan bo'limida ko'rsatiladi."
                )
                session.state = "AWAITING_INN"
                session.pending_tech_connect = True
                session.pending_tech_reason = text
                if is_ikpu:
                    session.ikpu_exception_active = True
                session_mgr.save_sessions()
                self.bot.send_message(chat_id, resp, reply_to_message_id=message_id)
                return

            # 2. Rasm tekshiruvi (faqat IKPU yoki noaniq savol istisnosi bo'lmaganda):
            if not is_ikpu:
                if not getattr(session, "last_photo_file_id", None):
                    resp = (
                        "📷 Agar aparatingiz ishlamayotgan bo'lsa, apparat chiqargan xatolikni aparat ekrani to'liq ko'ringan holda (tepadagi soat va interneti bilan) **rasmga olib yuboring** — sizni mas'ul texnik mutaxassisimiz bilan bog'laymiz."
                    )
                    self.bot.send_message(chat_id, resp, reply_to_message_id=message_id)
                    return

                # 3. Rasmdagi oflayn (406 / 36889) xatoligini tekshiramiz:
                photo_ocr = getattr(session, "last_photo_text", "")
                caption_text = getattr(session, "last_photo_caption", "")
                is_offline = self.is_offline_limit_error(photo_ocr) or self.is_offline_limit_error(caption_text)

                if is_offline:
                    # Ushbu xatoliklar (406 / 36889) aks etgan bo'lsa: yillikni tekshirish majburiy!
                    # Agar yillikdan ham, oylikdan ham faol bo'lsa texnikka bog'laymiz!
                    if session.fm_holat != "toza":
                        if session.fm_holat == "qarzdor":
                            resp = (
                                f"⚠️ Kassa aparatingiz ishlashi uchun yillik fiskal modul to'lovini amalga oshirishingiz lozim. "
                                f"To'lov amalga oshirilgach apparat faoliyati tiklanadi.\n\n"
                                f"To'lov qilish bo'yicha video qo'llanma va hisob raqam rekvizitini yubormoqdaman 👇"
                            )
                            self.bot.send_message(chat_id, resp, reply_to_message_id=message_id)
                            self.send_yearly_payment_media(chat_id, reply_to_id=message_id)
                            return
                        resp = self.get_offline_limit_explanation_text()
                        session.state = "AWAITING_FM"
                        session.offline_limit_error_active = True
                        session_mgr.save_sessions()
                        self.bot.send_message(chat_id, resp, reply_to_message_id=message_id, reply_markup=self.get_offline_limit_keyboard())
                        return

        inn_str = session.inn if (session and session.inn and str(session.inn).strip() not in ["None", "Ko'rsatilmagan", "Mavjud emas", ""]) else "Aniqlanmagan"
        org_str = session.org_name if (session and session.org_name and str(session.org_name).strip() not in ["None", "Ko'rsatilmagan", "Mavjud emas", ""]) else "Aniqlanmagan"
        fm_str = session.fm_number if (session and session.fm_number and str(session.fm_number).strip() not in ["None", "Ko'rsatilmagan", "Mavjud emas", ""]) else "Aniqlanmagan"

        # Oylik to'lov holati
        if session and session.oylik_holat == "toza":
            oylik_info = "Qarzi yo'q"
        elif session and session.oylik_holat == "qarzdor":
            oylik_info = f"Qarzdorlik mavjud ({session.oylik_qarz or ''} so'm)".strip()
        else:
            oylik_info = "Aniqlanmagan"

        # Yillik Fiskal Modul holati
        if session and session.fm_holat == "toza":
            fm_info = "Qarzi yo'q"
        elif session and session.fm_holat == "qarzdor":
            fm_info = "Qarzdorlik mavjud"
        elif session and session.fm_holat == "royxatdan_chiqarilgan":
            fm_info = "Ro'yxatdan chiqarilgan"
        else:
            fm_info = "Aniqlanmagan"

        if is_unclear_exception:
            q_text = text if text else "Ko'rsatilmagan"
            header_prefix = f"⚠️ *ISTISNO: MAXSUS / NOANIQ MUROJAAT!*\n❓ *Mijoz savoli:* {q_text}\n\n"
        elif is_ikpu:
            header_prefix = "🚨 *ISTISNO: APARATDA 'ИКПУ' XATOLIGI!*\nℹ️ Mijozga video qo'llanma yuborilgan, ammo muammo bartaraf bo'lmagan.\n\n"
        elif getattr(session, "offline_limit_error_active", False) or is_offline:
            header_prefix = "🚨 *APARATDA OFLAYN REJIM (406 / 36889) XATOLIGI!*\nℹ️ Oylik va Yillik to'lovlar tekshirildi (Ikkalasi ham faol).\n\n"
        else:
            header_prefix = ""

        alert_text = (
            f"{header_prefix}"
            f"🏢 Tashkilot: {org_str}\n"
            f"📑 INN / JSHSHIR: `{inn_str}`\n"
            f"💳 Oylik to'lov: {oylik_info}\n"
            f"📟 Yillik to'lov: {fm_info}\n"
            f"🆔 `{user_id}`"
        )

        client_data = {
            "chat_id": chat_id,
            "message_id": message_id,
            "user_id": user_id,
            "first_name": first_name,
            "username": username,
            "inn": inn_str,
            "org_name": org_str,
            "fm": fm_str,
            "last_photo_file_id": getattr(session, "last_photo_file_id", None)
        }

        # 1. Tiketni ro'yxatga olamiz
        ticket = ticket_service.register_ticket(
            tech_msg_id=None,
            client_data=client_data,
            base_card=alert_text
        )
        card_kb = ticket_service.get_channel_keyboard(ticket)
        card_text = ticket_service.format_channel_card(ticket)

        # 2. Texniklar kanaliga (@mars_tex_xizmat) yuborish
        chan_id = config.TECHNICIAN_CHANNEL_ID
        channel_msg_id = None
        is_photo_card = False

        try:
            if getattr(session, "last_photo_file_id", None):
                photo_res = self.bot.send_photo(
                    chan_id,
                    session.last_photo_file_id,
                    caption=card_text,
                    reply_markup=card_kb
                )
                if photo_res.get("ok"):
                    channel_msg_id = photo_res["result"]["message_id"]
                    is_photo_card = True
            if not channel_msg_id:
                msg_res = self.bot.send_message(chan_id, card_text, reply_markup=card_kb)
                if msg_res.get("ok"):
                    channel_msg_id = msg_res["result"]["message_id"]
                    is_photo_card = False
        except Exception as e:
            print(f"[ALERT_CHANNEL] Kanalga yuborishda xatolik: {e}")

        if channel_msg_id:
            ticket["channel_message_id"] = channel_msg_id
            ticket["is_photo"] = is_photo_card
            ticket_service.tickets[str(channel_msg_id)] = ticket

        # 3. Texnik va adminlarning shaxsiy chatiga ham mijoz ma'lumotlarini yuborish
        target_ids = list(set([config.TECHNICIAN_TELEGRAM_ID] + config.ADMIN_TELEGRAM_IDS))
        admin_messages = []
        tech_chat_text = (
            f"🚨 *Yangi murojaat:*\n\n"
            f"{alert_text}\n\n"
            f"💬 _Qabul qilish uchun «+», suhbatni yakunlash uchun esa «-» yuboring._"
        )
        photo_file_id = getattr(session, "last_photo_file_id", None)
        for adm_id in target_ids:
            try:
                if photo_file_id:
                    res_alert = self.bot.send_photo(adm_id, photo_file_id, caption=tech_chat_text)
                    if res_alert.get("ok"):
                        alert_mid = res_alert["result"]["message_id"]
                        admin_messages.append({"chat_id": adm_id, "message_id": alert_mid, "is_photo": True})
                else:
                    res_alert = self.bot.send_message(adm_id, tech_chat_text)
                    if res_alert.get("ok"):
                        alert_mid = res_alert["result"]["message_id"]
                        admin_messages.append({"chat_id": adm_id, "message_id": alert_mid, "is_photo": False})
            except Exception as e_alert:
                print(f"[NOTIFY_TECH_DIRECT] Texnik ({adm_id}) ga yuborishda xatolik: {e_alert}")

        if admin_messages:
            ticket["admin_messages"] = admin_messages
            ticket["tech_msg_id"] = admin_messages[0]["message_id"]
            for am in admin_messages:
                ticket_service.tickets[str(am["message_id"])] = ticket

        ticket_service.save_tickets()

        # Mijozga yuboriladigan muloyim va chiroyli javob
        if is_unclear_exception:
            reply_msg = (
                f"👨‍💻 Sizning savolingizga mas'ul mutaxassisimiz javob beradi, iltimos kutib turing!"
            )
        elif is_ikpu:
            reply_msg = (
                f"👨‍💻 Aparatingizdagi 'ИКПУ' xatoligi bo'yicha barcha ma'lumotlar mas'ul texnik mutaxassisimizga yetkazildi.\n\n"
                f"Mutaxassisimiz tez orada vaziyatni o'rganib chiqib sizga javob beradi yoki siz bilan bog'lanadi. Sabr qilishingizni so'raymiz!"
            )
        elif getattr(session, "offline_limit_error_active", False) or is_offline:
            reply_msg = (
                f"👨‍💻 Aparatingizdagi oflayn rejim (406 / 36889) xatoligi bo'yicha ma'lumotlar mas'ul texnik mutaxassisimizga yetkazildi.\n\n"
                f"✅ Oylik va Yillik to'lovlaringiz faol ekanligi tasdiqlandi. Mutaxassisimiz tez orada apparat sozlamalarini tekshirib siz bilan bog'lanadi yoki javob beradi. Iltimos, biroz kutib turing!"
            )
        else:
            reply_msg = (
                f"👨‍💻 Barcha ma'lumotlar va yuborgan rasmingiz mas'ul texnik mutaxassisimizga yetkazildi.\n\n"
                f"✅ Oylik abonent to'lovingiz faol holatda. Mutaxassisimiz tez orada apparatdagi nosozlikni o'rganib chiqib sizga javob beradi yoki siz bilan bog'lanadi. Javobni kutishingizni so'raymiz!"
            )
        if prefix:
            reply_msg = f"{prefix}{reply_msg}"
        session.state = "ADMIN_BOGLANISH"
        session_mgr.save_sessions()
        self.bot.send_message(chat_id, reply_msg, reply_to_message_id=message_id)

