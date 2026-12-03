import os
import re
import sqlite3
import threading
import logging
from datetime import datetime, timedelta, date
import requests
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ConversationHandler, ContextTypes, filters

# ================== الاعدادات ==================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
OCR_API_KEY = os.environ.get("OCR_API_KEY", "helloworld")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ================== بيانات حسابك ==================
OUR_NAME = "عبدالله ادم محمد سليمان"
OUR_ACCOUNT = "0525010013259001"
OUR_ACCOUNT_DISPLAY = "0525 0100 1325 9001"
OUR_NAME_PARTS = ["عبدالله", "ادم", "محمد", "سليمان"]

# ================== Keep Alive ==================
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
        user_id INTEGER, username TEXT, name TEXT, phone TEXT,
        service TEXT, expected INTEGER, paid INTEGER, trx_id TEXT,
        status TEXT DEFAULT 'pending', photo_id TEXT, created_at TEXT
    )""")
    con.commit(); con.close()
init_db()

def save_order(user_id, username, name, phone, service, expected, paid, trx_id, photo_id):
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("INSERT INTO orders (user_id, username, name, phone, service, expected, paid, trx_id, status, photo_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (user_id, username, name, phone, service, expected, paid, trx_id, 'pending', photo_id, datetime.now().strftime("%Y-%m-%d %H:%M")))
    oid = cur.lastrowid; con.commit(); con.close(); return oid

def is_trx_used(trx_id):
    if not trx_id or len(trx_id) < 5: return False
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("SELECT id FROM orders WHERE trx_id=? AND status != 'rejected'", (trx_id,))
    row = cur.fetchone(); con.close(); return row is not None

def update_order_status(order_id, status):
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id)); con.commit(); con.close()

def get_order(order_id):
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("SELECT * FROM orders WHERE id=?", (order_id,)); row = cur.fetchone(); con.close(); return row

def get_pending_orders():
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 20"); rows = cur.fetchall(); con.close(); return rows

def get_today_stats():
    today = date.today().strftime("%Y-%m-%d")
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("SELECT COUNT(*), COALESCE(SUM(paid),0) FROM orders WHERE created_at LIKE ? AND status='approved'", (today+"%",)); approved = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM orders WHERE created_at LIKE ?", (today+"%",)); total = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders WHERE status='pending'"); pending = cur.fetchone()[0]
    con.close(); return total, approved[0], approved[1], pending

# ================== الخدمات - غير الاسعار هنا بس ==================
SERVICES = {
    "cv": ("📄 سيرة ذاتية", 5000),
    "presentation": ("📊 عرض تقديمي", 10000),
    "research": ("📚 بحث جامعي", 15000),
    "design": ("🎨 تصميم", 8000),
}

CHOOSE_SERVICE, GET_PHONE, GET_NAME, GET_RECEIPT = range(4)

# ================== OCR والفحص ==================
def normalize_arabic(text):
    if not text: return ""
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
    nums = re.findall(r'\b\d{8,}\b', raw.replace(",", ""))
    for n in nums:
        if n not in ["10000", "15000", "5000", "8000"]:
            return n
    return nums[0] if nums else ""

def check_receipt_v2(raw, expected_amount):
    raw_norm = normalize_arabic(raw)
    raw_no_space = re.sub(r'\s+', '', raw)

    # 1. التاريخ - اهم شي - اليوم او امس
    today = date.today()
    yesterday = today - timedelta(days=1)
    date_ok = False
    found_date = ""
    for d in [today, yesterday]:
        for fmt in [d.strftime("%d-%b-%Y"), d.strftime("%d/%m/%Y"), d.strftime("%Y-%m-%d"), d.strftime("%d-%m-%Y")]:
            if fmt.lower() in raw.lower():
                date_ok = True; found_date = fmt; break
        if date_ok: break

    # 2. هل الاشعار محول لحسابك انت؟
    name_found = sum(1 for p in OUR_NAME_PARTS if normalize_arabic(p) in raw_norm)
    name_ok = name_found >= 3
    account_ok = OUR_ACCOUNT in raw_no_space

    # 3. المبلغ
    amounts = []
    for m in re.findall(r'[\d,]+', raw):
        try:
            v = int(m.replace(",", ""))
            if 500 <= v <= 1000000: amounts.append(v)
        except: pass
    paid = 0; amount_ok = False; diff = 0
    for a in amounts:
        if abs(a - expected_amount) <= 500:
            amount_ok = True; paid = a; diff = a - expected_amount; break
    if not amount_ok and amounts:
        paid = max(amounts); diff = paid - expected_amount

    # 4. كشف التزوير - صيغة الاشعار الاصلية
    forgery_checks = {
        "مكتملة بنجاح": "مكتمل" in raw_norm or "مكتمله" in raw_norm,
        "بنكك": "بنكك" in raw_norm,
        "رقم العملية": "رقم العمليه" in raw_norm,
        "من حساب": "من حساب" in raw_norm,
        "الى حساب": "الى حساب" in raw_norm,
        "المبلغ": "المبلغ" in raw_norm,
        "التاريخ والوقت": "التاريخ" in raw_norm,
    }
    missing_format = [k for k,v in forgery_checks.items() if not v]
    is_suspicious = len(missing_format) >= 2

    return {"date_ok": date_ok, "found_date": found_date, "name_ok": name_ok, "name_found": name_found,
            "account_ok": account_ok, "amount_ok": amount_ok, "paid": paid, "diff": diff,
            "is_suspicious": is_suspicious, "missing_format": missing_format,
            "trx_id": extract_trx_id(raw), "raw": raw}

# ================== لوحات المفاتيح ==================
def service_keyboard():
    kb = [[InlineKeyboardButton(v[0] + f" - {v[1]:,} ج", callback_data=f"svc_{k}")] for k, v in SERVICES.items()]
    return InlineKeyboardMarkup(kb)
def cancel_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ الغاء الطلب", callback_data="cancel")]])
def back_cancel_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 رجوع", callback_data="back")],[InlineKeyboardButton("❌ الغاء الطلب", callback_data="cancel")]])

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
    q = update.callback_query; await q.answer()
    await q.edit_message_text("اختار الخدمة العايزها:", reply_markup=service_keyboard())
    return CHOOSE_SERVICE

async def choose_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if q.data == "cancel": return await cancel(update, context)
    if q.data == "back": return await back_handler(update, context)
    key = q.data.replace("svc_", "")
    if key not in SERVICES: return CHOOSE_SERVICE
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
    await update.message.reply_text("👤 رسل اسمك الكامل (عشان نعرفك، ما عشان نقارنو بالاشعار):", reply_markup=cancel_keyboard())
    return GET_NAME

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if len(name) < 4:
        await update.message.reply_text("⚠️ الاسم قصير شديد، رسل اسمك الكامل:")
        return GET_NAME
    context.user_data["name"] = name
    exp = context.user_data["expected"]; svc = context.user_data["service_name"]
    await update.message.reply_text(
        f"📋 **ملخص طلبك:**\n\n🛠 الخدمة: {svc}\n💰 المبلغ: {exp:,} جنيه\n👤 الاسم: {name}\n📱 التلفون: {context.user_data['phone']}\n\n💳 حول المبلغ على بنكك:\n**الاسم: {OUR_NAME}**\n**الحساب: {OUR_ACCOUNT_DISPLAY}**\n\nوبعد تحول، رسل صورة الاشعار هنا 📸",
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
    if ocr.get("error") or len(ocr.get("raw","").strip()) < 5:
        oid = save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, 0, "", photo.file_id)
        await status_msg.edit_text("⏳ ما قدرت اقرا الاشعار كويس (الشبكة ضعيفة)، رسلتو للادمن يراجعو يدوي، انتظر شوية 🙏")
        await send_to_admin(context, oid, uid, username, data, service, expected, 0, 0, "OCR ما قرا - مراجعة يدوية", photo.file_id, ocr.get("raw",""))
        context.user_data.clear()
        return ConversationHandler.END

    chk = check_receipt_v2(ocr["raw"], expected)

    if chk["trx_id"] and is_trx_used(chk["trx_id"]):
        await status_msg.edit_text("❌ الاشعار ده اتستخدم قبل كده! ما ممكن تستخدم نفس الاشعار مرتين 🚫")
        context.user_data.clear()
        return ConversationHandler.END

    # التاريخ اهم شي
    if not chk["date_ok"]:
        await status_msg.edit_text(f"❌ التاريخ غلط!\n\n📅 لازم الاشعار يكون بتاع اليوم او امس\n🔍 التاريخ اللقيتو: {chk['found_date'] or 'ما اتقرا'}\n\nرسل اشعار جديد 📸")
        return GET_RECEIPT

    # هل محول لحسابك؟
    if not chk["name_ok"] and not chk["account_ok"]:
        await status_msg.edit_text(f"❌ الاشعار ده ما محول لحسابك!\n\n👤 اسم الحساب اللقيتو ما مطابق لـ {OUR_NAME}\n🏦 رقم الحساب ما مطابق\n\nاتاكد انو حولت للحساب الصح:\n{OUR_NAME}\n{OUR_ACCOUNT_DISPLAY}")
        return GET_RECEIPT

    # مشكوك فيهو - يمشي للادمن
    if chk["is_suspicious"]:
        oid = save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, chk["paid"], chk["trx_id"], photo.file_id)
        await status_msg.edit_text("⏳ الاشعار ده فيهو حاجات ناقصة، رسلتو للادمن يراجعو يدوي 🔍")
        await send_to_admin(context, oid, uid, username, data, service, expected, chk["paid"], chk["diff"], f"⚠️ مشكوك فيهو - ناقص: {', '.join(chk['missing_format'])}", photo.file_id, ocr["raw"])
        context.user_data.clear()
        return ConversationHandler.END

    if not chk["amount_ok"]:
        await status_msg.edit_text(f"❌ المبلغ ما مطابق!\n\n💰 المطلوب: {expected:,} جنيه\n💵 اللي في الاشعار: {chk['paid']:,} جنيه\n📉 الفرق: {chk['diff']:,} جنيه\n\nحول المبلغ الصح وارسل اشعار جديد 📸")
        return GET_RECEIPT

    # كلو صح - وبرضو يمشي للادمن للمراجعة النهائية
    oid = save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, chk["paid"], chk["trx_id"], photo.file_id)
    note = f"\n⚠️ ملاحظة: في فرق {chk['diff']:,} جنيه" if chk["diff"] != 0 else ""
    await status_msg.edit_text(f"✅ الاشعار مطابق لحسابك والتاريخ صح!\n\n🛠 {service}\n💰 {chk['paid']:,} جنيه{note}\n📅 التاريخ: {chk['found_date']}\n\n⏳ رسلتو للادمن للمراجعة النهائية 🙏")
    await send_to_admin(context, oid, uid, username, data, service, expected, chk["paid"], chk["diff"], f"✅ فحص اولي سليم - التاريخ: {chk['found_date']} - بانتظار تأكيدك", photo.file_id, ocr["raw"])
    context.user_data.clear()
    return ConversationHandler.END

async def send_to_admin(context, order_id, uid, username, data, service, expected, paid, diff, reason, photo_id, ocr_raw):
    if not ADMIN_ID: return
    caption = (f"🔔 طلب جديد #{order_id}\n📌 {reason}\n\n"
               f"👤 الاسم: {data.get('name')}\n📱 تلفون: {data.get('phone')}\n🆔 يوزر: @{username} - ID: {uid}\n"
               f"🛠 الخدمة: {service}\n💰 المطلوب: {expected:,} - المدفوع: {paid:,} - الفرق: {diff:,}\n\n"
               f"📄 النص المقروء:\n{ocr_raw[:400]}")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ تأكيد الدفع", callback_data=f"approve_{order_id}")],[InlineKeyboardButton("❌ رفض", callback_data=f"reject_{order_id}")]])
    try: await context.bot.send_photo(chat_id=ADMIN_ID, photo=photo_id, caption=caption, reply_markup=kb)
    except Exception as e: logger.error(f"Send to admin failed: {e}")

# ================== ازرار الادمن ==================
async def admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    action, oid_str = q.data.split("_"); oid = int(oid_str)
    order = get_order(oid)
    if not order:
        await q.edit_message_caption("⚠️ الطلب ده ما موجود"); return
    _, user_id, username, name, phone, service, expected, paid, trx_id, status, photo_id, created_at = order
    if status != "pending":
        await q.edit_message_caption(f"⚠️ الطلب #{oid} اتعالج قبل كده: {status}"); return
    if action == "approve":
        update_order_status(oid, "approved")
        await q.edit_message_caption(f"✅ تم تأكيد الطلب #{oid}\n👤 {name} - {service} - {paid:,} ج")
        try: await context.bot.send_message(chat_id=user_id, text=f"🎉 مبروك! تم تأكيد دفعك ✅\n\n🛠 {service}\n💰 {paid:,} جنيه\n\nح نبدا في طلبك طوالي وح نتواصل معاك في {phone} 🙏")
        except Exception as e: logger.error(e)
    else:
        update_order_status(oid, "rejected")
        await q.edit_message_caption(f"❌ تم رفض الطلب #{oid}\n👤 {name} - {service}")
        try: await context.bot.send_message(chat_id=user_id, text=f"❌ للاسف تم رفض اشعارك للطلب: {service}\n\nلو شايف انو ده غلط، راسل الادمن.")
        except Exception as e: logger.error(e)

# ================== اوامر الادمن ==================
async def orders_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ انت ما الادمن"); return
    rows = get_pending_orders()
    if not rows:
        await update.message.reply_text("✅ ما في طلبات معلقة"); return
    text = "📋 الطلبات المعلقة:\n\n"
    for r in rows: text += f"#{r[0]} - {r[3]} - {r[5]} - {r[7]:,} ج - {r[4]}\n"
    await update.message.reply_text(text)

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ انت ما الادمن"); return
    total, approved_count, approved_sum, pending = get_today_stats()
    await update.message.reply_text(f"📊 احصائيات اليوم:\n\n📦 اجمالي الطلبات: {total}\n✅ المقبولة: {approved_count}\n💰 اجمالي المبلغ المقبول: {approved_sum:,} جنيه\n⏳ المعلقة: {pending}")

async def fallback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🤔 ما فهمت، دوس /start عشان تبدا طلب جديد")

# ================== التشغيل ==================
def main():
    if not BOT_TOKEN:
        print("❌ BOT_TOKEN ناقص في Render!"); return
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
