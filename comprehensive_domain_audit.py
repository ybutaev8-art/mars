# -*- coding: utf-8 -*-
"""
Comprehensive Domain Audit Suite for Mars POS Telegram Bot.
Tests every domain, intent, state, keyboard button, and edge case.
"""

import sys
import os
import json

# Ensure parent directory is in sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

import bot
from ai_service import ai_service
from session_manager import session_mgr
from ticket_service import ticket_service
import excel_service

# Initialize engine
engine = bot.MarsBotEngine()

class AuditRunner:
    def __init__(self):
        self.total_tests = 0
        self.passed_tests = 0
        self.failed_tests = []
        self.domain_results = {}

    def test_case(self, domain, test_id, name, input_text, expected_intent=None, expected_action=None, response_validator=None, session_prep=None):
        self.total_tests += 1
        if domain not in self.domain_results:
            self.domain_results[domain] = {"total": 0, "passed": 0, "failures": []}
        self.domain_results[domain]["total"] += 1

        # Reset session and tickets
        test_user_id = 99990001
        test_chat_id = 99990001
        session_mgr.reset_session(test_user_id, chat_id=test_chat_id)
        ticket_service.close_ticket(test_user_id)
        ticket_service.close_ticket(str(test_user_id))
        session = session_mgr.get_session(test_user_id, chat_id=test_chat_id, first_name="Tester")
        if session_prep:
            session_prep(session)

        # Mock bot.send_message
        sent_messages = []
        def mock_send_message(chat_id, text, *args, **kwargs):
            sent_messages.append({
                "type": "text",
                "text": str(text),
                "reply_markup": kwargs.get("reply_markup")
            })
            return {"ok": True, "result": {"message_id": len(sent_messages) + 100}}

        def mock_send_photo(chat_id, photo, *args, **kwargs):
            sent_messages.append({
                "type": "photo",
                "caption": str(kwargs.get("caption", "")),
                "reply_markup": kwargs.get("reply_markup")
            })
            return {"ok": True, "result": {"message_id": len(sent_messages) + 100}}

        def mock_copy_message(chat_id, from_chat_id, message_id, *args, **kwargs):
            sent_messages.append({
                "type": "video_copy",
                "from_chat_id": from_chat_id,
                "post_id": message_id
            })
            return {"ok": True, "result": {"message_id": len(sent_messages) + 100}}

        def mock_forward_message(chat_id, from_chat_id, message_id, *args, **kwargs):
            sent_messages.append({
                "type": "video_forward",
                "from_chat_id": from_chat_id,
                "post_id": message_id
            })
            return {"ok": True, "result": {"message_id": len(sent_messages) + 100}}

        engine.bot.send_message = mock_send_message
        engine.bot.send_photo = mock_send_photo
        engine.bot.copy_message = mock_copy_message
        engine.bot.forward_message = mock_forward_message

        # 1. AI Analysis test
        ai_plan = ai_service.analyze_message(input_text, session=session)
        actual_intent = ai_plan.get("intent") if ai_plan else None
        actual_action = ai_plan.get("next_action") if ai_plan else None

        # 2. Bot Message Execution test
        msg_obj = {
            "message_id": 501,
            "chat": {"id": test_chat_id, "type": "private"},
            "from": {"id": test_user_id, "first_name": "Tester", "username": "testuser"},
            "text": input_text
        }

        try:
            engine.handle_message(msg_obj)
        except Exception as e:
            err_msg = f"Exception in handle_message: {e}"
            self.failed_tests.append({"id": test_id, "domain": domain, "name": name, "input": input_text, "error": err_msg})
            self.domain_results[domain]["failures"].append({"id": test_id, "name": name, "input": input_text, "error": err_msg})
            return

        # Verification
        failures = []
        if expected_intent and actual_intent != expected_intent:
            failures.append(f"Expected Intent '{expected_intent}', got '{actual_intent}'")
        if expected_action and actual_action != expected_action:
            failures.append(f"Expected Action '{expected_action}', got '{actual_action}'")

        all_text = " ".join([m.get("text", "") or m.get("caption", "") for m in sent_messages])
        if response_validator:
            val_res = response_validator(sent_messages, all_text, session)
            if val_res is not True and isinstance(val_res, str):
                failures.append(val_res)
            elif val_res is False:
                failures.append("Response validation failed (condition not met)")

        if not failures:
            self.passed_tests += 1
            self.domain_results[domain]["passed"] += 1
        else:
            combined_err = " | ".join(failures)
            self.failed_tests.append({
                "id": test_id,
                "domain": domain,
                "name": name,
                "input": input_text,
                "actual_intent": actual_intent,
                "actual_action": actual_action,
                "sent_messages_preview": all_text[:120],
                "error": combined_err
            })
            self.domain_results[domain]["failures"].append({
                "id": test_id,
                "name": name,
                "input": input_text,
                "error": combined_err
            })

