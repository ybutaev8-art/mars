from ai_service import ai_service
from bot import MarsBotEngine
from session_manager import session_mgr

bot = MarsBotEngine()
text = "time past dib ashebka chiqarabdida aparatimiz"
norm = bot.normalize_text(text)
print("NORM:", repr(norm))
print("is_time_past_error:", bot.is_time_past_error(text))
print("is_clock_problem_query:", bot.is_clock_problem_query(norm, text))
print("is_payment_history_query:", bot.is_payment_history_query(norm))

session = session_mgr.get_session(1966874161)
res = ai_service.analyze_message(text, session=session)
print("ai_service analysis:", res)
