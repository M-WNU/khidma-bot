import os, logging, warnings, threading, re
from http.server import BaseHTTPRequestHandler, HTTPServer
warnings.filterwarnings("ignore")
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

TOKEN = os.getenv("TOKEN")
ADMIN_ID = 2127744940
BANK_ACCOUNT = "9879847"
BANK_NAME = "عبدالله ادم محمد سليمان"
WHATSAPP = "+249900623733"
logging.basicConfig(level=logging.INFO)

PRICES = {
    "cv": "🔥 *CV احترافي - 10,000 ج*\n✅ تصميم عالمي ATS\n✅ بالعربي + انجليزي\n✅ تعديل مجاني مرة\n⏰ الاستلام: 24 ساعة",
    "بحث": "📚 *بحث جامعي - من 15,000 ج*\n✅ توثيق APA\n✅ خالي من السرقة الأدبية\n✅ PowerPoint مجاناً\n⏰ الاستلام: 2-3 أيام",
    "سكربت": "🎬 *سكربت فيديو / اعلان - من 8,000 ج*\n✅ هوك يشد المشاهد\n✅ سكربت كامل + كابشن\n⏰ الاستلام: نفس اليوم",
    "ترجمة": "🌐 *ترجمة احترافية - من 5,000 ج*\n✅ عربي / انجليزي\n✅ مراجعة مجانية\n⏰ الاستلام: نفس اليوم",
    "عرض": "📊 *عرض تقديمي PowerPoint - من 7,000 ج*\n✅ تصميم عصري\n✅ انفوجرافيك\n⏰ الاستلام: 24 ساعة",
}