runner = AuditRunner()

# ==============================================================================
# 1. OYLIK ABONENT TO'LOVI (MONTHLY SUBSCRIPTION & DEBT)
# ==============================================================================
D1 = "1. Oylik Abonent To'lovi"

# 1.1 Valid STIR check
runner.test_case(
    D1, "1.1", "9 xonali to'g'ri STIR (INN)",
    "302568138",
    response_validator=lambda msgs, text, s: any("302568138" in text or "MARS ELEKTRON" in text for m in msgs)
)

# 1.2 STIR in conversational Uzbek
runner.test_case(
    D1, "1.2", "Matn ichida berilgan STIR",
    "Assalomu alaykum 302568138 ni oylik abonent qarzini kurib berila",
    response_validator=lambda msgs, text, s: any("302568138" in text or "MARS ELEKTRON" in text for m in msgs)
)

# 1.3 Unknown STIR
runner.test_case(
    D1, "1.3", "Bazada mavjud bo'lmagan STIR",
    "123456789",
    response_validator=lambda msgs, text, s: any("topilmadi" in text.lower() or "mavjud emas" in text.lower() for m in msgs)
)

# 1.4 Valid 14 digit JSHSHIR
runner.test_case(
    D1, "1.4", "14 xonali JSHSHIR raqami",
    "32608935480024",
    response_validator=lambda msgs, text, s: any("JSHSHIR" in text or "tashkilot" in text.lower() or "32608935480024" in text for m in msgs)
)

# 1.5 Oylik to'lov qanday to'lanadi (Click / Rekvizit so'rovi)
runner.test_case(
    D1, "1.5", "Oylik to'lov rekviziti / Click video so'rovi",
    "oylik abonent to'lovini qanday to'lasam bo'ladi",
    expected_intent="PAY_MONTHLY",
    response_validator=lambda msgs, text, s: any("click" in text.lower() or "hisob raqam" in text.lower() or m.get("type") == "video_copy" for m in msgs)
)

# 1.6 Oylik to'lov rekviziti (shevada)
runner.test_case(
    D1, "1.6", "Oylik to'lov rekviziti shevada (abanit tulov shot)",
    "abanit tulov shotini tashlab bering",
    expected_intent="PAY_MONTHLY",
    response_validator=lambda msgs, text, s: len(msgs) > 0
)

# 1.7 Oldindan to'lov (Advance payment / yanvar)
runner.test_case(
    D1, "1.7", "Oldindan to'lov so'rovi (yanvar uchun to'lash)",
    "yanvar oyi uchun ham hozirdan to'lab qo'ysam bo'ladimi",
    expected_intent="ADVANCE_PAYMENT_INQUIRY",
    response_validator=lambda msgs, text, s: "bemalol" in text.lower() or "ha" in text.lower()
)

# 1.8 To'lovlar tarixi / qaysi oylarga to'langan hisoboti
runner.test_case(
    D1, "1.8", "To'lovlar tarixi so'rovi",
    "qaysi oylarga to'lov qilganman tarixini chiqarib ber",
    expected_intent="PAYMENT_HISTORY",
    response_validator=lambda msgs, text, s: "tarix" in text.lower() or "inn" in text.lower() or "stir" in text.lower()
)

