"""
Sun'iy intellekt (AI) harakat rejasi va javob generatsiyasi handlerlari.
"""
import re
import time
import config
from session_manager import session_mgr
from excel_service import excel_service
from ofd_service import ofd_service
from ofd_bridge import ofd_bridge
from receipt_service import receipt_service
from ai_service import ai_service


class AIHandlersMixin:
    def execute_ai_action_plan(
        self, action_plan: dict, session, chat_id: int, message_id: int,
        reply_to_id: int, user_id: int, first_name: str, username: str,
        text: str, norm_text: str, message: dict, prefix: str = ""
    ) -> bool:
        """
        AI va Bot integratsiyasining markaziy ijro mexanizmi.
        Sun'iy intellekt tushungan mijoz niyati va harakatlar rejasiga (action_plan) muvofiq,
        botning ma'lumotlar bazasi, tekshiruvlari va xizmatlarini to'liq uyg'unlikda ishlatadi.
        """
        if not action_plan or not isinstance(action_plan, dict):
            return False

        intent = action_plan.get("intent")
        action = action_plan.get("next_action")
        if session:
            session.unclear_count = 0

        # MULTI-QUERY HANDLING: Agar bir nechta savol bo'lsa (multi-intent)
        if action_plan.get("is_multi") or action == "EXECUTE_MULTI":
            plans = action_plan.get("plans", [])
            for idx, p in enumerate(plans, 1):
                sub_text = p.get("sub_text") or text
                sub_prefix = f"{idx}️⃣ *{idx}-savolingiz bo'yicha:*\n\n"
                self.execute_ai_action_plan(
                    p, session, chat_id, message_id, reply_to_id,
                    user_id, first_name, username, sub_text, self.normalize_text(sub_text), message,
                    prefix=sub_prefix
                )
                time.sleep(1.0)
            return True

        orig_send = self.bot.send_message
        def send_p(c, t, *args, **kwargs):
            if prefix and isinstance(t, str) and not t.startswith(prefix):
                t = f"{prefix}{t}"
            return orig_send(c, t, *args, **kwargs)
        self.bot.send_message = send_p
        try:
            return self._execute_ai_action_plan_body(
                action_plan, session, chat_id, message_id,
                reply_to_id, user_id, first_name, username,
                text, norm_text, message, prefix=prefix
            )
        finally:
            self.bot.send_message = orig_send

    def _execute_ai_action_plan_body(
        self, action_plan: dict, session, chat_id: int, message_id: int,
        reply_to_id: int, user_id: int, first_name: str, username: str,
        text: str, norm_text: str, message: dict, prefix: str = ""
    ) -> bool:
        intent = action_plan.get("intent")
        action = action_plan.get("next_action")

        # 1. PROCESS_POS_ISSUE: Kassa apparati ishlamayapti / chek urilmayapti / qo'shib bering
        if action == "PROCESS_POS_ISSUE" or intent == "POS_BROKEN":
            if session:
                session.last_intent = "pos_broken"

            # 1-QADAM: Tashkilot INN raqamini aniqlash (Sessiya, Reply, Guruh 8 soatlik xotirasi, FM, Baza orqali)
            inn_to_use = self.resolve_inn(session, text=text, message=message, chat_id=chat_id, user_id=user_id)

            # Agar INN aniqlanmagan bo'lsa -> Mijozdan oylik to'lovni tekshirish uchun INN so'raymiz
            if not inn_to_use:
                if session:
                    session.state = "AWAITING_INN"
                    session_mgr.save_sessions()
                resp = (
                    f"Kassa apparatingiz ishlamayotganining (chek urilmayotganining) sababini aniqlab, faollashtirib berishimiz uchun tashkilotingizning 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqamini yuboring.\n\n"
                    f"ℹ️ *Ma'lumot uchun:* Tashkilotingiz INN yoki JSHSHIR raqami kassa aparatingiz chiqargan chekning pastki qismida *STIR* deb yozilgan bo'limda ko'rsatilgan bo'ladi."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return True

            # 2-QADAM: INN aniqlangan bo'lsa -> Oylik abonent holatini tekshiramiz
            info = excel_service.find_by_identifier(inn_to_use)
            if not info:
                # Bazadan topilmasa - INN va Tashkilotni tasdiqlanmagan deb tozalaymiz
                if session:
                    session.inn = None
                    session.org_name = None
                    session.oylik_holat = None
                    session.state = "AWAITING_INN"
                    session_mgr.save_sessions()
                resp = (
                    f"⚠️ `{inn_to_use}` raqami bo'yicha hisob-kitob jadvalidan ma'lumot topilmadi.\n\n"
                    f"Iltimos, kassa apparatingiz chekida ko'rsatilgan 9 xonali STIR (INN) yoki 14 xonali JSHSHIR raqamingizni to'g'riligini tekshirib, qaytadan yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return True

            is_debtor = info.get("has_debt", False) or (info.get("total_debt", 0) > 0)
            status = "qarzdor" if is_debtor else "toza"
            org_name = info.get("org_name", "")
            debt_str = info.get("total_debt_text") or f"{int(info.get('total_debt', 0)):,} so'm".replace(",", " ")
            if session:
                session.inn = inn_to_use
                session.org_name = org_name
                session.oylik_holat = status
                session.preserve_inn = True

            # Guruh xotirasini yangilash
            if chat_id != user_id:
                session_mgr.set_chat_info(chat_id, inn_to_use, org_name=org_name)

            # A) Agar oylikdan qarzdor bo'lsa:
            if status == "qarzdor":
                resp = (
                    f"⚠️ Tashkilotingiz (*{org_name}*, STIR: `{inn_to_use}`) ning oylik abonent to'lovida qarzdorlik mavjud (*{debt_str}*).\n\n"
                    f"Kassa apparatingiz faoliyatini tiklash va chek urish imkoniyatini ochish uchun, iltimos, oylik to'lovni amalga oshiring.\n\n"
                    f"Oylik abonent to'lovi hisob raqami va to'lov qo'llanmasi quyida yuborildi 👇"
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
                if session:
                    session.state = "NORMAL"
                    session_mgr.save_sessions()
                return True

            # B) Agar oylik toza bo'lsa (qarzdorlik yo'q):
            if status == "toza":
                # Agar mijoz allaqachon rasm yuborgan bo'lsa:
                if session and getattr(session, "last_photo_file_id", None):
                    self.notify_technician(
                        chat_id, message_id, session, first_name, username, user_id,
                        text=f"Aparat nosozligi / chek urilmayapti (Oylik toza: {org_name}, STIR: {inn_to_use})"
                    )
                    return True

                # Rasm bo'lmasa -> Foydalanuvchi so'raganidek, xatolik (oshibka) rasmini so'raymiz!
                resp = (
                    f"✅ Tashkilotingiz (*{org_name}*, STIR: `{inn_to_use}`) oylik abonent to'lovida qarzdorlik yo'q, apparat oylik tomonlama faol holatda turibdi.\n\n"
                    f"📷 Aparatingiz nima sababdan chek urmayotganini va qanday xatolik (oshibka) chiqarayotganini aniqlab, mutaxassisga yetkazishimiz uchun apparat ekranidagi nosozlikni (ekranning yuqori qismidagi soat va internet belgisi ko'ringan holda) **rasmga olib yuboring**.\n\n"
                    f"Rasm yuborishingiz bilan darhol mas'ul texnik mutaxassisimizga ulaymiz."
                )
                if session:
                    session.state = "AWAITING_ERROR_PHOTO"
                    session_mgr.save_sessions()
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return True

        # 2. SHOW_PAYMENT_HISTORY: To'lovlar tarixi va hisoboti
        elif action == "SHOW_PAYMENT_HISTORY" or intent == "PAYMENT_HISTORY":
            self.handle_payment_history(chat_id, message_id, reply_to_id, session, text=text, message=message, user_id=user_id)
            return True

        # 2.1 HANDLE_PAYMENT_DISPUTE: To'lovdan norozilik, ma'lum bir oy to'lovi ko'rinmay qolganligi yoki keyingi oyga to'langanligi da'vosi
        elif action == "HANDLE_PAYMENT_DISPUTE" or intent == "PAYMENT_DISPUTE":
            resp = (
                "Agar biror oydagi qilgan to'lovingiz to'lov tarixida ko'rinmagan bo'lsa, "
                "aynan o'sha oyda to'lagan to'lovingizning to'lov kvitansiyasini (chek rasmi yoki PDF shaklida) bizga yuboring. "
                "Mutaxassislarimiz to'lovingizni tekshirib, darhol hisobga kiritib berishadi."
            )
            if session:
                session.state = "AWAITING_RECEIPT"
                session.last_topic = "payment_dispute"
                session.add_dialog_message("bot", resp, intent="PAYMENT_DISPUTE")
                session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 2.15 HANDLE_ADVANCE_PAYMENT: Kelgusi oylar (yanvar va h.k.) yoki oldindan to'lov qilish so'rovi
        elif action == "HANDLE_ADVANCE_PAYMENT" or intent == "ADVANCE_PAYMENT_INQUIRY":
            resp = (
                "Ha, bemalol! Klaviyaturangizdagi [💳 Oylik abonent to'lovi hisob raqami] tugmasini bosing "
                "yoki menga «Oylik to'lov to'lash» deb yozing."
            )
            if session:
                session.state = "NORMAL"
                session.last_topic = "pay_monthly"
                session.add_dialog_message("bot", resp, intent="ADVANCE_PAYMENT_INQUIRY")
                session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 2.2 SEND_OFFICE_LOCATION: Ofis manzili hozircha alohida belgilanmagan — texnik/mas'ulga yo'naltiriladi
        elif action == "SEND_OFFICE_LOCATION" or intent == "OFFICE_LOCATION":
            return False

        # 3. SEND_RECEIPT_GUIDE: Kvitansiya qanday olinishi videosi (Post 151)
        elif action == "SEND_RECEIPT_GUIDE" or intent == "DOWNLOAD_RECEIPT_GUIDE":
            if session:
                session_mgr.save_sessions()
            self.send_download_receipt_guide(chat_id, reply_to_id=reply_to_id, is_invalid_screen=False)
            return True

        # 4. SEND_CLOCK_GUIDE: Soat / vaqt muammosi
        elif action == "SEND_CLOCK_GUIDE" or intent == "CLOCK_PROBLEM":
            is_time_past = self.is_time_past_error(text) or self.is_time_past_error(norm_text)
            if session:
                session.clock_video_sent = True
                session_mgr.save_sessions()
            if prefix:
                self.bot.send_message(chat_id, f"{prefix}📹 Kassa apparatida vaqt va soatni to'g'irlash bo'yicha video qo'llanma quyida yuborildi 👇", reply_to_message_id=reply_to_id)
            self.send_clock_solution_media(chat_id, reply_to_id=reply_to_id, is_time_past_error=is_time_past)
            return True

        # 4.2. HANDLE_POS_POWER_ISSUE: Kassa apparati yonmayotgani / yoqilmayotgani / zaryad olmagani
        elif action == "HANDLE_POS_POWER_ISSUE" or intent == "POS_POWER_ISSUE":
            if session:
                session.state = "NORMAL"
                session_mgr.save_sessions()
            resp = (
                f"{prefix}🔌 *Kassa apparatingiz yonmayotgan (yoqilmayotgan) bo'lsa, quyidagi amallarni bajaring:*\n\n"
                f"1️⃣ **Zaryadni tekshiring:** Apparatingiz zaryadi borligini tekshiring, uni zaryadlash moslamasiga (zaryadkaga) qo'ying va kamida 15-20 daqiqa quvvatlanishini kuting (zaryad olayotgan chiroq indikatori yonishiga e'tibor bering).\n\n"
                f"2️⃣ **Batareyani chiqarib qayta qo'yish:** Kassa apparatining orqa qopqog'ini ochib, batareyasini (akkumulyatorini) chiqarib oling. So'ngra batareyani kontaktlariga to'g'ri moslab, qaytadan joyiga mahkam o'rnating.\n\n"
                f"3️⃣ **Qayta yoqib ko'rish:** Yoqish (quvvat) tugmasini 5-10 soniya davomida bosib turing.\n\n"
                f"⚠️ **Muhim:** Agar yuqoridagi barcha amallarni bajarganingizdan keyin ham apparat baribir yoqilmasa yoki ishlamasa, apparatni tekshiruvdan o'tkazish va ta'mirlab berishimiz uchun **Texnik xizmat ko'rsatish markazimizga** olib kelishingiz lozim."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 4.2.1. POS_PRINTER_ISSUE: Qog'oz / chek chiqmayapti
        elif intent == "POS_PRINTER_ISSUE":
            if session:
                session.state = "NORMAL"
                session_mgr.save_sessions()
            resp = (
                f"{prefix}🖨 *Kassa apparatingizdan chek/qog'oz chiqmayotgan bo'lsa:*\n\n"
                f"1️⃣ Qog'ozni to'g'ri qo'yganligingizni tekshiring — qog'oz rulonini teskari qo'yib yuborgan bo'lishingiz mumkin. Qog'ozni aylantirib qo'yib, yana ishlatib ko'ring.\n\n"
                f"2️⃣ Agar baribir ishlamasa yoki oq qog'oz chiqaversa, apparatingizni **Texnik xizmat ko'rsatish markazimizga** olib keling — mas'ul texnik xodimlarimiz muammoingizni hal qilib berishadi."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 4.2.2. POS_NETWORK_ISSUE: Internet / SIM-karta / Wi-Fi muammosi
        elif intent == "POS_NETWORK_ISSUE":
            if session:
                session.state = "AWAITING_NETWORK_PHOTO"
                session_mgr.save_sessions()
            resp = (
                f"{prefix}📶 Tarmoq/internet muammosini tekshirishimiz uchun, iltimos, **kassa apparatingiz ekranining to'liq ko'ringan rasmini** yuboring.\n\n"
                f"Rasmni yuborganingizdan so'ng sizni darhol mas'ul texnik mutaxassisga bog'layman."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
            return True

        # 4.2.3. POS_APP_UPDATE_ISSUE: Dastur qotishi / login-parol / yangilash
        elif intent in ("POS_APP_UPDATE_ISSUE", "GUIDE_UPDATE_APP"):
            if session:
                session.state = "NORMAL"
                session_mgr.save_sessions()
            caption = (
                "📲 *Kassa dasturini yangilash bo'yicha video qo'llanma*\n\n"
                "⚠️ *Muhim ogohlantirish:* Agar dastur ancha eski versiyada qolib ketgan bo'lsa, o'zingiz yangilaganingizda yangilangan dastur ochilmay qolishi mumkin (ayniqsa *Cashbox* modul dasturi yangilanganda). Shu sababli dastur ichidagi mahsulotlar (assortiment) o'chib ketishi ehtimoli bor.\n\n"
                "Buning oldini olish uchun apparatingizni **Texnik xizmat ko'rsatish markazimizga** olib borishingizni tavsiya qilamiz — mas'ul mutaxassislarimiz dastur ichidagi mahsulotlarni (assortimentni) saqlab qolgan holda yangilab berishadi."
            )
            self.send_channel_video_by_id(
                chat_id,
                reply_to_id,
                post_id=142,
                title="Kassa dasturini yangilash",
                description=caption,
                intent="POS_APP_UPDATE_ISSUE",
                session=session,
            )
            return True

        # 4.2.4. POS_SHIFT_ISSUE: Smena ochilmayapti / yopilmayapti / Z-otchet
        elif intent in ("POS_SHIFT_ISSUE", "Z_REPORT"):
            if session:
                session.state = "AWAITING_SHIFT_PHOTO"
                session_mgr.save_sessions()
            resp = (
                f"{prefix}🧾 Smena ochish yoki yopishda muammo bo'layotgan bo'lsa, iltimos, **apparat ekranida chiqayotgan xatolikni** (agar xatolik chiqmayotgan bo'lsa ham **ekranning o'zini**) rasmga olib yuboring.\n\n"
                f"Rasmni ko'rib, hisob-kitoblaringizni tekshirib, kerak bo'lsa darhol texnik mutaxassisga bog'layman."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
            return True

        # 4.2.5. POS_RETURN_ISSUE: Tovar qaytarish (Vozvrat) / xato chek
        elif intent in ("POS_RETURN_ISSUE", "GUIDE_CANCEL_CHECK"):
            if session:
                session.state = "NORMAL"
                session_mgr.save_sessions()
            resp = (
                f"{prefix}↩️ *SmartOne dasturida chekni qaytarish (Vozvrat) tartibi:*\n\n"
                f"1️⃣ *1-qadam:* **SmartOne** dasturiga kirasiz.\n"
                f"2️⃣ *2-qadam:* **Prodaja** (Sotish) bo'limi yonidagi **Vozvrat** (Qaytarish) tugmasini bosasiz.\n"
                f"3️⃣ *3-qadam:* Qaytarish kerak bo'lgan chek ma'lumotlarini kiritasiz yoki tepadagi **skaner** belgichasini bosib, o'sha chekning **QR kodini** o'qitish orqali noto'g'ri urilgan chekni topasiz.\n"
                f"4️⃣ *4-qadam:* Topilgan chekni belgilab, **Vozvrat** (Qaytarish) tugmasini bosasiz.\n"
                f"5️⃣ *5-qadam:* Tepadagi **Oplatit** tugmasini, so'ngra **Zakrit chek** tugmasini bosasiz — apparatingiz qaytarish chekini chiqarib beradi va chek qaytariladi.\n\n"
                f"ℹ️ Agar biror joyiga tushunmagan bo'lsangiz, apparatingizni **Texnik xizmat ko'rsatish markazimizga** olib keling va vaziyatni tushuntiring — texnik mutaxassislarimiz yordam berishadi."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 4.2.6. POS_PHYSICAL_DAMAGE: Jismoniy buzilish (ekran, sensor, tugma, zaryadka uyasi)
        elif intent == "POS_PHYSICAL_DAMAGE":
            if session:
                session.state = "NORMAL"
                session_mgr.save_sessions()
            resp = (
                f"{prefix}🔧 Apparatingizda jismoniy (texnik) nosozlik kuzatilayotgan bo'lsa, uni masofadan turib tuzatish imkoni yo'q.\n\n"
                f"Iltimos, apparatingizni **Texnik xizmat ko'rsatish markazimizga** olib boring — mutaxassislarimiz ko'rikdan o'tkazib, ta'mirlab berishadi."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 4.2.7 & 4.2.8. POS_REGISTRATION / CONTRACT_DOCS: Ro'yxatga qo'yish/chiqarish, shartnoma, narxlar
        elif intent in ("POS_REGISTRATION", "CONTRACT_DOCS"):
            self.notify_technician(
                chat_id, message_id, session, first_name, username, user_id,
                text, is_ikpu=False
            )
            return True

        # 4.5. PROCESS_OFFLINE_LIMIT: 406 yoki Day Limit (oflayn rejim / 36889) xatoligi
        elif action == "PROCESS_OFFLINE_LIMIT" or intent == "OFFLINE_LIMIT_ERROR":
            if session:
                session.unclear_count = 0
                session.offline_limit_error_active = True
                session_mgr.save_sessions()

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
                expl = (
                    "⚠️ *Kassa apparatingizdagi 406 (Day Limit / oflayn rejim) xatoligi:*\n\n"
                    "Ushbu xatolik apparatning **yillik fiskal modul to'lovi** muddati tugaganida yoki apparatning **soati (vaqti)** noto'g'ri bo'lganda yoki **internet** aloqasida uzilish bo'lganda yuzaga keladi.\n"
                    "ℹ️ *Muhim:* Ushbu xatolikning **oylik abonent to'loviga aloqasi yo'q**.\n\n"
                    f"Hozir apparatingizning (*FM: `{fm_to_use}`*) yillik fiskal modul holatini tekshirib bermoqdaman 👇"
                )
                if prefix:
                    expl = f"{prefix}{expl}"
                self.bot.send_message(chat_id, expl, reply_to_message_id=reply_to_id)
                self.process_fm_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, fm_to_use)
                return True

            resp = (
                "⚠️ *Kassa apparatingizdagi ushbu nosozlik (406 / Day Limit xatoligi)* odatda apparatning **yillik fiskal modul to'lovi** muddati tugaganida yoki apparatning **soati (sana va vaqti)** noto'g'ri bo'lganda yoki **internet** yaxshi ishlamaganda yuzaga keladi.\n\n"
                "ℹ️ *Muhim ma'lumot:* Ushbu xatolikning **oylik abonent to'loviga aloqasi yo'q** (agar oylik to'lagan bo'lsangiz ham, bu xatolik faqat yillik to'lov, internet yoki soatga bog'liq).\n\n"
                "🔧 *Muammoni bartaraf qilish uchun:*\n"
                "• Apparatdagi internet aloqasini tekshiring;\n"
                "• Soat va sana to'g'riligini tekshiring;\n"
                "• Apparatni internetga ulangan holda o'chirib, qayta yoqing.\n\n"
                "📟 Apparatingizning **yillik to'lovi holatini tekshirish uchun** chekning pastki qismidagi **FM raqamini** yuboring yoki quyidagi tugmani bosing."
            )
            if prefix:
                resp = f"{prefix}{resp}"
            if session:
                session.state = "AWAITING_FM"
                session.last_intent = "check_yearly"
                session.add_dialog_message("bot", resp, intent="OFFLINE_LIMIT")
                session_mgr.save_sessions()

            reply_markup = self.get_main_keyboard()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=reply_markup)
            return True

        # 5. PROCESS_IKPU: IKPU xatoligi
        elif action == "PROCESS_IKPU" or intent == "IKPU_ERROR":
            if session:
                session.ikpu_error_active = True
            if session and getattr(session, "ikpu_video_sent", False):
                self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text=text, is_ikpu_exception=True, prefix=prefix)
                return True
            else:
                if session:
                    session.ikpu_video_sent = True
                    session_mgr.save_sessions()
                if prefix:
                    self.bot.send_message(chat_id, f"{prefix}📹 IKPU xatoligi bo'yicha ma'lumotlarni yuklash video qo'llanmasi quyida yuborildi 👇", reply_to_message_id=reply_to_id)
                self.send_ikpu_solution_media(chat_id, reply_to_id=reply_to_id)
                return True

        # 5.8. HANDLE_PAYMENT_METHOD_INQUIRY: Boshqa to'lov dasturi (Payme, Uzum, Alif), shotdan to'lash yoki boshqa dastur videosi
        elif action == "HANDLE_PAYMENT_METHOD_INQUIRY" or intent == "PAYMENT_METHOD_INQUIRY":
            self.handle_payment_method_inquiry(chat_id, reply_to_id=reply_to_id, session=session, text=text, norm_text=norm_text, prefix=prefix)
            return True

        # 6. SEND_MONTHLY_PAY: Oylik to'lov rekviziti va video
        elif action == "SEND_MONTHLY_PAY" or intent == "PAY_MONTHLY":
            if session:
                session.state = "NORMAL"
                session.last_topic = "pay_monthly"
                session_mgr.save_sessions()
            intro = f"{prefix}Oylik abonent to'lovi hisob raqami va to'lov videosi quyida yuborildi 👇" if prefix else "💳 Oylik abonent to'lovi hisob raqami va to'lov videosi quyida yuborildi 👇"
            self.bot.send_message(chat_id, intro, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            self.send_monthly_payment_media(chat_id, reply_to_id=reply_to_id)
            return True

        # 7. SEND_YEARLY_PAY: Yillik to'lov rekviziti
        elif action == "SEND_YEARLY_PAY" or intent == "PAY_YEARLY":
            if session:
                session.state = "NORMAL"
                session.last_topic = "pay_yearly"
                session_mgr.save_sessions()
            intro = f"{prefix}Yillik Fiskal Modul to'lovi hisob raqami va to'lov videosi quyida yuborildi 👇" if prefix else "🧾 Yillik Fiskal Modul to'lovi hisob raqami va to'lov videosi quyida yuborildi 👇"
            self.bot.send_message(chat_id, intro, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            self.send_yearly_payment_media(chat_id, reply_to_id=reply_to_id)
            return True

        # 8. CHECK_MONTHLY: Oylik to'lovni tekshirish
        elif action == "CHECK_MONTHLY" or intent == "CHECK_MONTHLY":
            inn_to_use = self.resolve_inn(session, text=text, message=message, chat_id=chat_id, user_id=user_id)
            if inn_to_use:
                self.process_inn_check(chat_id, message_id, reply_to_id, session, first_name, username, user_id, text, norm_text, inn_to_use)
                return True
            if session:
                session.state = "AWAITING_INN"
                session.last_intent = "check_monthly"
                session_mgr.save_sessions()
            resp = (
                f"Tashkilotingizning INN yoki JSHSHIR raqamini yuboring.\n\n"
                f"ℹ️ *Ma'lumot uchun:* Tashkilotingiz INN yoki JSHSHIR raqami aparatingiz chiqargan chekda *STIR* deb yozilgan bo'limida ko'rsatilgan."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 9. CHECK_YEARLY: Yillik to'lovni tekshirish
        elif action == "CHECK_YEARLY" or intent == "CHECK_YEARLY":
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
                return True

            if session:
                session.state = "AWAITING_FM"
                session.last_intent = "check_yearly"
                session_mgr.save_sessions()
            resp = (
                "Yillik fiskal modul to'lovingizni tekshirib berishimni istasangiz, aparatingizning fiskal modul raqamini yuboring.\n\n"
                "ℹ️ *Ma'lumot uchun:* Fiskal modul raqami aparatingiz chiqargan chekning pastki qismida **«FM raqami»** deb yozilgan bo'limda ko'rsatiladi."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 9.5. EXPLAIN_YEARLY_LIMITATION: Yillik to'lov qachongacha yetishi/kelishi so'ralganda
        elif action == "EXPLAIN_YEARLY_LIMITATION" or intent == "CHECK_YEARLY_EXPIRATION":
            self.send_yearly_limitation_explanation(
                chat_id, reply_to_id, session=session,
                first_name=first_name, username=username, user_id=user_id,
                text=text, norm_text=norm_text
            )
            return True

        # 10. REQUEST_RECEIPT: To'lov qildim deyilganda
        elif action == "REQUEST_RECEIPT" or intent == "PAYMENT_MADE":
            if session:
                session.state = "AWAITING_RECEIPT"
                session_mgr.save_sessions()
            resp = "🧾 *To'lovingizni hisobga olishimiz uchun, iltimos, to'lov kvitansiyasini (chek rasmi yoki PDF shaklida) yuboring.*"
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 11. CONNECT_OPERATOR: Texnik / Admin so'ralganda
        elif action == "CONNECT_OPERATOR" or intent == "OPERATOR":
            if not getattr(session, "last_photo_file_id", None):
                resp = "Agar aparatingiz baribir ishlamayotgan bo'lsa, aparat ekrani to'liq ko'ringan holda rasm olib tashlang men sizni masul texnik bilan bog'layman."
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id)
                return True
            self.notify_technician(chat_id, message_id, session, first_name, username, user_id, text)
            return True

        # 12. RESET_SESSION: Suhbatni unutish
        elif action == "RESET_SESSION" or intent == "FORGET":
            self.execute_full_reset(user_id, chat_id, first_name, reply_to_id=reply_to_id)
            return True

        # 13. ASK_REKVIZIT_TYPE: Umumiy rekvizit so'ralganda
        elif action == "ASK_REKVIZIT_TYPE" or intent == "GENERAL_REKVIZIT":
            resp = (
                f"💳 *Sizga qaysi to'lov rekviziti kerak?*\n\n"
                f"1️⃣ *Oylik abonent to'lovi* rekviziti\n"
                f"2️⃣ *Yillik Fiskal Modul (FM)* to'lovi rekviziti\n\n"
                f"Iltimos, *[Oylik to'lov rekviziti]* yoki *[Yillik to'lov rekviziti]* deb yozing."
            )
            if session:
                session.state = "AWAITING_REKVIZIT_CHOICE"
                session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 13.5. ACKNOWLEDGE_WAITING / WAITING_PROMISE: Mijoz kutib turishni yoki so'ralgan ma'lumotni hozir tashlashini bildirganda
        elif action == "ACKNOWLEDGE_WAITING" or intent == "WAITING_PROMISE":
            current_state = getattr(session, "state", "NORMAL") if session else "NORMAL"
            last_topic = getattr(session, "last_topic", None) if session else None
            fm_holat = getattr(session, "fm_holat", None) if session else None
            oylik_holat = getattr(session, "oylik_holat", None) if session else None
            recent_summary = session.get_dialog_summary(4).lower() if (session and hasattr(session, "get_dialog_summary")) else ""

            if session:
                if current_state == "AWAITING_INN" or (fm_holat == "toza" and oylik_holat != "toza") or "stir" in recent_summary or "inn" in recent_summary:
                    session.state = "AWAITING_INN"
                elif current_state == "AWAITING_FM" or "fiskal modul" in recent_summary or "fm raqami" in recent_summary:
                    session.state = "AWAITING_FM"

            resp = "Bemalol, men kutib turaman."
            if session:
                session.add_dialog_message("bot", resp, intent="WAITING_PROMISE")
                session_mgr.save_sessions()
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True
            return True

        # 13.6. VIDEO GUIDES / DARSLIKLAR:
        elif action == "SEND_ALL_VIDEO_GUIDES" or intent == "ALL_VIDEO_GUIDES":
            if session:
                session_mgr.save_sessions()
            self.send_all_video_guides_catalog(chat_id, reply_to_id=reply_to_id)
            return True

        elif action == "SEND_DATA_LOAD_GUIDE" or intent == "GUIDE_DATA_LOAD":
            if session:
                session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 138,
                "Ma'lumotlarni yuklash (sinxronizatsiya) videosi",
                "Serverdan kassa apparatiga ma'lumotlarni (tovarlar va narxlarni) yuklash bo'yicha video qo'llanma."
            )
            return True

        elif action == "SEND_ADD_PRODUCT_GUIDE" or intent == "GUIDE_ADD_PRODUCT":
            if session:
                session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 15,
                "Tovarlarni qo'shish va MXIK kod kiritish videosi",
                "Kassa apparatiga yangi tovar qo'shish hamda MXIK (IKPU) kodini to'g'ri kiritish bo'yicha video qo'llanma.",
                prefix=prefix
            )
            return True

        elif action == "SEND_CHANGE_PRICE_GUIDE" or intent == "GUIDE_CHANGE_PRICE":
            if session:
                session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 140,
                "Tovar narxini o'zgartirish videosi",
                "Kassadagi mavjud tovarlar narxini tahrirlash va yangilash bo'yicha video qo'llanma.",
                prefix=prefix
            )
            return True

        elif action == "SEND_CANCEL_CHECK_GUIDE" or intent == "GUIDE_CANCEL_CHECK":
            if session:
                session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 53,
                "Tovarni qaytarish (atkaz qilish) va qayta urish videosi",
                "Xato urilgan tovarni bekor qilish (atkaz qilish) va chekni to'g'ri qayta urish bo'yicha video qo'llanma.",
                prefix=prefix
            )
            return True

        elif action == "SEND_PRINT_CHECK_Z_GUIDE" or intent == "GUIDE_PRINT_CHECK_Z":
            if session:
                session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 2,
                "Chek urish hamda X va Z hisobot olish videosi",
                "Savdo chekini urish hamda smena oxirida X va Z hisobotlarini chiqarish bo'yicha video qo'llanma.",
                prefix=prefix
            )
            return True

        elif action == "SEND_UPDATE_APP_GUIDE" or intent == "GUIDE_UPDATE_APP":
            if session:
                session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 142,
                "Kassa dasturini yangilash videosi",
                "Kassa apparatidagi savdo dasturini eng so'nggi versiyaga yangilash bo'yicha video qo'llanma.",
                prefix=prefix
            )
            return True

        elif action == "SEND_SCANNER_2D_GUIDE" or intent == "GUIDE_SCANNER_2D":
            if session:
                session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 27,
                "2D skaner ishlatish va tovar kiritish videosi",
                "2D shtrix-kod skanerini ulash, tovarlarni skaner orqali tezkor kiritish va sotish bo'yicha video qo'llanma.",
                prefix=prefix
            )
            return True

        elif action in ["SEND_DISABLE_MARKING_GUIDE", "GUIDE_MARKIROVKA"] or intent in ["GUIDE_DISABLE_MARKING", "GUIDE_MARKIROVKA"]:
            if session:
                session_mgr.save_sessions()
            self.send_channel_video_by_id(
                chat_id, reply_to_id, 139,
                "Markirovkani o'chirish videosi",
                "Kassa apparatida markirovka talabini vaqtinchalik o'chirish / sozlash bo'yicha video qo'llanma.",
                prefix=prefix
            )
            return True

        # 14. NOTIFY_TECHNICIAN_UNCLEAR / UNKNOWN: Noma'lum, maxsus yoki bot tushunmagan savollar
        elif action in ["NOTIFY_TECHNICIAN_UNCLEAR", "UNKNOWN"]:
            # Faqat bizning sohamizga (kassa apparat, to'lov, chek va hk) tegishli bo'lsagina istisno tariqasida texnikka ulaymiz:
            if self.is_domain_relevant(text, norm_text=norm_text):
                self.notify_technician(
                    chat_id, message_id, session, first_name, username, user_id,
                    text=text, is_unclear_exception=True, prefix=prefix
                )
            else:
                resp = (
                    "Men faqat online nazorat kassa apparatlari (SmartOne / P3) va uning to'lovlari bo'yicha yordam bera olaman.\n\n"
                    "Iltimos, kassa apparatingiz, to'lovlaringiz yoki chek bo'yicha savolingiz bo'lsa yozing yoki apparat ekranidagi xatolikni rasmga olib yuboring."
                )
                self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        elif action == "REPLY_OFF_TOPIC":
            resp = action_plan.get("ai_reply") or (
                "Men faqat online nazorat kassa apparatlari (SmartOne / P3) va uning to'lovlari bo'yicha yordam bera olaman.\n\n"
                "Iltimos, kassa apparatingiz, to'lovlaringiz yoki chek bo'yicha savolingiz bo'lsa yozing yoki apparat ekranidagi xatolikni rasmga olib yuboring."
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        # 15. REPLY_GREETING / REPLY_GENERAL: Tayyor AI javobi bo'lsa
        elif action == "REPLY_GREETING":
            if session:
                session.unclear_count = 0
                session_mgr.save_sessions()
            resp = (
                f"Assalomu alaykum! Men *{config.COMPANY_NAME}* ning kassa apparatlariga (SmartOne / P3) texnik xizmat ko'rsatuvchi rasmiy botiman.\n\n"
                f"Vazifam — kassa apparatingiz ishlashini, oylik abonent va yillik fiskal modul to'lovlarini tekshirish hamda to'lov rekvizitlarini taqdim etish.\n\n"
                f"Sizga qanday yordam kerak?"
            )
            self.bot.send_message(chat_id, resp, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
            return True

        elif action == "REPLY_GENERAL" or action_plan.get("ai_reply"):
            reply_text = action_plan.get("ai_reply")
            if reply_text:
                if session:
                    session_mgr.save_sessions()
                self.bot.send_message(chat_id, reply_text, reply_to_message_id=reply_to_id, reply_markup=self.get_main_keyboard())
                return True

        return False

