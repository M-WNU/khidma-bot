import os, re, logging, requests, difflib
from datetime import datetime, date
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = 2127744940
BANKAK_NUMBER = "0900623733"
BANKAK_NAME = "عبدالله ادم محمد سليمان"

PRICES = {
    "بحث": 15000,
    "سيرة ذاتية": 8000,
    "سكريبت": 12000,
    "عرض تقديمي": 10000,
    "تلخيص": 7000,
}

logging.basicConfig(level=logging.INFO)
user_data = {}
orders = {}

def normalize_arabic(text):
    if not text:
        return ""
    # امسح التشكيل والرموز المخفية
    text = re.sub(r'[\u064B-\u0652\u0670\u200c\u200d\ufeff\u00a0]', '', text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ٱ", "ا")
    text = text.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    text = text.replace("ـ", "").replace("عبد الله", "عبدالله").replace("عبداللة", "عبدالله")
    # امسح اي حاجة ما حرف عربي او رقم وخلي مسافة واحدة بس
    text = re.sub(r'[^\u0621-\u064A0-9 ]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def fuzzy_match(word, text, threshold=0.8):
    # قارن كلمة بكلمة، لو التشابه فوق 80% اقبلها
    for w in text.split():
        if difflib.SequenceMatcher(None, word, w).ratio() >= threshold:
            return True
    return False

def read_bankak_receipt(image_path):
    try:
        with open(image_path, 'rb') as f:
            r = requests.post(
                "https://api.ocr.space/parse/image",
                files={"file": f},
                data={"apikey": "helloworld", "language": "ara", "isOverlayRequired": False, "scale": True, "OCREngine": 2},
                timeout=30
            )
        data = r.json()
        text = ""
        if data.get("ParsedResults"):
            text = data["ParsedResults"][0].get("ParsedText", "")
    except Exception as e:
        return {"error": str(e), "raw": "", "amount": 0, "date_str": "", "trx_id": "غير واضح"}

    # المبلغ: فتش جمب كلمة المبلغ / Amount اولاً، عشان ما يلقط رقم التلفون او رقم العملية
    amount = 0
    m = re.search(r'(?:المبلغ|Amount|SDG|جنيه)[^\d]{0,20}(\d[\d,]*\.?\d*)', text, re.IGNORECASE)
    if m:
        try:
            amount = float(m.group(1).replace(",", ""))
        except:
            pass
    if amount == 0:
        amounts = re.findall(r'(\d[\d,]*\.?\d*)', text)
        candidates = []
        for a in amounts:
            try:
                v = float(a.replace(",", ""))
                # استبعد رقم التلفون ورقم العملية الكبير
                if 100 <= v <= 1000000 and v != 900623733:
                    candidates.append(v)
            except:
                pass
        amount = max(candidates) if candidates else 0

    date_match = re.search(r'(\d{4}[-/]\d{1,2}[-/]\d{1,2})|(\d{1,2}[-/]\d{1,2}[-/]\d{4})|(\d{2}-[A-Za-z]{3}-\d{4})', text)
    date_str = date_match.group(0) if date_match else ""
    trx_match = re.search(r'(\d{8,})', text)
    trx_id = trx_match.group(0) if trx_match else "غير واضح"

    return {"amount": amount, "date_str": date_str, "trx_id": trx_id, "raw": text}

def check_receipt_strict(ocr, expected_price):
    text = ocr.get("raw", "")
    norm = normalize_arabic(text)
    amount = ocr.get("amount", 0)
    today = date.today()

    # فحص الاسم مرن: كل جزء لازم يتلقي بنسبة تشابه 80% وفوق
    parts = ["عبدالله", "ادم", "محمد", "سليمان"]
    found = []
    for p in parts:
        if p in norm or fuzzy_match(p, norm):
            found.append(p)
    name_ok = len(found) >= 3  # اقبل لو 3 من 4 اجزاء موجودة، عشان خطأ OCR واحد ما يرفض الاشعار
    missing = [p for p in parts if p not in found]

    diff = amount - expected_price

    # فحص التاريخ: لازم يكون بتاع اليوم بالضبط
    date_ok = False
    date_msg = ""
    ds = ocr.get("date_str", "")
    if ds:
        try:
            parsed = None
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y", "%d-%m-%Y", "%Y/%m/%d"):
                try:
                    parsed = datetime.strptime(ds, fmt).date()
                    break
                except:
                    continue
            if parsed:
                if parsed == today:
                    date_ok = True
                    date_msg = f"✅ التاريخ: {ds}"
                else:
                    date_msg = f"❌ تاريخ الاشعار: {ds} - لازم يكون بتاع اليوم {today.strftime('%d-%b-%Y')}"
            else:
                date_msg = f"⚠️ ما قدرت اقرا التاريخ: {ds}"
        except:
            date_msg = f"⚠️ ما قدرت اقرا التاريخ: {ds}"
    else:
        date_msg = "⚠️ ما قدرت اقرا التاريخ"

    return {"name_ok": name_ok, "missing": missing, "found": found, "amount": amount, "expected": expected_price, "diff": diff, "date_msg": date_msg, "date_str": ds, "date_ok": date_ok, "raw_norm": norm}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("📄 بحث - 15,000", callback_data="service_بحث")],
        [InlineKeyboardButton("📝 سيرة ذاتية - 8,000", callback_data="service_سيرة ذاتية")],
        [InlineKeyboardButton("🎬 سكريبت - 12,000", callback_data="service_سكريبت")],
        [InlineKeyboardButton("📊 عرض تقديمي - 10,000", callback_data="service_عرض تقديمي")],
        [InlineKeyboardButton("📚 تلخيص - 7,000", callback_data="service_تلخيص")],
    ]
    await update.message.reply_text("أهلا بيك في *خِدمة* ✨\nاختر الخدمة:", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    uid = query.from_user.id
    if data.startswith("service_"):
        service = data.replace("service_", "")
        user_data[uid] = {"service": service, "step": "name"}
        await query.message.reply_text(f"اخترت: {service} - السعر: {PRICES[service]:,} جنيه\n\nاكتب اسمك الكامل:")
        return
    if data.startswith("approve_"):
        order_id = data.replace("approve_", "")
        order = orders.get(order_id)
        if not order:
            await query.message.reply_text("الطلب ما موجود")
            return
        try:
            await context.bot.send_message(chat_id=order["user_id"], text=f"✅ تم تأكيد دفعك يا {order['name']}!\nخدمتك: {order['service']}\nالمبلغ: {order['amount']:,.0f} جنيه\nح نبدا في شغلك هسي ✨")
        except:
            pass
        await query.message.reply_text(f"✅ تم تأكيد الطلب {order_id}")
        return
    if data.startswith("reject_"):
        order_id = data.replace("reject_", "")
        order = orders.get(order_id)
        if not order:
            await query.message.reply_text("الطلب ما موجود")
            return
        try:
            await context.bot.send_message(chat_id=order["user_id"], text=f"❌ للاسف اشعارك ما اتأكد يا {order['name']}.\nراجع الاشعار ورسلو تاني، أو تواصل مع الادمن: 0900623733")
        except:
            pass
        await query.message.reply_text(f"❌ تم رفض الطلب {order_id}")
        return

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.message.from_user.id
    text = update.message.text or ""
    if uid not in user_data:
        return
    data = user_data[uid]
    if data["step"] == "name":
        data["name"] = text
        data["step"] = "phone"
        await update.message.reply_text("تمام، اكتب رقم تلفونك:")
    elif data["step"] == "phone":
        data["phone"] = text
        data["step"] = "details"
        await update.message.reply_text("اكتب تفاصيل طلبك بالكامل:")
    elif data["step"] == "details":
        data["details"] = text
        data["step"] = "pay"
        price = PRICES[data["service"]]
        await update.message.reply_text(f"✅ تمام!\n\nالخدمة: {data['service']}\nالسعر: {price:,} جنيه\n\nحول على بنكك:\n📱 {BANKAK_NUMBER}\n👤 {BANKAK_NAME}\n\n⚠️ لازم تحول لنفس الاسم ده بالضبط ولنفس المبلغ\nوبعدها رسل صورة الاشعار هنا 👇")
    elif data["step"] == "pay":
        await update.message.reply_text("رسل صورة الاشعار، ما رسالة نصية 📸")

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.message.from_user.id
    if uid not in user_data or user_data[uid].get("step") != "pay":
        await update.message.reply_text("اول اختر خدمة من /start")
        return
    data = user_data[uid]
    service = data["service"]
    expected = PRICES[service]

    await update.message.reply_text("⏳ جاري قراءة الاشعار والتأكد من الاسم والمبلغ... ثواني بس")

    photo = update.message.photo[-1]
    file = await photo.get_file()
    path = f"/tmp/receipt_{uid}.jpg"
    await file.download_to_drive(path)

    ocr = read_bankak_receipt(path)
    chk = check_receipt_strict(ocr, expected)

    if not chk["name_ok"]:
        await update.message.reply_text(
            f"❌ الاشعار ده مرفوض!\n\n"
            f"السبب: الاسم في الاشعار ما مطابق\n"
            f"المطلوب: {BANKAK_NAME}\n"
            f"اللي اتقرا: {', '.join(chk['found']) if chk['found'] else 'ما اتقرا'} | الناقص: {', '.join(chk['missing'])}\n\n"
            f"لازم تحول لـ {BANKAK_NAME} فقط، ورسل اشعار جديد"
        )
        try:
            await context.bot.send_message(chat_id=ADMIN_ID, text=f"⚠️ محاولة اشعار باسم غلط!\n👤 الزبون: {data['name']} - {data['phone']}\n🛠 الخدمة: {service}\n💰 المبلغ المقروء: {chk['amount']:,.0f} | المطلوب: {expected:,}\n📄 النص: {ocr.get('raw','')[:400]}\n📄 النص المنظف: {chk.get('raw_norm','')[:400]}")
        except:
            pass
        return

    if not chk["date_ok"]:
        await update.message.reply_text(
            f"❌ الاشعار ده قديم / ما حق اليوم!\n\n"
            f"{chk['date_msg']}\n\n"
            f"رسل اشعار تحويل جديد بتاع اليوم"
        )
        return

    if chk["amount"] == 0:
        await update.message.reply_text("❌ ما قدرت اقرا المبلغ من الصورة، رسل صورة أوضح يكون المبلغ ظاهر فيها")
        return

    if chk["diff"] > 0:
        await update.message.reply_text(
            f"➕ حولت زيادة!\n\n"
            f"المطلوب: {expected:,} جنيه\n"
            f"الحولتو: {chk['amount']:,.0f} جنيه\n"
            f"الزيادة: {chk['diff']:,.0f} جنيه\n\n"
            f"حول المبلغ بالضبط {expected:,} ورسل اشعار جديد"
        )
        return

    if chk["diff"] < 0:
        await update.message.reply_text(
            f"❌ المبلغ ناقص!\n\n"
            f"المطلوب: {expected:,} جنيه\n"
            f"الحولتو: {chk['amount']:,.0f} جنيه\n"
            f"الناقص: {abs(chk['diff']):,.0f} جنيه\n\n"
            f"كمل باقي المبلغ {abs(chk['diff']):,.0f} ورسل اشعار جديد"
        )
        return

    order_id = f"{uid}_{datetime.now().strftime('%H%M%S')}"
    orders[order_id] = {"user_id": uid, "name": data["name"], "phone": data["phone"], "service": service, "details": data["details"], "amount": chk["amount"], "expected": expected, "diff": 0, "trx": ocr.get("trx_id")}

    await update.message.reply_text(
        f"✅ ممتاز! الاشعار صحيح 100%\n\n"
        f"👤 المستلم: {BANKAK_NAME} ✅\n"
        f"💰 المبلغ: {chk['amount']:,.0f} جنيه ✅\n"
        f"📅 {chk['date_msg']}\n"
        f"🔢 رقم العملية: {ocr.get('trx_id')}\n\n"
        f"⏳ وصل للادمن للتأكيد النهائي"
    )

    keyboard = [[InlineKeyboardButton("✅ تأكيد الدفع", callback_data=f"approve_{order_id}")], [InlineKeyboardButton("❌ رفض", callback_data=f"reject_{order_id}")]]
    admin_msg = f"""🔔 طلب جديد - اشعار صحيح ✅

🆔 {order_id}
👤 الاسم: {data['name']}
📞 تلفون: {data['phone']}
🛠 الخدمة: {service}
📝 التفاصيل: {data['details']}

✅ الفحص التلقائي:
- المستلم: {BANKAK_NAME} ✅
- المطلوب: {expected:,} | المحول: {chk['amount']:,.0f} | الفرق: 0 ✅
- {chk['date_msg']}
- رقم العملية: {ocr.get('trx_id')}

📄 النص المقروء:
{ocr.get('raw','')[:500]}
"""
    try:
        await context.bot.send_photo(chat_id=ADMIN_ID, photo=update.message.photo[-1].file_id, caption=admin_msg, reply_markup=InlineKeyboardMarkup(keyboard))
    except Exception as e:
        await context.bot.send_message(chat_id=ADMIN_ID, text=admin_msg, reply_markup=InlineKeyboardMarkup(keyboard))

    user_data[uid] = {"step": "done"}

def main():
    if not TOKEN:
        print("ERROR: BOT_TOKEN is missing in Environment Variables")
        return
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("Bot started...")
    app.run_polling()

if __name__ == "__main__":
    main()