# 1.9 To'lov e'tirozi / Bahs (Men to'laganman da'vosi)
runner.test_case(
    D1, "1.9", "To'lov e'tirozi (Men to'laganmanku qarz emas)",
    "men sentabrga to'lagan edimku nimaga qarz deb chiqaryapsiz",
    expected_intent="PAYMENT_DISPUTE",
    response_validator=lambda msgs, text, s: "kvitansiya" in text.lower() or "chek" in text.lower() or "to'lov" in text.lower()
)

# ==============================================================================
# 2. YILLIK FISKAL MODUL (FM) TO'LOVI
# ==============================================================================
D2 = "2. Yillik Fiskal Modul (FM)"

# 2.1 Katta harflarda FM
runner.test_case(
    D2, "2.1", "UZ bilan boshlanuvchi FM raqami",
    "UZ200715068777",
    response_validator=lambda msgs, text, s: "fiskal modul" in text.lower() or "yillik" in text.lower() or "200715068777" in text
)

# 2.2 Kichik harflarda uz bilan FM
runner.test_case(
    D2, "2.2", "Kichik harflarda uz200715068777",
    "uz200715068777",
    response_validator=lambda msgs, text, s: "fiskal modul" in text.lower() or "yillik" in text.lower() or "200715068777" in text
)

# 2.3 Matn ichida FM raqami
runner.test_case(
    D2, "2.3", "Matn ichida FM",
    "bizning apparat fm raqami UZ200715068777 shuni tekshirib bering",
    response_validator=lambda msgs, text, s: "fiskal modul" in text.lower() or "yillik" in text.lower() or "200715068777" in text
)

# 2.4 Yillik to'lov muddati qachon tugashi so'rovi
runner.test_case(
    D2, "2.4", "Yillik to'lov qachon tugashi so'rovi",
    "fiskal modulim qachongacha amal qiladi qachon tugaydi",
    expected_intent="CHECK_YEARLY_EXPIRATION",
    response_validator=lambda msgs, text, s: "yillik" in text.lower() or "fm" in text.lower() or "fiskal modul" in text.lower()
)

# 2.5 Yillik to'lov rekviziti
runner.test_case(
    D2, "2.5", "Yillik to'lov rekviziti so'rovi",
    "yillik fiskal modul to'lovi hisob raqamini tashlang",
    expected_intent="PAY_YEARLY",
    response_validator=lambda msgs, text, s: len(msgs) > 0 and ("fiskal modul" in text.lower() or "yillik" in text.lower())
)

# ==============================================================================
# 3. KASSA APPARAT NOSOZLIKLARI VA XATOLIKLARI (POS ERRORS)
# ==============================================================================
D3 = "3. Apparat Nosozliklari va Xatolar"

# 3.1 406 xatoligi
runner.test_case(
    D3, "3.1", "406 xatoligi",
    "aparatim ishlamayabdi 406 dib ashebka chiqazobdi",
    expected_intent="OFFLINE_LIMIT_ERROR",
    response_validator=lambda msgs, text, s: "406" in text or "yillik" in text.lower() or "fiskal modul" in text.lower()
)

# 3.2 406 + Oylik to'lagandik da'vosi (Kombinatsiyalashgan)
runner.test_case(
    D3, "3.2", "406 + kecha oylik to'lovdik qo'shib bering",
    "aparatimiz 406 ashebka chiqarobdi kechagina oylik abonentni tulovdik qushib berizla",
    expected_intent="OFFLINE_LIMIT_ERROR",
    response_validator=lambda msgs, text, s: "aloqasi yo'q" in text.lower() or "406" in text or "yillik" in text.lower()
)

# 3.3 Day Limit xatoligi
runner.test_case(
    D3, "3.3", "Day limit oshib ketgan xatosi",
    "kassada day limit oshgan deb yozyapti ishlamayapti",
    expected_intent="OFFLINE_LIMIT_ERROR",
    response_validator=lambda msgs, text, s: "day limit" in text.lower() or "406" in text or "yillik" in text.lower()
)

