import os, re, sqlite3, threading, logging, traceback
from datetime import datetime, timedelta, date
import requests
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ConversationHandler, ContextTypes, filters

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
OCR_API_KEY = os.environ.get("OCR_API_KEY", "helloworld")
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

OUR_NAME = "عبدالله ادم محمد سليمان"
OUR_ACCOUNT = "0525010013259001"
OUR_ACCOUNT_DISPLAY = "0525 0100 1325 9001"
OUR_NAME_PARTS = ["عبدالله", "ادم", "محمد", "سليمان"]

app_flask = Flask(__name__)
@app_flask.route("/")
def home(): return "Bot is alive!", 200
def run_flask():
    app_flask.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
threading.Thread(target=run_flask, daemon=True).start()

DB_FILE = "orders.db"
def init_db():
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT,
        name TEXT, phone TEXT, service TEXT, expected INTEGER, paid INTEGER,
        trx_id TEXT, status TEXT DEFAULT 'pending', photo_id TEXT, details TEXT, created_at TEXT
    )""")
    # لو الجدول قديم وما فيهو details - اضيفو
    try:
        cur.execute("SELECT details FROM orders LIMIT 1")
    except:
        cur.execute("ALTER TABLE orders ADD COLUMN details TEXT DEFAULT ''")
    con.commit(); con.close()
init_db()

def save_order(user_id, username, name, phone, service, expected, paid, trx_id, photo_id, details):
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("INSERT INTO orders (user_id, username, name, phone, service, expected, paid, trx_id, status, photo_id, details, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (user_id, username, name, phone, service, expected, paid, trx_id, 'pending', photo_id, details, datetime.now().strftime("%Y-%m-%d %H:%M")))
    oid = cur.lastrowid; con.commit(); con.close(); return oid
def is_trx_used(trx_id):
    if not trx_id or len(trx_id) < 5: return False
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("SELECT id FROM orders WHERE trx_id=? AND status != 'rejected'", (trx_id,)); r = cur.fetchone(); con.close(); return r is not None
def update_order_status(oid, status):
    con = sqlite3.connect(DB_FILE); cur = con.cursor(); cur.execute("UPDATE orders SET status=? WHERE id=?", (status, oid)); con.commit(); con.close()
def get_order(oid):
    con = sqlite3.connect(DB_FILE); cur = con.cursor(); cur.execute("SELECT * FROM orders WHERE id=?", (oid,)); r = cur.fetchone(); con.close(); return r
def get_pending_orders():
    con = sqlite3.connect(DB_FILE); cur = con.cursor(); cur.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 20"); rows = cur.fetchall(); con.close(); return rows
def get_today_stats():
    today = date.today().strftime("%Y-%m-%d")
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("SELECT COUNT(*), COALESCE(SUM(paid),0) FROM orders WHERE created_at LIKE ? AND status='approved'", (today+"%",)); ap = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM orders WHERE created_at LIKE ?", (today+"%",)); total = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders WHERE status='pending'"); pend = cur.fetchone()[0]
    con.close(); return total, ap[0], ap[1], pend

# ================== المنتجات الموسعة ==================
CATEGORIES = {
    "cat_cv": "📄 السيرة الذاتية والتوظيف",
    "cat_study": "📚 الدراسة والبحوث",
    "cat_design": "🎨 التصميم",
    "cat_business": "💼 الأعمال والمشاريع",
    "cat_other": "✨ خدمات اخرى",
}
SERVICES = {
    # CV
    "cv_new": ("📄 سيرة ذاتية جديدة", 5000, "cat_cv"),
    "cv_update": ("♻️ تعديل سيرة ذاتية", 3000, "cat_cv"),
    "cover_letter": ("✉️ خطاب تغطية Cover Letter", 3000, "cat_cv"),
    "linkedin": ("💼 تحسين حساب لينكدإن", 5000, "cat_cv"),
    # دراسة
    "presentation": ("📊 عرض تقديمي PowerPoint", 10000, "cat_study"),
    "research": ("📚 بحث جامعي كامل", 15000, "cat_study"),
    "assignment": ("📝 حل واجب / اسايمنت", 7000, "cat_study"),
    "thesis": ("🎓 مشروع تخرج / Thesis", 25000, "cat_study"),
    # تصميم
    "logo": ("🔰 تصميم شعار Logo", 12000, "cat_design"),
    "design": ("🎨 تصميم سوشيال ميديا", 8000, "cat_design"),
    "business_card": ("💳 تصميم كرت عمل", 5000, "cat_design"),
    "poster": ("🖼️ تصميم بوستر / اعلان", 8000, "cat_design"),
    # اعمال
    "business_plan": ("📈 خطة عمل Business Plan", 20000, "cat_business"),
    "cv_ar_en": ("🌐 ترجمة سيرة ذاتية عربي-انجليزي", 4000, "cat_business"),
    # اخرى
    "other": ("❓ طلب مخصص - اشرح طلبك", 0, "cat_other"),
}

CHOOSE_CAT, CHOOSE_SERVICE, GET_PHONE, GET_NAME, GET_DETAILS, GET_RECEIPT = range(6)

def normalize_arabic(text):
    if not text: return ""
    text = text.lower()
    text = re.sub(r'[أإآ]', 'ا', text)
    text = text.replace('ة','ه').replace('ى','ي').replace('ؤ','و')
    text = re.sub(r'[^\w\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()

def ocr_image(image_bytes):
    try:
        r = requests.post("https://api.ocr.space/parse/image", files={"file": ("receipt.jpg", image_bytes)},
            data={"apikey": OCR_API_KEY, "language": "ara", "isOverlayRequired": False, "scale": True, "OCREngine": "2"}, timeout=60)
        j = r.json()
        if j.get("IsErroredOnProcessing"): return {"raw": "", "error": str(j.get("ErrorMessage"))}
        raw = "".join([x.get("ParsedText","")+"\n" for x in j.get("ParsedResults",[])])
        return {"raw": raw, "error": None}
    except Exception as e:
        logger.error(f"OCR error: {e}"); return {"raw": "", "error": str(e)}

def extract_trx_id(raw):
    nums = re.findall(r'\b\d{8,}\b', raw.replace(",", ""))
    for n in nums:
        if n not in ["10000","15000","5000","8000"]: return n
    return nums[0] if nums else ""

def check_receipt_v2(raw, expected_amount):
    raw_norm = normalize_arabic(raw); raw_no_space = re.sub(r'\s+', '', raw)
    today = date.today(); yesterday = today - timedelta(days=1)
    date_ok = False; found_date = ""
    for d in [today, yesterday]:
        for fmt in [d.strftime("%d-%b-%Y"), d.strftime("%d/%m/%Y"), d.strftime("%Y-%m-%d"), d.strftime("%d-%m-%Y")]:
            if fmt.lower() in raw.lower(): date_ok=True; found_date=fmt; break
        if date_ok: break
    name_found = sum(1 for p in OUR_NAME_PARTS if normalize_arabic(p) in raw_norm)
    name_ok = name_found >= 3
    account_ok = OUR_ACCOUNT in raw_no_space
    amounts=[]
    for m in re.findall(r'[\d,]+', raw):
        try:
            v=int(m.replace(",",""))
            if 500 <= v <= 1000000: amounts.append(v)
        except: pass
    paid=0; amount_ok=False; diff=0
    for a in amounts:
        if abs(a-expected_amount) <= 500: amount_ok=True; paid=a; diff=a-expected_amount; break
    if not amount_ok and amounts: paid=max(amounts); diff=paid-expected_amount
    forgery = {"مكتملة بنجاح": "مكتمل" in raw_norm, "بنكك": "بنكك" in raw_norm, "رقم العملية": "رقم العمليه" in raw_norm, "من حساب": "من حساب" in raw_norm, "الى حساب": "الى حساب" in raw_norm, "المبلغ": "المبلغ" in raw_norm, "التاريخ": "التاريخ" in raw_norm}
    missing=[k for k,v in forgery.items() if not v]
    return {"date_ok": date_ok, "found_date": found_date, "name_ok": name_ok, "account_ok": account_ok, "amount_ok": amount_ok, "paid": paid, "diff": diff, "is_suspicious": len(missing)>=2, "missing_format": missing, "trx_id": extract_trx_id(raw), "raw": raw}

def cat_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton(v, callback_data=k)] for k,v in CATEGORIES.items()])
def service_keyboard(cat):
    kb=[[InlineKeyboardButton(f"{v[0]} - {v[1]:,} ج" if v[1]>0 else v[0], callback_data=f"svc_{k}")] for k,v in SERVICES.items() if v[2]==cat]
    kb.append([InlineKeyboardButton("🔙 رجوع للاقسام", callback_data="back_cat")])
    return InlineKeyboardMarkup(kb)
def cancel_keyboard(): return InlineKeyboardMarkup([[InlineKeyboardButton("❌ الغاء الطلب", callback_data="cancel")]])
def skip_keyboard(): return InlineKeyboardMarkup([[InlineKeyboardButton("⏭️ تخطي - ما عندي تفاصيل", callback_data="skip_details")],[InlineKeyboardButton("❌ الغاء الطلب", callback_data="cancel")]])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("👋 اهلا بيك في متجر KHIDMA ✨\n\nاختار القسم العايزو:", reply_markup=cat_keyboard())
    return CHOOSE_CAT

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query
    if q:
        await q.answer(); await q.edit_message_text("❌ تم الغاء الطلب. دوس /start عشان تبدا تاني")
    else: await update.message.reply_text("❌ تم الغاء الطلب. دوس /start عشان تبدا تاني")
    context.user_data.clear(); return ConversationHandler.END

async def choose_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer()
    if q.data=="cancel": return await cancel(update, context)
    if q.data not in CATEGORIES: return CHOOSE_CAT
    context.user_data["cat"]=q.data
    await q.edit_message_text(f"✅ {CATEGORIES[q.data]}\n\nاختار الخدمة:", reply_markup=service_keyboard(q.data))
    return CHOOSE_SERVICE

async def choose_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer()
    if q.data=="cancel": return await cancel(update, context)
    if q.data=="back_cat":
        await q.edit_message_text("اختار القسم العايزو:", reply_markup=cat_keyboard()); return CHOOSE_CAT
    key=q.data.replace("svc_","")
    if key not in SERVICES: return CHOOSE_SERVICE
    context.user_data["service_key"]=key
    context.user_data["service_name"], context.user_data["expected"], _ = SERVICES[key]
    await q.edit_message_text(f"✅ اخترت: {context.user_data['service_name']} - {context.user_data['expected']:,} جنيه\n\n📱 رسل رقم تلفونك (واتساب):", reply_markup=cancel_keyboard())
    return GET_PHONE

async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone=update.message.text.strip()
    if not re.match(r'^\+?[\d\s]{9,15}$', phone):
        await update.message.reply_text("⚠️ الرقم ما صحيح، رسل زي 0912345678:"); return GET_PHONE
    context.user_data["phone"]=phone
    await update.message.reply_text("👤 رسل اسمك الكامل (عشان نعرفك):", reply_markup=cancel_keyboard())
    return GET_NAME

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name=update.message.text.strip()
    if len(name)<4:
        await update.message.reply_text("⚠️ الاسم قصير، رسل اسمك الكامل:"); return GET_NAME
    context.user_data["name"]=name
    context.user_data["details"]=""
    context.user_data["detail_files"]=[]
    await update.message.reply_text(
        "📝 **الخطوة المهمة - وصف طلبك:**\n\n"
        "اكتب بالتفصيل:\n"
        "1️⃣ شنو داير بالضبط؟ (مثلا: سيرة ذاتية لوظيفة محاسب، عرض عن التسويق...)\n"
        "2️⃣ متين دايرو؟ (اليوم / بكرة / التاريخ)\n"
        "3️⃣ عندك ملاحظات؟ (الوان، لغة عربي/انجليزي...)\n\n"
        "اكتب كل شي في رسالة واحدة، ولو عندك ملفات ارسلها بعدها.\n"
        "بعد تخلص دوس تخطي لو ما عندك تفاصيل زيادة.",
        parse_mode="Markdown", reply_markup=skip_keyboard())
    return GET_DETAILS

async def get_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # لو رسل ملف
    if update.message.document or update.message.photo:
        fid = (update.message.document.file_id if update.message.document else update.message.photo[-1].file_id)
        context.user_data.setdefault("detail_files", []).append(fid)
        await update.message.reply_text("✅ استلمت الملف، رسل تاني او دوس تخطي عشان نكمل 📎", reply_markup=skip_keyboard())
        return GET_DETAILS
    text=update.message.text or ""
    if text:
        old=context.user_data.get("details","")
        context.user_data["details"]=(old+"\n"+text).strip()
        await update.message.reply_text("✅ سجلت وصفك، لو عندك ملفات ارسلها هسي، او دوس تخطي عشان نكمل للدفع 👇", reply_markup=skip_keyboard())
        return GET_DETAILS
    return GET_DETAILS

async def skip_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer()
    data=context.user_data
    exp=data.get("expected",0); svc=data.get("service_name","")
    details=data.get("details","ما كتب تفاصيل") or "ما كتب تفاصيل"
    await q.edit_message_text(
        f"📋 **ملخص طلبك الكامل:**\n\n🛠 الخدمة: {svc}\n💰 المبلغ: {exp:,} جنيه\n👤 الاسم: {data.get('name')}\n📱 التلفون: {data.get('phone')}\n📝 الوصف:\n{details}\n\n💳 حول المبلغ على بنكك:\n**الاسم: {OUR_NAME}**\n**الحساب: {OUR_ACCOUNT_DISPLAY}**\n\nوبعد تحول، رسل صورة الاشعار هنا 📸",
        parse_mode="Markdown", reply_markup=cancel_keyboard())
    return GET_RECEIPT

async def get_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # حماية جذرية - مستحيل يسكت
    try:
        if not update.message or not update.message.photo:
            await update.message.reply_text("⚠️ دي ما صورة، رسل صورة الاشعار 📸")
            return GET_RECEIPT
        uid=update.effective_user.id; username=update.effective_user.username or ""
        data=context.user_data; expected=data.get("expected",0); service=data.get("service_name","خدمة")
        details=data.get("details","") or "ما كتب تفاصيل"
        status_msg=await update.message.reply_text("⏳ جاري التأكد من الاشعار... انتظر ثواني 🔍")
        try:
            photo=update.message.photo[-1]; file=await photo.get_file(); image_bytes=await file.download_as_bytearray()
        except Exception as e:
            await status_msg.edit_text("❌ ما قدرت انزل الصورة، حاول ترسلها تاني 📸"); return GET_RECEIPT
        ocr=ocr_image(bytes(image_bytes))
        if ocr.get("error") or len(ocr.get("raw","").strip())<5:
            oid=save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, 0, "", photo.file_id, details)
            await status_msg.edit_text("⏳ ما قدرت اقرا الاشعار (الشبكة ضعيفة)، رسلتو للادمن يراجعو يدوي 🙏")
            await send_to_admin(context, oid, uid, username, data, service, expected, 0, 0, "OCR ما قرا - مراجعة يدوية", photo.file_id, ocr.get("raw",""), details)
            context.user_data.clear(); return ConversationHandler.END
        chk=check_receipt_v2(ocr["raw"], expected)
        if chk["trx_id"] and is_trx_used(chk["trx_id"]):
            await status_msg.edit_text("❌ الاشعار ده اتستخدم قبل كده! 🚫"); context.user_data.clear(); return ConversationHandler.END
        if not chk["date_ok"]:
            await status_msg.edit_text(f"❌ التاريخ غلط!\n📅 لازم الاشعار يكون بتاع اليوم او امس\n🔍 اللقيتو: {chk['found_date'] or 'ما اتقرا'}\n\nرسل اشعار جديد 📸"); return GET_RECEIPT
        if not chk["name_ok"] and not chk["account_ok"]:
            await status_msg.edit_text(f"❌ الاشعار ده ما محول لحسابك!\n👤 المفروض يكون محول لـ:\n{OUR_NAME}\n{OUR_ACCOUNT_DISPLAY}\n\nالاشعار الرسلتو محول لزول تاني، اتاكد ورسل الصح 📸"); return GET_RECEIPT
        if chk["is_suspicious"]:
            oid=save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, chk["paid"], chk["trx_id"], photo.file_id, details)
            await status_msg.edit_text("⏳ الاشعار فيهو حاجات ناقصة، رسلتو للادمن يراجعو يدوي 🔍")
            await send_to_admin(context, oid, uid, username, data, service, expected, chk["paid"], chk["diff"], f"⚠️ مشكوك فيهو - ناقص: {', '.join(chk['missing_format'])}", photo.file_id, ocr["raw"], details)
            context.user_data.clear(); return ConversationHandler.END
        if not chk["amount_ok"]:
            await status_msg.edit_text(f"❌ المبلغ ما مطابق!\n💰 المطلوب: {expected:,} جنيه\n💵 اللي في الاشعار: {chk['paid']:,} جنيه\n📉 الفرق: {chk['diff']:,} جنيه\n\nحول المبلغ الصح وارسل اشعار جديد 📸"); return GET_RECEIPT
        oid=save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, chk["paid"], chk["trx_id"], photo.file_id, details)
        note=f"\n⚠️ فرق {chk['diff']:,} جنيه" if chk["diff"]!=0 else ""
        await status_msg.edit_text(f"✅ الاشعار مطابق لحسابك والتاريخ صح!\n🛠 {service}\n💰 {chk['paid']:,} جنيه{note}\n📅 {chk['found_date']}\n⏳ رسلتو للادمن للمراجعة النهائية 🙏")
        await send_to_admin(context, oid, uid, username, data, service, expected, chk["paid"], chk["diff"], f"✅ فحص اولي سليم - {chk['found_date']} - بانتظار تأكيدك", photo.file_id, ocr["raw"], details)
        context.user_data.clear(); return ConversationHandler.END
    except Exception as e:
        logger.error(f"CRITICAL get_receipt error: {e}\n{traceback.format_exc()}")
        try:
            await update.message.reply_text("⚠️ حصل خطأ تقني، رسل الاشعار تاني، ولو اتكرر راسل الادمن مباشرة 🙏")
        except: pass
        return GET_RECEIPT

async def send_to_admin(context, order_id, uid, username, data, service, expected, paid, diff, reason, photo_id, ocr_raw, details):
    if not ADMIN_ID: return
    caption=(f"🔔 طلب جديد #{order_id}\n📌 {reason}\n\n👤 الاسم: {data.get('name')}\n📱 تلفون: {data.get('phone')}\n🆔 @{username} - ID: {uid}\n🛠 الخدمة: {service}\n💰 المطلوب: {expected:,} - المدفوع: {paid:,} - الفرق: {diff:,}\n\n📝 وصف الطلب:\n{details}\n\n📄 النص المقروء:\n{ocr_raw[:300]}")
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("✅ تأكيد الدفع", callback_data=f"approve_{order_id}")],[InlineKeyboardButton("❌ رفض", callback_data=f"reject_{order_id}")]])
    try: await context.bot.send_photo(chat_id=ADMIN_ID, photo=photo_id, caption=caption, reply_markup=kb)
    except Exception as e: logger.error(f"Send admin failed: {e}")

async def admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer()
    action, oid_str=q.data.split("_"); oid=int(oid_str); order=get_order(oid)
    if not order: await q.edit_message_caption("⚠️ الطلب ما موجود"); return
    _, user_id, username, name, phone, service, expected, paid, trx_id, status, photo_id, details, created_at = order if len(order)==13 else (*order, "")
    if status!="pending": await q.edit_message_caption(f"⚠️ الطلب #{oid} اتعالج: {status}"); return
    if action=="approve":
        update_order_status(oid,"approved"); await q.edit_message_caption(f"✅ تم تأكيد #{oid}\n👤 {name} - {service} - {paid:,} ج")
        try: await context.bot.send_message(chat_id=user_id, text=f"🎉 مبروك! تم تأكيد دفعك ✅\n🛠 {service}\n💰 {paid:,} جنيه\nح نبدا في طلبك طوالي وح نتواصل معاك في {phone} 🙏")
        except Exception as e: logger.error(e)
    else:
        update_order_status(oid,"rejected"); await q.edit_message_caption(f"❌ تم رفض #{oid}\n👤 {name} - {service}")
        try: await context.bot.send_message(chat_id=user_id, text=f"❌ تم رفض اشعارك: {service}\nلو شايف غلط راسل الادمن.")
        except Exception as e: logger.error(e)

async def orders_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id!=ADMIN_ID: await update.message.reply_text("⛔ ما الادمن"); return
    rows=get_pending_orders()
    if not rows: await update.message.reply_text("✅ ما في طلبات معلقة"); return
    text="📋 المعلقة:\n\n"
    for r in rows: text+=f"#{r[0]} - {r[3]} - {r[5]} - {r[7]:,} ج - {r[4]}\n"
    await update.message.reply_text(text)
async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id!=ADMIN_ID: await update.message.reply_text("⛔ ما الادمن"); return
    total, ac, asum, pend=get_today_stats()
    await update.message.reply_text(f"📊 اليوم:\n📦 اجمالي: {total}\n✅ مقبولة: {ac}\n💰 المبلغ: {asum:,} ج\n⏳ معلقة: {pend}")
async def fallback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🤔 ما فهمت، دوس /start")

def main():
    if not BOT_TOKEN: print("❌ BOT_TOKEN ناقص"); return
    app=Application.builder().token(BOT_TOKEN).build()
    conv=ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            CHOOSE_CAT: [CallbackQueryHandler(choose_cat)],
            CHOOSE_SERVICE: [CallbackQueryHandler(choose_service)],
            GET_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_phone)],
            GET_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            GET_DETAILS: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_details), MessageHandler(filters.PHOTO | filters.Document.ALL, get_details), CallbackQueryHandler(skip_details, pattern="^skip_details$")],
            GET_RECEIPT: [MessageHandler(filters.PHOTO, get_receipt), MessageHandler(filters.TEXT & ~filters.COMMAND, get_receipt)],
        },
        fallbacks=[CommandHandler("cancel", cancel), CallbackQueryHandler(cancel, pattern="^cancel$")],
        allow_reentry=True,
    )
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(admin_action, pattern="^(approve|reject)_\\d+$"))
    app.add_handler(CommandHandler("orders", orders_cmd)); app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, fallback))
    print("🤖 Bot started..."); app.run_polling()
if __name__=="__main__": main()
