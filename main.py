import os, logging, warnings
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
        [KeyboardButton("📄 داير CV"), KeyboardButton("📚 داير بحث")],
        [KeyboardButton("🎬 داير سكربت"), KeyboardButton("🎨 تصميم")],
        [KeyboardButton("💰 الأسعار"), KeyboardButton("📦 تتبع طلبي")],
        [KeyboardButton("⭐ عروض اليوم"), KeyboardButton("👨‍💼 كلم المدير")],
    ], resize_keyboard=True)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.effective_user.first_name
    await update.message.reply_text(
        f"أهلاً بيك يا {name} 🔥🔥\n\nنورتنا في *خدمة برو - Khidma Pro* 🇸🇩\nأسرع خدمة في السودان للطلاب وأصحاب المشاريع\n\n🏆 *ليه الناس بتختارنا؟*\n✅ شغل احترافي 100%\n✅ تسليم سريع\n✅ دفع ساهل: بنكك - {BANK_ACCOUNT} باسم {BANK_NAME}\n✅ تعديل مجاني لو ما عجبك\n\n👇 *اختار من تحت داير شنو:*",
        parse_mode="Markdown", reply_markup=main_keyboard())

async def smart_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.lower().strip()
    name = update.effective_user.first_name
    if text in ["سلام", "السلام عليكم", "هاي", "هلا", "مرحبا", "hi", "hello", "السلام"]:
        await update.message.reply_text(f"وعليكم السلام يا {name} 😍 نورتنا والله!\n\nداير شنو الليلة؟ CV ولا بحث ولا سكربت؟ اختار من الأزرار تحت 👇", reply_markup=main_keyboard()); return
    if any(w in text for w in ["شكرا", "تسلم", "ممتاز", "رهيب", "ظابط"]):
        await update.message.reply_text(f"العفو يا {name} ❤️ ده واجبنا", reply_markup=main_keyboard()); return
    if "سعر" in text or "كم" in text or "💰" in text:
        await update.message.reply_text("💰 *قائمة الأسعار:*\n\n📄 CV: 10,000 ج\n📚 بحث: من 15,000 ج\n🎬 سكربت: من 8,000 ج\n🎨 تصميم: 5,000 ج\n🌍 ترجمة: 3,000 ج / صفحة\n📊 عرض تقديمي: 12,000 ج\n\n🔥 *عرض اليوم: اطلب CV + بحث وخصم 20%!*", parse_mode="Markdown", reply_markup=main_keyboard()); return
    if "عرض" in text or "تخفيض" in text or "خصم" in text or "⭐" in text:
        await update.message.reply_text("⭐ *عروض اليوم:*\n\n🔥 1- اطلب 2 CV والتالت مجاناً\n🔥 2- بحث + PowerPoint مجاناً\n🔥 3- أول طلب خصم 10% - كود: `NEW10`", parse_mode="Markdown", reply_markup=main_keyboard()); return
    if "تتبع" in text or "طلبي" in text:
        await update.message.reply_text(f"📦 *تتبع طلبك:*\n\nاكتب رقم الطلب حقك، أو راسلنا واتساب: {WHATSAPP}", reply_markup=main_keyboard()); return
    if "مدير" in text or "انسان" in text or "بشر" in text or "زول" in text or "👨‍💼" in text:
        await update.message.reply_text(f"👨‍💼 *تمام، حولتك للمدير*\n\nاكتب مشكلتك هنا، أو واتساب: {WHATSAPP}\n⏰ من 8 صباحاً لـ 11 مساءً", reply_markup=main_keyboard()); return
    if "cv" in text or "سي في" in text or "سيرة" in text or "📄" in text:
        await update.message.reply_text(PRICES["cv"], parse_mode="Markdown")
        await update.message.reply_text("تمام يا بطل! 👌\n\n*اسمك الكامل شنو؟* اكتبو زي ما داير يظهر في الـ CV\n\nلو داير تطلب رسمي اكتب /order", parse_mode="Markdown"); return
    if "بحث" in text or "📚" in text:
        await update.message.reply_text(PRICES["بحث"], parse_mode="Markdown")
        await update.message.reply_text("ممتاز! 📚\n\n*عنوان البحث شنو؟ وجامعتك شنو؟*", parse_mode="Markdown"); return
    if "سكربت" in text or "فيديو" in text or "🎬" in text:
        await update.message.reply_text(PRICES["سكربت"], parse_mode="Markdown")
        await update.message.reply_text("فكرة رهيبة! 🎬\n\n*الفيديو عن شنو؟ ولأي منصة؟*", parse_mode="Markdown"); return
    await update.message.reply_text(f"تمام يا {name} 👌\n\nاختار من الأزرار تحت:\n📄 داير CV\n📚 داير بحث\n🎬 داير سكربت", reply_markup=main_keyboard())

async def order_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔥 *يلا نبدأ طلبك!*\n\nاسمك الكامل شنو؟", parse_mode="Markdown"); return NAME
async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["name"] = update.message.text
    await update.message.reply_text(f"تشرفنا يا {update.message.text} ❤️\n\nرقم الواتساب حقك شنو؟"); return PHONE
async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["phone"] = update.message.text
    await update.message.reply_text("ممتاز 👌\n\nاشرح لي طلبك بالتفصيل:"); return SERVICE_DETAILS
async def get_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["details"] = update.message.text
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("💳 بنكك - Bankak", callback_data="pay_bankak")],[InlineKeyboardButton("⚡ فوري - Fawry", callback_data="pay_fawry")],[InlineKeyboardButton("💵 كاش عند الاستلام", callback_data="pay_cash")]])
    await update.message.reply_text("آخر خطوة! 💳\n\nحتدفع كيف؟", reply_markup=keyboard); return PAYMENT
async def payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query; await query.answer(); method = query.data
    pay_text = {"pay_bankak": f"💳 بنكك\nرقم الحساب: {BANK_ACCOUNT}\nالاسم: {BANK_NAME}\nرسل الأشعار هنا أو واتساب {WHATSAPP}","pay_fawry": f"⚡ فوري\nرقم: {WHATSAPP}","pay_cash": "💵 كاش عند الاستلام"}[method]
    data = context.user_data
    await query.edit_message_text(f"🎉 *تم استلام طلبك يا {data.get('name')}!*\n\n{pay_text}\n\n📦 رقم طلبك: #KH"+str(update.effective_user.id)[-4:]+"\n⏰ حنبدأ طوالي.", parse_mode="Markdown")
    return ConversationHandler.END
async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("تمام، لغينا الطلب. اكتب /start", reply_markup=main_keyboard()); return ConversationHandler.END
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    print(f"خطأ: {context.error}")
def main():
    app = ApplicationBuilder().token(TOKEN).build()
    conv = ConversationHandler(entry_points=[CommandHandler("order", order_start)], states={NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)], PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_phone)], SERVICE_DETAILS: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_details)], PAYMENT: [CallbackQueryHandler(payment_callback)]}, fallbacks=[CommandHandler("cancel", cancel)], per_message=False)
    app.add_handler(CommandHandler("start", start)); app.add_handler(conv); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, smart_reply)); app.add_error_handler(error_handler)
    print("البوت شغال..."); app.run_polling(drop_pending_updates=True)
if __name__ == "__main__": main()