# 3.4 36888 / TIME PAST xatosi
runner.test_case(
    D3, "3.4", "time past xatoligi",
    "time past dib ashebka chiqarabdida aparatimiz",
    expected_intent="CLOCK_PROBLEM",
    response_validator=lambda msgs, text, s: any("36888" in text or "12341234" in text or m.get("type") == "video_copy" for m in msgs)
)

# 3.5 Soat orqada qolgan / Soatni to'g'irlash
runner.test_case(
    D3, "3.5", "Soat va vaqtni to'g'irlash videosi",
    "kassa soatini qanday to'g'irlasa bo'ladi video bormi",
    expected_intent="CLOCK_PROBLEM",
    response_validator=lambda msgs, text, s: any("soat" in text.lower() or "12341234" in text or m.get("type") == "video_copy" for m in msgs)
)

# 3.6 IKPU xatoligi
runner.test_case(
    D3, "3.6", "IKPU / MXIK xatosi",
    "chek urayotganda ikpu xato deyapti nima qilish kerak",
    expected_intent="IKPU_ERROR",
    response_validator=lambda msgs, text, s: any("ikpu" in text.lower() or m.get("type") == "video_copy" for m in msgs)
)

# 3.7 Kod markirovki xatosi
runner.test_case(
    D3, "3.7", "Markirovka talabi xatosi",
    "kod markirovki xatolik beryapti chek chiqmayapti",
    response_validator=lambda msgs, text, s: "markirovka" in text.lower()
)

# 3.8 Z-Hisobot (Smena yopish)
runner.test_case(
    D3, "3.8", "Z hisobot qanday olinadi",
    "z hisobot qanday olinadi smenani qanday yopamiz",
    expected_intent="Z_REPORT",
    response_validator=lambda msgs, text, s: "z-hisobot" in text.lower() or "smena" in text.lower()
)

# 3.9 Umumiy nosozlik (Aniq xato kodi aytilmagan holat)
runner.test_case(
    D3, "3.9", "Umumiy apparat ishlamayapti / chek urmayapti",
    "aparatim ishlamayapti chek chiqarmayapti ko'rib bering",
    expected_intent="POS_BROKEN",
    response_validator=lambda msgs, text, s: "stir" in text.lower() or "inn" in text.lower() or "jshshir" in text.lower()
)

# 3.10 Kassa apparati yonmayapti / quvvat / zaryad nosozligi
runner.test_case(
    D3, "3.10", "Apparat yonmayapti / zaryad nosozligi",
    "aparatim yonmayabdi",
    expected_intent="POS_POWER_ISSUE",
    response_validator=lambda msgs, text, s: "zaryad" in text.lower() and "batareya" in text.lower() and ("texnik" in text.lower() or "markaz" in text.lower())
)

# 3.11 Apparat umuman yoqilmayapti / zaryad olmagan holat
runner.test_case(
    D3, "3.11", "Apparat umuman yoqilmayapti",
    "kassa apparatimiz yonmayabdida umuman zaryadkaga qo'ysak ham",
    expected_intent="POS_POWER_ISSUE",
    response_validator=lambda msgs, text, s: "zaryad" in text.lower() and "batareya" in text.lower()
)

# ==============================================================================
# 4. BOSHQA TO'LOV ILOVALARI VA USULLARI
# ==============================================================================
D4 = "4. Boshqa To'lov Dasturlari"

# 4.1 Payme orqali to'lash
runner.test_case(
    D4, "4.1", "Paymedan to'lasa bo'ladimi",
    "paymedan to'lasam bo'ladimi yoki faqat clickmi",
    expected_intent="PAYMENT_METHOD_INQUIRY",
    response_validator=lambda msgs, text, s: "click" in text.lower() or "hisob raqam" in text.lower() or "payme" in text.lower()
)