# ===== تطبيع اللغة العربية =====
def normalize(text: str) -> str:
    t = text.lower().strip()
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    t = t.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    t = re.sub(r"[^\w\s]", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t

def contains(text_norm: str, words: list) -> bool:
    return any(w in text_norm for w in words)

# ===== قواميس شاملة لكل الطلبات =====
INTENTS = {
    "بحث": ["بحث", "بحس", "بحوث", "بحث جامعي", "بحث تخرج", "مشروع تخرج", "رساله", "رسالة", "ماجستير", "دكتوراه", "ورقه", "ورقة", "واجب", "تكليف", "بحث علمي", "بحث اكاديمي", "بحث جامعه", "سمنار", "سيمنار", "بحثي"],
    "cv": ["cv", "سي في", "سيره", "سيرة", "سيره ذاتيه", "سيره ذاتية", "سيرتي", "سيرتى", "resume", "c v", "ملف تعريف", "تقديم وظيفه", "تقديم وظيفة", "وظيفه", "وظيفة", "شغل", "توظيف"],
    "سكربت": ["سكربت", "سكريبت", "سيناريو", "فيديو", "فيديوهات", "اعلان", "إعلان", "ريلز", "تيك توك", "محتوي", "محتوى", "يوتيوب", "تصوير", "مونتاج", "مقطع", "كابشن", "هوك", "اعلانات"],
    "ترجمة": ["ترجمه", "ترجمة", "ترجم", "ترانسليت", "translate", "انجليزي", "انكليزي", "عربي", "لغه", "لغة"],
    "عرض": ["عرض", "باوربوينت", "بوربوينت", "برزنتيشن", "بريزنتيشن", "شرائح", "سلايد", "presentation", "عرض تقديمي"],
    "واتساب": ["واتس", "واتساب", "واتس اب", "رقمك", "تواصل", "اتصل", "تلفونك", "جوالك"],
    "سعر": ["سعر", "بكم", "كم سعر", "تكلفه", "تكلفة", "اسعار", "قروش", "جنيه", "تدفع", "دفع"],
    "سلام": ["سلام", "هلا", "هاي", "اهلا", "مرحبا", "صباح", "مساء", "كيفك", "ازيك", "شلونك", "هلو"],
    "شكر": ["شكرا", "شكر", "ممتاز", "تمام", "جميل", "روعه", "رائع", "ماشاء الله"],
    "مساعدة": ["مساعده", "ساعدني", "ممكن", "عندك شنو", "خدماتك", "بتعمل شنو", "شنو عندك", "شنو بتقدم"],
}

# كلمات الطلب بكل اللهجات
REQUEST_WORDS = ["داير", "عايز", "عاوز", "ابغي", "ابغى", "بدي", "اري", "اريد", "احتاج", "احتج", "راغب", "ودي", "نفسي", "ممكن تعمل", "اعملي", "اعمل لي", "سوي لي", "عايز اعمل", "داير اعمل", "عايزه", "دايره", "ابي", "ابي اعمل", "لو سمحت", "ممكن"]

def detect_intent(raw: str) -> str | None:
    n = normalize(raw)
    for intent, words in INTENTS.items():
        norm_words = [normalize(w) for w in words]
        if contains(n, norm_words):
            return intent
    return None

def main_keyboard():
    return ReplyKeyboardMarkup([
        [KeyboardButton("📚 داير بحث"), KeyboardButton("📄 داير CV")],
        [KeyboardButton("🎬 داير سكربت"), KeyboardButton("🌐 داير ترجمة")],
        [KeyboardButton("📊 داير عرض"), KeyboardButton("💬 واتساب")],
    ], resize_keyboard=True)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    context.user_data["step"] = "idle"
    await update.message.reply_text(
        "أهلاً بيك في *خدمة* ✨\n\nاكتب لي بالعربي زي ما بتتكلم عادي 👇\n• داير بحث\n• عايز CV\n• ابغى سكربت\n• محتاج ترجمة\n• بكم البحث؟",
        reply_markup=main_keyboard(), parse_mode="Markdown"
    )

async def show_service(update: Update, context: ContextTypes.DEFAULT_TYPE, key):
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ اطلب الخدمة دي", callback_data=f"order_{key}")]])
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(PRICES[key], reply_markup=kb, parse_mode="Markdown")
    else:
        await update.message.reply_text(PRICES[key], reply_markup=kb, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data.startswith("order_"):
        key = q.data.replace("order_", "")
        context.user_data["service"] = key
        context.user_data["step"] = "name"
        await q.message.reply_text(f"ممتاز! اخترت *{key}* ✅\n\nاكتب اسمك الكامل 👇", parse_mode="Markdown")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t = (update.message.text or "").strip()
    n = normalize(t)
    step = context.user_data.get("step", "idle")
    service = context.user_data.get("service", "")

    # === 1. لو جوه طلب، افهم الرد على السؤال ===
    if step == "name":
        context.user_data["name"] = t
        context.user_data["step"] = "phone"
        await update.message.reply_text(f"تمام يا {t} 👌\nرقم تلفونك / واتساب شنو؟")
        return
    if step == "phone":
        # لو كتب رقم او كلام فيه رقم
        context.user_data["phone"] = t
        context.user_data["step"] = "details"
        if service == "بحث":
            await update.message.reply_text("ممتازا! 👌\n\n*عنوان البحث شنو؟ وجامعتك شنو؟ واي سنة؟*\nاكتبهم في رسالة واحدة 👇\nمثال: عن اللغة العربية، جامعة النيل الابيض، سنة تالتة", parse_mode="Markdown")
        elif service == "cv":
            await update.message.reply_text("تمام! 👌\n*اكتب تفاصيل الـ CV:*\nتخصصك شنو؟ خريج اي جامعة؟ خبرتك كم سنة؟", parse_mode="Markdown")
        elif service == "سكربت":
            await update.message.reply_text("تمام! 👌\n*السكربت عن شنو؟*\nالمنتج شنو؟ الفيديو دقيقة كم؟ وموجه لمنو؟", parse_mode="Markdown")
        elif service == "ترجمة":
            await update.message.reply_text("تمام! 👌\nرسل النص العايز تترجمو، ومن ياتو لغة لياتو لغة؟", parse_mode="Markdown")
        elif service == "عرض":
            await update.message.reply_text("تمام! 👌\n*العرض عن شنو؟ وكم شريحة عايز؟ ولأي مادة؟*", parse_mode="Markdown")
        else:
            await update.message.reply_text("تمام! اكتب تفاصيل طلبك كاملة 👇")
        return
    if step == "details":
        context.user_data["details"] = t
        context.user_data["step"] = "payment"
        await update.message.reply_text(
            f"فهمت عليك ✅\nالتفاصيل: {t}\n\n💳 *طريقة الدفع:*\nبنكك: {BANK_ACCOUNT}\nالاسم: {BANK_NAME}\n\nبعد تحول، رسل صورة الإشعار هنا 👇",
            parse_mode="Markdown"
        )
        return
    if step == "payment":
        msg = f"🔔 *طلب جديد!*\n\n👤 الاسم: {context.user_data.get('name','')}\n📞 تلفون: {context.user_data.get('phone','')}\n🛠 الخدمة: {service}\n📝 التفاصيل: {context.user_data.get('details','')}"
        try:
            if update.message.photo:
                await context.bot.send_photo(chat_id=ADMIN_ID, photo=update.message.photo[-1].file_id, caption=msg, parse_mode="Markdown")
            else:
                await context.bot.send_message(chat_id=ADMIN_ID, text=msg + f"\n\n📎 رسالة: {t}", parse_mode="Markdown")
        except Exception as e:
            logging.error(e)
        context.user_data.clear(); context.user_data["step"] = "idle"
        await update.message.reply_text("✅ *تم استلام طلبك!* حنتواصل معاك في أقرب وقت ❤️", reply_markup=main_keyboard(), parse_mode="Markdown")
        return

    # === 2. لو ما جوه طلب - افهم النية ===
    intent = detect_intent(t)

    if intent == "سلام":
        await update.message.reply_text("أهلاً أهلاً نورتني ✨\nعايز شنو اليوم؟ بحث ولا CV ولا سكربت؟", reply_markup=main_keyboard())
        return
    if intent == "شكر":
        await update.message.reply_text("العفو يا غالي ❤️ في خدمتك دايماً، لو احتجت شي تاني اكتب لي.")
        return
    if intent == "مساعدة" or intent == "سعر":
        await update.message.reply_text(
            "عندنا 5 خدمات 👇\n\n📚 بحث جامعي - من 15,000 ج\n📄 CV - 10,000 ج\n🎬 سكربت - من 8,000 ج\n🌐 ترجمة - من 5,000 ج\n📊 عرض PowerPoint - من 7,000 ج\n\nاكتب: داير بحث / داير CV / داير سكربت",
            reply_markup=main_keyboard()
        )
        return
    if intent == "واتساب":
        await update.message.reply_text(f"راسلنا واتساب طوالي: {WHATSAPP}")
        return
    if intent in ["بحث", "cv", "سكربت", "ترجمة", "عرض"]:
        context.user_data["service"] = intent
        # لو كتب تفاصيل مع الطلب طوالي، احفظها
        # مثال: داير بحث عن اللغة العربية جامعة النيل الابيض
        extra = t
        for w in REQUEST_WORDS:
            extra = extra.replace(w, "")
        if len(extra.strip()) > 8 and intent == "بحث":
            context.user_data["details_hint"] = extra.strip()
        await show_service(update, context, intent)
        return

    # === 3. لو ما فهم - اسألو بطريقة ذكية ===
    await update.message.reply_text(
        f"معليش ما فهمتك بالضبط 🙂\nانت قلت: {t}\n\nقصدك شنو؟\n• داير بحث؟\n• داير CV؟\n• داير سكربت؟\n• داير ترجمة؟\n\nاكتبها زي ما بتنطقها عادي 👇",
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
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(filters.PHOTO, handle_text))
    print("البوت شغال...")
    app.run_polling()
