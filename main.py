import os, re, logging
from datetime import datetime, date
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
from PIL import Image
import pytesseract

TOKEN = os.environ.get("BOT_TOKEN", "ضع_التوكن_هنا")
ADMIN_ID = 2127744940
BANKAK_NUMBER = "0900623733"
BANKAK_NAME = "محمود عبدالله"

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

# ===== OCR =====
def read_bankak_receipt(image_path):
    try:
        img = Image.open(image_path)
        # تحسين الصورة للقراءة
        img = img.convert("L")
        text = pytesseract.image_to_string(img, lang="ara+eng")
    except Exception as e:
        return {"error": f"ما قدرت اقرا الصورة: {e}", "raw": ""}

    # استخراج المبلغ - بفتش عن ارقام جنب جنيه / SDG / المبلغ
    amounts = re.findall(r'(\d[\d,]*\.?\d*)', text)
    amounts_clean = []
    for a in amounts:
        try:
            v = float(a.replace(",", ""))
            if 100 <= v <= 1000000:
                amounts_clean.append(v)
        except: pass

    # اكبر مبلغ هو غالبا مبلغ التحويل
    amount = max(amounts_clean) if amounts_clean else 0

    # استخراج التاريخ
    date_match = re.search(r'(\d{4}[-/]\d{1,2}[-/]\d{1,2})|(\d{1,2}[-/]\d{1,2}[-/]\d{4})|(\d{1,2}\s+\w+\s+\d{4})', text)
    date_str = date_match.group(0) if date_match else ""

    # استخراج رقم العملية
    trx_match = re.search(r'(\d{8,})', text)
    trx_id = trx_match.group(0) if trx_match else "غير واضح"

    return {
        "amount": amount,
        "date_str": date_str,
        "trx_id": trx_id,
        "raw": text,
        "sender_name_in_receipt": text[:500]
    }

def check_receipt(ocr_result, expected_price):
    today = date.today()
    amount = ocr_result.get("amount", 0)
    diff = amount - expected_price

    result = {}
    result["amount"] = amount
    result["expected"] = expected_price
    result["diff"] = diff

    if amount == 0:
        result["status"] = "not_read"
        result["msg"] = "❌ ما قدرت اقرا المبلغ من الصورة، رسل صورة أوضح أو اكتب المبلغ يدوي"
        return result

    if diff == 0:
        result["status"] = "exact"
        result["msg"] = f"✅ المبلغ مطابق تماما: {amount:,.0f} جنيه"
    elif diff > 0:
        result["status"] = "over"
        result["msg"] = f"➕ حولت زيادة: {diff:,.0f} جنيه\nالمطلوب: {expected_price:,.0f} | الحولتو: {amount:,.0f}\nح نرجع ليك الزيادة أو نحسبها ليك في خدمة تانية"
    else:
        result["status"] = "under"
        result["msg"] = f"❌ المبلغ ناقص: {abs(diff):,.0f} جنيه\nالمطلوب: {expected_price:,.0f} | الحولتو: {amount:,.0f}\nكمل باقي المبلغ ورسل اشعار جديد"

    # فحص التاريخ - لو لقى تاريخ قديم
    date_str = ocr_result.get("date_str", "")
    if date_str:
        # لو التاريخ ما فيهو تاريخ اليوم، نحذر
        today_str1 = today.strftime("%Y-%m-%d")
        today_str2 = today.strftime("%d/%m/%Y")
        today_str3 = today.strftime("%d-%m-%Y")
        if today_str1 not in date_str and today_str2 not in date_str and today_str3 not in date_str:
            # ما بنرفض طوالي، بننبه الادمن
            result["date_warning"] = f"⚠️ تاريخ الاشعار: {date_str} - ما مطابق ليوم اليوم {today_str1}، راجعو يا ادمن"
        else:
            result["date_warning"] = f"✅ التاريخ مطابق ليوم اليوم: {date_str}"
    else:
        result["date_warning"] = "⚠️ ما قدرت اقرا التاريخ من الصورة، الادمن يراجعو"

    return result