# 4.2 Uzum / Alif / Anorbank
runner.test_case(
    D4, "4.2", "Uzum yoki Alif orqali to'lash",
    "uzum bankdan yoki alifdan o'tkazsak bo'ladimi",
    expected_intent="PAYMENT_METHOD_INQUIRY",
    response_validator=lambda msgs, text, s: "click" in text.lower() or "hisob raqam" in text.lower()
)

# 4.3 Shotdan to'lash (Hisob raqamdan to'lov)
runner.test_case(
    D4, "4.3", "Hisob raqamdan (shotdan) o'tkazma qilish",
    "korporativ kartadan emas shotdan rasmiy to'lasak bo'ladimi rekvizit bering",
    expected_intent="PAYMENT_METHOD_INQUIRY",
    response_validator=lambda msgs, text, s: "hisob raqam" in text.lower() or "rekvizit" in text.lower()
)

# ==============================================================================
# 5. KVITANSIYALAR VA CHEKLAR
# ==============================================================================
D5 = "5. Kvitansiya va Cheklar"

# 5.1 To'lov qildim (Chek tashlaymi)
runner.test_case(
    D5, "5.1", "Hozir pul to'ladim xabari",
    "men hozir 100 ming to'ladim kvitansiyasini tashlaymi",
    expected_intent="PAYMENT_MADE",
    response_validator=lambda msgs, text, s: "kvitansiya" in text.lower() or "chek" in text.lower()
)

# 5.2 Kvitansiyani yuklab olish videosi
runner.test_case(
    D5, "5.2", "Clickdan kvitansiya olish videosi",
    "clickdan to'lov kvitansiyasini qanday yuklab olsam bo'ladi",
    expected_intent="DOWNLOAD_RECEIPT_GUIDE",
    response_validator=lambda msgs, text, s: any("kvitansiya" in text.lower() or m.get("type") == "video_copy" for m in msgs)
)

# ==============================================================================
# 6. SUHBAT BOSHQARUVI, ODOD VA KONTEKST
# ==============================================================================
D6 = "6. Suhbat Boshqaruvi va Odob"

# 6.1 /salombot xotirani tozalash
runner.test_case(
    D6, "6.1", "/salombot buyrug'i",
    "/salombot",
    expected_intent="FORGET",
    response_validator=lambda msgs, text, s: "tozalandi" in text.lower() or "yangi mijoz" in text.lower()
)

# 6.2 Kutib turish (1 minut, topvolay)
runner.test_case(
    D6, "6.2", "Hozir tashlayman 1 minut topvolay",
    "hozir tashlayman 1 minut chekni topvolay",
    expected_intent="WAITING_PROMISE",
    response_validator=lambda msgs, text, s: "kutib turaman" in text.lower()
)

# 6.3 Salomlashish
runner.test_case(
    D6, "6.3", "Assalomu alaykum",
    "Assalomu alaykum",
    expected_intent="GREETING",
    response_validator=lambda msgs, text, s: "assalomu alaykum" in text.lower()
)

# 6.4 Minnatdorchilik
runner.test_case(
    D6, "6.4", "Katta rahmat tushundim",
    "Katta rahmat tushundim ishim bitdi",
    response_validator=lambda msgs, text, s: "arzimaydi" in text.lower() or "salomat" in text.lower() or "yordam" in text.lower() or len(msgs) > 0
)

# 6.5 Kompaniya ofisi / manzili
runner.test_case(
    D6, "6.5", "Ofisingiz qayerda lokatsiya tashlang",
    "ishxonalaring qayerda joylashgan lokatsiya bormi",
    expected_intent="OFFICE_LOCATION",
    response_validator=lambda msgs, text, s: "manzil" in text.lower() or "mo'ljal" in text.lower() or "telefon" in text.lower() or "ofis" in text.lower()
)

# 6.6 Sohaga mutlaqo aloqador bo'lmagan xabar
runner.test_case(
    D6, "6.6", "Sohaga aloqasiz xabar (Ob-havo)",
    "bugun havo juda sovuq bo'lyapti ertaga yomg'ir yog'adimi",
    response_validator=lambda msgs, text, s: "kassa" in text.lower() or "faqat" in text.lower() or "tushunmadim" in text.lower()
)

