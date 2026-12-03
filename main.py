import os, logging, warnings, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
warnings.filterwarnings("ignore")
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters, ConversationHandler

TOKEN = os.getenv("TOKEN")
ADMIN_ID = 123456789
BANK_ACCOUNT = "9879847"
BANK_NAME = "عبدالله ادم محمد سليمان"
WHATSAPP = "+249900623733"

logging.basicConfig(level=logging.INFO)
NAME, PHONE, SERVICE_DETAILS, PAYMENT = range(4)

PRICES = {
    "cv": "🔥 *CV احترافي - 10,000 ج*\n✅ تصميم عالمي ATS\n✅ بالعربي + انجليزي\n✅ تعديل مجاني مرة\n⏰ الاستلام: 24 ساعة",
    "بحث": "📚 *بحث جامعي - من 15,000 ج*\n✅ توثيق APA\n✅ خالي من السرقة الأدبية\n✅ PowerPoint مجاناً\n⏰ الاستلام: 2-3 أيام",
    "سكربت": "🎬 *سكربت فيديو / اعلان - من 8,000 ج*\n✅ هوك يشد المشاهد\n✅ سكربت كامل + كابشن\n⏰ الاستلام: نفس اليوم",
}

def main_keyboard():
    return ReplyKeyboardMarkup([
        [KeyboardButton("📄 CV احترافي"), KeyboardButton("📚 بحث جامعي")],
        [KeyboardButton("🎬 سكربت فيديو"), KeyboardButton("💬 واتساب")],
        [KeyboardButton("ℹ️ عن الخدمة")],
    ], resize_keyboard=True)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "أهلاً بيك في *خدمة* ✨\nاكتب لي عايز شنو بالعربي، أو اختار من الأزرار تحت 👇\nمثال: عايز بحث، عايز CV",
        reply_markup=main_keyboard(), parse_mode="Markdown"
    )
    return ConversationHandler.END

async def show_service(update: Update, context: ContextTypes.DEFAULT_TYPE, key):
    text = PRICES[key]
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ اطلب الخدمة دي", callback_data=f"order_{key}")],
        [InlineKeyboardButton("🔙 رجوع", callback_data="back")],
    ])
    if update.callback_query:
        await update.callback_query.answer()
        try:
            await update.callback_query.edit_message_text(text, reply_markup=kb, parse_mode="Markdown")
        except:
            await update.callback_query.message.reply_text(text, reply_markup=kb, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=kb, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data
    if data == "back":
        await q.answer()
        await q.edit_message_text("اختار من القائمة تحت 👇")
        return ConversationHandler.END
    if data.startswith("order_"):
        key = data.replace("order_", "")
        context.user_data["service"] = key
        await q.answer()
        await q.edit_message_text("تمام! اكتب اسمك الكامل 👇")
        return NAME
    return ConversationHandler.END

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["name"] = update.message.text
    await update.message.reply_text("تمام يا " + update.message.text + "، رقم تلفونك / واتساب 👇")
    return PHONE

async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["phone"] = update.message.text
    await update.message.reply_text("ممتاز! هسي اكتب تفاصيل طلبك بالكامل 👇\nمثال: بحث عن طرق البحث في المعاجم، جامعة النيل الابيض")
    return SERVICE_DETAILS

async def get_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["details"] = update.message.text
    service = context.user_data.get("service", "")
    price_text = PRICES.get(service, "")
    await update.message.reply_text(
        f"فهمت عليك ✅\n{price_text}\n\n💳 *طريقة الدفع:*\nبنكك: {BANK_ACCOUNT}\nالاسم: {BANK_NAME}\n\nبعد تحول، رسل صورة الإشعار هنا 👇",
        parse_mode="Markdown"
    )
    return PAYMENT

async def get_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = context.user_data
    msg = f"🔔 *طلب جديد!*\n\n👤 الاسم: {u.get('name','')}\n📞 تلفون: {u.get('phone','')}\n🛠 الخدمة: {u.get('service','')}\n📝 التفاصيل: {u.get('details','')}"
    try:
        if update.message.photo:
            await context.bot.send_photo(chat_id=ADMIN_ID, photo=update.message.photo[-1].file_id, caption=msg, parse_mode="Markdown")
        else:
            await context.bot.send_message(chat_id=ADMIN_ID, text=msg + f"\n\n📎 رسالة: {update.message.text}", parse_mode="Markdown")
    except Exception as e:
        logging.error(e)
    await update.message.reply_text("✅ *تم استلام طلبك!* حنتواصل معاك في أقرب وقت ❤️", reply_markup=main_keyboard(), parse_mode="Markdown")
    context.user_data.clear()
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("تم الإلغاء، اختار من القائمة 👇", reply_markup=main_keyboard())
    return ConversationHandler.END

# ده البيفهم كلامك الحر
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t = (update.message.text or "").strip()
    low = t.lower()
    # لو هو جوه محادثة طلب، ما تقاطعو
    if context.user_data.get("service") and "name" not in context.user_data:
        return
    if "بحث" in t or "بحث" in low or "بحث جامعي" in t:
        await show_service(update, context, "بحث")
        return
    if "cv" in low or "سي في" in t or "سيرة" in t:
        await show_service(update, context, "cv")
        return
    if "سكربت" in t or "فيديو" in t or "اعلان" in t:
        await show_service(update, context, "سكربت")
        return
    if t == "📄 CV احترافي":
        await show_service(update, context, "cv"); return
    if t == "📚 بحث جامعي":
        await show_service(update, context, "بحث"); return
    if t == "🎬 سكربت فيديو":
        await show_service(update, context, "سكربت"); return
    if t == "💬 واتساب":
        await update.message.reply_text(f"راسلنا واتساب: {WHATSAPP}"); return
    if t == "ℹ️ عن الخدمة":
        await update.message.reply_text("خدمة - بنعمل ليك CV وبحوث وسكربتات بجودة عالية وبأسعار مناسبة."); return
    # أي كلام تاني ما مفهوم
    await update.message.reply_text(
        f"فهمتك بتقول: {t} 🙂\n\nعايز شنو بالضبط؟\nاكتب: عايز بحث / عايز CV / عايز سكربت\nأو دوس على زر من تحت 👇",
        reply_markup=main_keyboard()
    )

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"Bot is running")
    def log_message(self, *args): pass

def run_server():
    port = int(os.getenv("PORT", 10000))
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()

if __name__ == "__main__":
    threading.Thread(target=run_server, daemon=True).start()
    conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(button_handler)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_phone)],
            SERVICE_DETAILS: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_details)],
            PAYMENT: [MessageHandler(filters.PHOTO | (filters.TEXT & ~filters.COMMAND), get_payment)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv)  # المحادثة أولاً
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))  # الكلام الحر بعدها
    print("البوت شغال...")
    app.run_polling()