# ===== البوت =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("📄 بحث", callback_data="service_بحث")],
        [InlineKeyboardButton("📝 سيرة ذاتية", callback_data="service_سيرة ذاتية")],
        [InlineKeyboardButton("🎬 سكريبت", callback_data="service_سكريبت")],
        [InlineKeyboardButton("📊 عرض تقديمي", callback_data="service_عرض تقديمي")],
        [InlineKeyboardButton("📚 تلخيص", callback_data="service_تلخيص")],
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
        # ابلغ الزبون
        try:
            await context.bot.send_message(chat_id=order["user_id"], text=f"✅ تم تأكيد دفعك يا {order['name']}!\n\nخدمتك: {order['service']}\nالمبلغ: {order['amount']:,.0f} جنيه\n\nح نبدا في شغلك هسي وح نرسلو ليك هنا، شكرا ليك في خِدمة ✨")
        except: pass
        await query.message.reply_text(f"✅ تم تأكيد الطلب {order_id} والزبون اتبلغ")
        return

    if data.startswith("reject_"):
        order_id = data.replace("reject_", "")
        order = orders.get(order_id)
        if not order:
            await query.message.reply_text("الطلب ما موجود")
            return
        try:
            await context.bot.send_message(chat_id=order["user_id"], text=f"❌ للاسف اشعارك ما اتأكد يا {order['name']}.\n\nراجع الاشعار ورسلو تاني، أو تواصل مع الادمن: 0900623733")
        except: pass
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
        await update.message.reply_text(f"✅ تمام!\n\nالخدمة: {data['service']}\nالسعر: {price:,} جنيه\n\nحول على بنكك:\n📱 {BANKAK_NUMBER}\n👤 {BANKAK_NAME}\n\nوبعدها رسل صورة الاشعار هنا 👇")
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

    await update.message.reply_text("⏳ جاري قراءة الاشعار والتأكد منو... ثواني بس")

    photo = update.message.photo[-1]
    file = await photo.get_file()
    path = f"/tmp/receipt_{uid}.jpg"
    await file.download_to_drive(path)

    # قراءة الاشعار
    ocr = read_bankak_receipt(path)
    check = check_receipt(ocr, expected)

    # حفظ الطلب
    order_id = f"{uid}_{datetime.now().strftime('%H%M%S')}"
    orders[order_id] = {
        "user_id": uid,
        "name": data["name"],
        "phone": data["phone"],
        "service": service,
        "details": data["details"],
        "amount": check["amount"],
        "expected": expected,
        "diff": check["diff"],
        "trx": ocr.get("trx_id"),
        "ocr_raw": ocr.get("raw", "")[:1000]
    }

    # رسالة للزبون
    msg_user = f"{check['msg']}\n\n"
    if "date_warning" in check:
        msg_user += f"{check['date_warning']}\n\n"
    msg_user += f"رقم العملية: {ocr.get('trx_id')}\n"

    if check["status"] == "under":
        msg_user += "\n❗ كمل باقي المبلغ ورسل اشعار جديد"
        await update.message.reply_text(msg_user)
        return

    if check["status"] == "not_read":
        msg_user += "\nرسل صورة أوضح، يكون فيها المبلغ ظاهر"
        await update.message.reply_text(msg_user)
        # برضو نرسل للادمن يراجع يدوي
    else:
        msg_user += "\n⏳ اشعارك وصل للادمن للتأكيد النهائي، ح نبلغك أول ما يتأكد ✅"
        await update.message.reply_text(msg_user)

    # رسالة للادمن مع زرين
    keyboard = [
        [InlineKeyboardButton("✅ تأكيد الدفع", callback_data=f"approve_{order_id}")],
        [InlineKeyboardButton("❌ رفض", callback_data=f"reject_{order_id}")],
    ]
    admin_msg = f"""🔔 طلب جديد + اشعار بنكك!

🆔 رقم الطلب: {order_id}
👤 الاسم: {data['name']}
📞 تلفون: {data['phone']}
🛠 الخدمة: {service}
📝 التفاصيل: {data['details']}

💰 الفحص التلقائي:
- المطلوب: {expected:,} جنيه
- المحول: {check['amount']:,.0f} جنيه
- الفرق: {check['diff']:,.0f} جنيه
- الحالة: {check['msg']}
- {check.get('date_warning','')}
- رقم العملية: {ocr.get('trx_id')}

📄 النص المقروء من الاشعار:
{ocr.get('raw','')[:500]}
"""
    try:
        await context.bot.send_photo(chat_id=ADMIN_ID, photo=update.message.photo[-1].file_id, caption=admin_msg, reply_markup=InlineKeyboardMarkup(keyboard))
    except Exception as e:
        await context.bot.send_message(chat_id=ADMIN_ID, text=admin_msg + f"\nخطأ في ارسال الصورة: {e}", reply_markup=InlineKeyboardMarkup(keyboard))

    # اعادة تعيين
    user_data[uid] = {"step": "done"}

def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("Bot started...")
    app.run_polling()

if __name__ == "__main__":
    main()