# ==============================================================================
# 7. KLAVIATURA TUGMALARI (KEYBOARD BUTTONS)
# ==============================================================================
D7 = "7. Klaviaturadagi Standart Tugmalar"

# 7.1 Tugma: To'lovlar tarixi
runner.test_case(
    D7, "7.1", "Tugma: To'lovlar tarixi va hisoboti",
    "📊 To'lovlar tarixi va hisoboti",
    response_validator=lambda msgs, text, s: "stir" in text.lower() or "inn" in text.lower() or "tarix" in text.lower()
)

# 7.2 Tugma: Yillik fiskal modul to'lovini tekshirish
runner.test_case(
    D7, "7.2", "Tugma: Yillik fiskal modul to'lovini tekshirish",
    "📟 Yillik fiskal modul to'lovini tekshirish",
    response_validator=lambda msgs, text, s: "fiskal modul" in text.lower() or "fm" in text.lower()
)

# 7.3 Tugma: Oylik abonent to'lovi hisob raqami
runner.test_case(
    D7, "7.3", "Tugma: Oylik abonent to'lovi hisob raqami",
    "💳 Oylik abonent to'lovi hisob raqami",
    response_validator=lambda msgs, text, s: "oylik" in text.lower() or any(m.get("type") == "video_copy" for m in msgs)
)

# 7.4 Tugma: Yillik fiskal modul to'lovi hisob raqami
runner.test_case(
    D7, "7.4", "Tugma: Yillik fiskal modul to'lovi hisob raqami",
    "🧾 Yillik fiskal modul to'lovi hisob raqami",
    response_validator=lambda msgs, text, s: "yillik" in text.lower() or "fiskal modul" in text.lower() or any(m.get("type") == "video_copy" for m in msgs)
)

# 7.5 Tugma: Soat va vaqtni to'g'rilash
runner.test_case(
    D7, "7.5", "Tugma: Soat va vaqtni to'g'rilash",
    "🕒 Soat va vaqtni to'g'rilash",
    response_validator=lambda msgs, text, s: any("12341234" in text or m.get("type") == "video_copy" for m in msgs)
)

# ==============================================================================
# 8. MULTI-INTENT (BIR XABARDA IKKITA SAVOL)
# ==============================================================================
D8 = "8. Multi-Intent (Bir nechta savol)"

# 8.1 Oylik to'lov va Soat xatosi
runner.test_case(
    D8, "8.1", "Oylik to'lov qanday to'lanadi va soatni to'g'irlash",
    "oylik to'lovni qanday to'layman? va yana kassa apparatimiz soati orqada qolib ketgan",
    response_validator=lambda msgs, text, s: ("oylik" in text.lower() or "click" in text.lower()) and ("soat" in text.lower() or "12341234" in text or any(m.get("type") == "video_copy" for m in msgs))
)

# ==============================================================================
# OUTPUT RESULTS
# ==============================================================================
print("=" * 70)
print(f"JAMI TESTLAR SONI: {runner.total_tests}")
print(f"MUVAFFAQIYATLI (PASSED): {runner.passed_tests}")
print(f"XATOLIKLAR (FAILED): {len(runner.failed_tests)}")
print("=" * 70)

for d, res in runner.domain_results.items():
    status = "✅ 100% OK" if len(res["failures"]) == 0 else f"⚠️ {len(res['failures'])} ta xatolik"
    print(f"\n📂 {d}: {res['passed']}/{res['total']} ({status})")
    for f in res["failures"]:
        print(f"   ❌ [{f['id']}] {f['name']}: {f['error']}")

if runner.failed_tests:
    with open("audit_fail_report.json", "w", encoding="utf-8") as f:
        json.dump(runner.failed_tests, f, ensure_ascii=False, indent=2)
    print("\nXatoliklar tafsilotlari 'audit_fail_report.json' fayliga saqlandi.")
else:
    print("\n🎉 Barcha sohalar bo'yicha testlar 100% muvaffaqiyatli o'tdi!")
