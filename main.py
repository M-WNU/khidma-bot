import os
import re
import sqlite3
import threading
import logging
from datetime import datetime, timedelta, date
import requests
from flask import Flask

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ConversationHandler, ContextTypes, filters

# ================== الاعدادات ==================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
OCR_API_KEY = os.environ.get("OCR_API_KEY", "helloworld")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ================== Keep Alive لـ Render ==================
app_flask = Flask(__name__)
@app_flask.route("/")
def home():
    return "Bot is alive!", 200

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)

threading.Thread(target=run_flask, daemon=True).start()

# ================== قاعدة البيانات ==================
DB_FILE = "orders.db"

def init_db():
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        name TEXT,
        phone TEXT,
        service TEXT,
        expected INTEGER,
        paid INTEGER,
        trx_id TEXT,
        status TEXT DEFAULT 'pending',
        photo_id TEXT,
        created_at TEXT
    )""")
    con.commit()
    con.close()

init_db()

def save_order(user_id, username, name, phone, service, expected, paid, trx_id, photo_id):
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("INSERT INTO orders (user_id, username, name, phone, service, expected, paid, trx_id, status, photo_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (user_id, username, name, phone, service, expected, paid, trx_id, 'pending', photo_id, datetime.now().strftime("%Y-%m-%d %H:%M")))
    oid = cur.lastrowid
    con.commit()
    con.close()
    return oid

def is_trx_used(trx_id):
    if not trx_id or len(trx_id) < 5:
        return False
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("SELECT id FROM orders WHERE trx_id=? AND status != 'rejected'", (trx_id,))
    row = cur.fetchone()
    con.close()
    return row is not None

def update_order_status(order_id, status):
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
    con.commit()
    con.close()

def get_order(order_id):
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("SELECT * FROM orders WHERE id=?", (order_id,))
    row = cur.fetchone()
    con.close()
    return row

def get_pending_orders():
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 20")
    rows = cur.fetchall()
    con.close()
    return rows

def get_today_stats():
    today = date.today().strftime("%Y-%m-%d")
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("SELECT COUNT(*), COALESCE(SUM(paid),0) FROM orders WHERE created_at LIKE ? AND status='approved'", (today+"%",))
    approved = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM orders WHERE created_at LIKE ?", (today+"%",))
    total = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders WHERE status='pending'")
    pending = cur.fetchone()[0]
    con.close()
    return total, approved[0], approved[1], pending

# ================== الخدمات ==================
SERVICES = {
    "cv": ("📄 سيرة ذاتية", 5000),
    "presentation": ("📊 عرض تقديمي", 10000),
    "research": ("📚 بحث جامعي", 15000),
    "design": ("🎨 تصميم", 8000),
}
# لو عايز تغير الاسعار، غير الارقام الفوق بس

# ================== الحالات ==================
CHOOSE_SERVICE, GET_PHONE, GET_NAME, GET_RECEIPT = range(4)

# ================== ادوات OCR ==================
def normalize_arabic(text):
    if not text:
        return ""
    text = text.lower()
    text = re.sub(r'[أإآ]', 'ا', text)
    text = text.replace('ة', 'ه').replace('ى', 'ي').replace('ؤ', 'و')
    text = re.sub(r'[^\w\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def ocr_image(image_bytes):
    try:
        r = requests.post("https://api.ocr.space/parse/image",
            files={"file": ("receipt.jpg", image_bytes)},
            data={"apikey": OCR_API_KEY, "language": "ara", "isOverlayRequired": False, "scale": True, "OCREngine": "2"},
            timeout=60)
        j = r.json()
        if j.get("IsErroredOnProcessing"):
            return {"raw": "", "error": str(j.get("ErrorMessage"))}
        raw = ""
        for res in j.get("ParsedResults", []):
            raw += res.get("ParsedText", "") + "\n"
        return {"raw": raw, "error": None}
    except Exception as e:
        logger.error(f"OCR error: {e}")
        return {"raw": "", "error": str(e)}

def extract_trx_id(raw):
    # بنكك: رقم العملية بيكون ارقام طويلة
    nums = re.findall(r'\b\d{8,}\b', raw.replace(",", ""))
    # شيل ارقام المبالغ الكبيرة
    for n in nums:
        if n not in ["10000", "15000", "5000", "8000"]:
            return n
    return nums[0] if nums else ""

def check_receipt(raw, expected_name, expected_amount):
    raw_norm = normalize_arabic(raw)
    name_norm = normalize_arabic(expected_name)
    # 1. الاسم
    name_parts = [p for p in name_norm.split() if len(p) > 1]
    found_parts = [p for p in name_parts if p in raw_norm]
    # لو لقى 60% من الاسم على الاقل، نعتبر الاسم صح
    name_ok = len(found_parts) >= max(1, int(len(name_parts)*0.6)) if name_parts else False
    # 2. المبلغ
    amounts = []
    for m in re.findall(r'[\d,]+', raw):
        try:
            v = int(m.replace(",", "").replace(".", ""))
            if 500 <= v <= 1000000:
                amounts.append(v)
        except:
            pass
    amount_ok = False
    paid_amount = 0
    diff = 0
    for a in amounts:
        diff = a - expected_amount
        # نقبل زيادة او نقصان لحد 500
        if abs(diff) <= 500:
            amount_ok = True
            paid_amount = a
            break
    if not amount_ok and amounts:
        # خد اكبر مبلغ لقى - غالبا هو مبلغ التحويل
        paid_amount = max(amounts)
        diff = paid_amount - expected_amount
    # 3. التاريخ - نقبل اليوم وامس
    today = date.today()
    yesterday = today - timedelta(days=1)
    date_ok = False
    # بنفتش على صيغ زي 01-Dec-2026 او 01/12/2026 او 2026-12-01
    raw_low = raw.lower()
    for d in [today, yesterday]:
        patterns = [
            d.strftime("%d-%b-%Y").lower(),
            d.strftime("%d/%m/%Y"),
            d.strftime("%Y-%m-%d"),
            d.strftime("%d-%m-%Y"),
            d.strftime("%d %b %Y").lower(),
        ]
        if any(p in raw_low for p in patterns):
            date_ok = True
            break
    # لو ما لقى تاريخ خالص، ما نرفض بسبب التاريخ، نعتبره محتاج مراجعة
    has_any_date = bool(re.search(r'\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{1,2}-[a-z]{3}-\d{4}', raw_low))
    if not has_any_date:
        date_ok = True

    return {
        "name_ok": name_ok, "found_parts": found_parts, "missing_parts": [p for p in name_parts if p not in raw_norm],
        "amount_ok": amount_ok, "paid": paid_amount, "diff": diff, "amounts": amounts,
        "date_ok": date_ok, "raw": raw, "raw_norm": raw_norm, "trx_id": extract_trx_id(raw)
    }

# ================== لوحة المفاتيح ==================
def service_keyboard():
    kb = [[InlineKeyboardButton(v[0] + f" - {v[1]:,} ج", callback_data=f"svc_{k}")] for k, v in SERVICES.items()]
    return InlineKeyboardMarkup(kb)

def cancel_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ الغاء الطلب", callback_data="cancel")]])

def back_cancel_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔙 رجوع", callback_data="back")],
        [InlineKeyboardButton("❌ الغاء الطلب", callback_data="cancel")]
    ])

# ================== الاوامر ==================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👋 اهلا بيك في متجر الخدمات!\n\nاختار الخدمة العايزها:", reply_markup=service_keyboard())
    return CHOOSE_SERVICE

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q:
        await q.answer()
        await q.edit_message_text("❌ تم الغاء الطلب. لو عايز تبدا تاني دوس /start")
    else:
        await update.message.reply_text("❌ تم الغاء الطلب. لو عايز تبدا تاني دوس /start")
    context.user_data.clear()
    return ConversationHandler.END

async def back_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    # رجوع بسيط: للخدمات
    await q.edit_message_text("اختار الخدمة العايزها:", reply_markup=service_keyboard())
    return CHOOSE_SERVICE

async def choose_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "cancel":
        return await cancel(update, context)
    if q.data == "back":
        return await back_handler(update, context)
    key = q.data.replace("svc_", "")
    if key not in SERVICES:
        return CHOOSE_SERVICE
    context.user_data["service_key"] = key
    context.user_data["service_name"], context.user_data["expected"] = SERVICES[key]
    await q.edit_message_text(f"✅ اخترت: {context.user_data['service_name']} - {context.user_data['expected']:,} جنيه\n\n📱 رسل رقم تلفونك (رقم الواتساب):", reply_markup=cancel_keyboard())
    return GET_PHONE

async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone = update.message.text.strip()
    if not re.match(r'^\+?[\d\s]{9,15}$', phone):
        await update.message.reply_text("⚠️ الرقم ده ما صحيح، رسل رقم صحيح زي 0912345678:", reply_markup=cancel_keyboard())
        return GET_PHONE
    context.user_data["phone"] = phone
    await update.message.reply_text("👤 رسل اسمك الكامل زي ما مكتوب في اشعار بنكك (بالعربي):", reply_markup=cancel_keyboard())
    return GET_NAME

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if len(name) < 4:
        await update.message.reply_text("⚠️ الاسم قصير شديد، رسل اسمك الكامل:")
        return GET_NAME
    context.user_data["name"] = name
    exp = context.user_data["expected"]
    svc = context.user_data["service_name"]
    await update.message.reply_text(
        f"📋 **ملخص طلبك:**\n\n🛠 الخدمة: {svc}\n💰 المبلغ: {exp:,} جنيه\n👤 الاسم: {name}\n📱 التلفون: {context.user_data['phone']}\n\n💳 حول المبلغ على بنكك:\n**حساب: 1234567 - محمود عبدالله**\n\nوبعد تحول، رسل صورة الاشعار هنا 📸",
        parse_mode="Markdown", reply_markup=cancel_keyboard())
    return GET_RECEIPT

# ================== استلام الاشعار ==================
async def get_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.photo:
        await update.message.reply_text("⚠️ دي ما صورة، رسل صورة الاشعار 📸\n\nلو عايز تلغي دوس /cancel")
        return GET_RECEIPT

    uid = update.effective_user.id
    username = update.effective_user.username or ""
    data = context.user_data
    expected = data.get("expected", 0)
    service = data.get("service_name", "خدمة")

    status_msg = await update.message.reply_text("⏳ جاري التأكد من الاشعار... انتظر ثواني 🔍")
    try:
        photo = update.message.photo[-1]
        file = await photo.get_file()
        image_bytes = await file.download_as_bytearray()
    except Exception as e:
        await status_msg.edit_text("❌ ما قدرت انزل الصورة، حاول ترسلها تاني")
        return GET_RECEIPT

    ocr = ocr_image(bytes(image_bytes))

    # لو الـ OCR وقع خالص
    if ocr.get("error") or len(ocr.get("raw","").strip()) < 5:
        oid = save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, 0, "", photo.file_id)
        await status_msg.edit_text("⏳ ما قدرت اقرا الاشعار كويس (الشبكة ضعيفة)، رسلتو للادمن يراجعو يدوي، انتظر شوية 🙏")
        await send_to_admin(context, oid, uid, username, data, service, expected, 0, 0, "OCR ما قرا - مراجعة يدوية", photo.file_id, ocr.get("raw",""))
        context.user_data.clear()
        return ConversationHandler.END

    chk = check_receipt(ocr["raw"], data.get("name",""), expected)

    # 1. منع تكرار نفس العملية
    if chk["trx_id"] and is_trx_used(chk["trx_id"]):
        await status_msg.edit_text("❌ الاشعار ده اتستخدم قبل كده! ما ممكن تستخدم نفس الاشعار مرتين 🚫")
        context.user_data.clear()
        return ConversationHandler.END

    # 2. لو الاسم ما اتقرا لكن المبلغ صح - مراجعة يدوية بدل رفض
    if not chk["name_ok"] and chk["amount_ok"]:
        oid = save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, chk["paid"], chk["trx_id"], photo.file_id)
        await status_msg.edit_text(f"⏳ الاسم ما اتقرا واضح، رسلتو للادمن يراجعو يدوي 🙏\nاللي اتقرا: {chk['found_parts']}")
        await send_to_admin(context, oid, uid, username, data, service, expected, chk["paid"], chk["diff"], "الاسم ما واضح - مراجعة يدوية", photo.file_id, ocr["raw"])
        context.user_data.clear()
        return ConversationHandler.END

    # 3. لو الاسم غلط واضح والمبلغ غلط
    if not chk["name_ok"]:
        await status_msg.edit_text(
            f"❌ الاشعار ده مرفوض!\n\n"
            f"🔍 اللي اتقرا: {', '.join(chk['found_parts']) if chk['found_parts'] else 'ما اتقرا'}\n"
            f"⚠️ الناقص من اسمك: {', '.join(chk['missing_parts'])}\n\n"
            f"اتاكد انو الاشعار باسمك انت: **{data.get('name')}** وحاول تاني 📸")
        return GET_RECEIPT

    if not chk["amount_ok"]:
        await status_msg.edit_text(
            f"❌ المبلغ ما مطابق!\n\n"
            f"💰 المطلوب: {expected:,} جنيه\n"
            f"💵 اللي في الاشعار: {chk['paid']:,} جنيه\n"
            f"📉 الفرق: {chk['diff']:,} جنيه\n\n"
            f"حول المبلغ الصح وارسل اشعار جديد 📸")
        return GET_RECEIPT

    if not chk["date_ok"]:
        await status_msg.edit_text("❌ تاريخ الاشعار قديم، رسل اشعار بتاع اليوم او امس 📸")
        return GET_RECEIPT

    # كلو صح - اوتوماتيك
    oid = save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, chk["paid"], chk["trx_id"], photo.file_id)
    note = ""
    if chk["diff"] != 0:
        note = f"\n⚠️ ملاحظة: في فرق {chk['diff']:,} جنيه (زيادة/نقصان)"
    await status_msg.edit_text(f"✅ تم استلام اشعارك بنجاح!\n\n🛠 {service}\n💰 {chk['paid']:,} جنيه{note}\n\n⏳ طلبك قيد المراجعة، ح نرسل ليك التأكيد قريب 🙏")
    await send_to_admin(context, oid, uid, username, data, service, expected, chk["paid"], chk["diff"], "فحص تلقائي ✅", photo.file_id, ocr["raw"])
    context.user_data.clear()
    return ConversationHandler.END

async def send_to_admin(context, order_id, uid, username, data, service, expected, paid, diff, reason, photo_id, ocr_raw):
    if not ADMIN_ID:
        return
    caption = (
        f"🔔 طلب جديد #{order_id}\n"
        f"📌 السبب: {reason}\n\n"
        f"👤 الاسم: {data.get('name')}\n"
        f"📱 تلفون: {data.get('phone')}\n"
        f"🆔 يوزر: @{username} - ID: {uid}\n"
        f"🛠 الخدمة: {service}\n"
        f"💰 المطلوب: {expected:,} - المدفوع: {paid:,} - الفرق: {diff:,}\n\n"
        f"📄 النص المقروء:\n{ocr_raw[:400]}"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تأكيد الدفع", callback_data=f"approve_{order_id}")],
        [InlineKeyboardButton("❌ رفض", callback_data=f"reject_{order_id}")]
    ])
    try:
        await context.bot.send_photo(chat_id=ADMIN_ID, photo=photo_id, caption=caption, reply_markup=kb)
    except Exception as e:
        logger.error(f"Send to admin failed: {e}")

# ================== ازرار الادمن ==================
async def admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    action, oid_str = q.data.split("_")
    oid = int(oid_str)
    order = get_order(oid)
    if not order:
        await q.edit_message_caption("⚠️ الطلب ده ما موجود")
        return
    # order: id, user_id, username, name, phone, service, expected, paid, trx_id, status, photo_id, created_at
    _, user_id, username, name, phone, service, expected, paid, trx_id, status, photo_id, created_at = order
    if status != "pending":
        await q.edit_message_caption(f"⚠️ الطلب #{oid} اتعالج قبل كده: {status}")
        return
    if action == "approve":
        update_order_status(oid, "approved")
        await q.edit_message_caption(f"✅ تم تأكيد الطلب #{oid}\n👤 {name} - {service} - {paid:,} ج")
        try:
            await context.bot.send_message(chat_id=user_id, text=f"🎉 مبروك! تم تأكيد دفعك ✅\n\n🛠 {service}\n💰 {paid:,} جنيه\n\nح نبدا في طلبك طوالي وح نتواصل معاك في {phone} 🙏")
        except Exception as e:
            logger.error(e)
    else:
        update_order_status(oid, "rejected")
        await q.edit_message_caption(f"❌ تم رفض الطلب #{oid}\n👤 {name} - {service}")
        try:
            await context.bot.send_message(chat_id=user_id, text=f"❌ للاسف تم رفض اشعارك للطلب: {service}\n\nلو شايف انو ده غلط، راسل الادمن.")
        except Exception as e:
            logger.error(e)

# ================== اوامر الادمن ==================
async def orders_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ انت ما الادمن")
        return
    rows = get_pending_orders()
    if not rows:
        await update.message.reply_text("✅ ما في طلبات معلقة")
        return
    text = "📋 الطلبات المعلقة:\n\n"
    for r in rows:
        text += f"#{r[0]} - {r[3]} - {r[5]} - {r[7]:,} ج - {r[4]}\n"
    await update.message.reply_text(text)

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ انت ما الادمن")
        return
    total, approved_count, approved_sum, pending = get_today_stats()
    await update.message.reply_text(
        f"📊 احصائيات اليوم:\n\n"
        f"📦 اجمالي الطلبات: {total}\n"
        f"✅ المقبولة: {approved_count}\n"
        f"💰 اجمالي المبلغ المقبول: {approved_sum:,} جنيه\n"
        f"⏳ المعلقة: {pending}"
    )

async def fallback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🤔 ما فهمت، دوس /start عشان تبدا طلب جديد")

# ================== التشغيل ==================
def main():
    if not BOT_TOKEN:
        print("❌ BOT_TOKEN ناقص في Render!")
        return
    app = Application.builder().token(BOT_TOKEN).build()
    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            CHOOSE_SERVICE: [CallbackQueryHandler(choose_service)],
            GET_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_phone)],
            GET_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            GET_RECEIPT: [MessageHandler(filters.PHOTO, get_receipt), MessageHandler(filters.TEXT & ~filters.COMMAND, get_receipt)],
        },
        fallbacks=[CommandHandler("cancel", cancel), CallbackQueryHandler(cancel, pattern="^cancel$"), CallbackQueryHandler(back_handler, pattern="^back$")],
        allow_reentry=True,
    )
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(admin_action, pattern="^(approve|reject)_\\d+$"))
    app.add_handler(CommandHandler("orders", orders_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, fallback))
    print("🤖 Bot started...")
    app.run_polling()

if __name__ == "__main__":
    main()
