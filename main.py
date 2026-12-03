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
def run_flask(): app_flask.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
threading.Thread(target=run_flask, daemon=True).start()

DB_FILE = "orders.db"
def init_db():
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT, name TEXT, phone TEXT, service TEXT, expected INTEGER, paid INTEGER, trx_id TEXT, status TEXT DEFAULT 'pending', photo_id TEXT, details TEXT, created_at TEXT)""")
    try: cur.execute("SELECT details FROM orders LIMIT 1")
    except: cur.execute("ALTER TABLE orders ADD COLUMN details TEXT DEFAULT ''")
    con.commit(); con.close()
init_db()
def save_order(uid, username, name, phone, service, expected, paid, trx_id, photo_id, details):
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("INSERT INTO orders (user_id, username, name, phone, service, expected, paid, trx_id, status, photo_id, details, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (uid, username, name, phone, service, expected, paid, trx_id, 'pending', photo_id, details, datetime.now().strftime("%Y-%m-%d %H:%M")))
    oid = cur.lastrowid; con.commit(); con.close(); return oid
def is_trx_used(trx):
    if not trx or len(trx)<5: return False
    con = sqlite3.connect(DB_FILE); cur = con.cursor(); cur.execute("SELECT id FROM orders WHERE trx_id=? AND status!='rejected'", (trx,)); r=cur.fetchone(); con.close(); return r is not None
def update_order_status(oid, st):
    con = sqlite3.connect(DB_FILE); cur = con.cursor(); cur.execute("UPDATE orders SET status=? WHERE id=?", (st, oid)); con.commit(); con.close()
def get_order(oid):
    con = sqlite3.connect(DB_FILE); cur = con.cursor(); cur.execute("SELECT * FROM orders WHERE id=?", (oid,)); r=cur.fetchone(); con.close(); return r
def get_pending():
    con = sqlite3.connect(DB_FILE); cur = con.cursor(); cur.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 20"); rows=cur.fetchall(); con.close(); return rows
def get_stats():
    t=date.today().strftime("%Y-%m-%d"); con=sqlite3.connect(DB_FILE); cur=con.cursor()
    cur.execute("SELECT COUNT(*), COALESCE(SUM(paid),0) FROM orders WHERE created_at LIKE ? AND status='approved'", (t+"%",)); ap=cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM orders WHERE created_at LIKE ?", (t+"%",)); total=cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders WHERE status='pending'"); pend=cur.fetchone()[0]; con.close(); return total, ap[0], ap[1], pend

CATEGORIES = {"cat_cv":"📄 السيرة الذاتية والتوظيف","cat_study":"📚 الدراسة والبحوث","cat_design":"🎨 التصميم","cat_business":"💼 الأعمال","cat_other":"✨ خدمات اخرى"}
SERVICES = {
    "cv_new":("📄 سيرة ذاتية جديدة",5000,"cat_cv"), "cv_update":("♻️ تعديل سيرة ذاتية",3000,"cat_cv"),
    "cover_letter":("✉️ خطاب تغطية",3000,"cat_cv"), "linkedin":("💼 لينكدإن",5000,"cat_cv"),
    "presentation":("📊 عرض تقديمي",10000,"cat_study"), "research":("📚 بحث جامعي",15000,"cat_study"),
    "assignment":("📝 واجب / اسايمنت",7000,"cat_study"), "thesis":("🎓 مشروع تخرج",25000,"cat_study"),
    "logo":("🔰 شعار Logo",12000,"cat_design"), "design":("🎨 تصميم سوشيال ميديا",8000,"cat_design"),
    "business_card":("💳 كرت عمل",5000,"cat_design"), "poster":("🖼️ بوستر / اعلان",8000,"cat_design"),
    "business_plan":("📈 خطة عمل",20000,"cat_business"), "cv_ar_en":("🌐 ترجمة CV",4000,"cat_business"),
    "other":("❓ طلب مخصص",0,"cat_other"),
}

# ===== اسئلة المواصفات لكل منتج - هنا السر =====
QUESTIONS = {
    "business_card": [
        "💳 كرت عمل - سؤال 1/4:\nاكتب اسمك زي ما داير يظهر في الكرت؟",
        "سؤال 2/4:\nوظيفتك / مجالك شنو؟ (مثلا: مصمم، محاسب...)",
        "سؤال 3/4:\nرقم تلفونك وايميلك العايزهم في الكرت؟",
        "سؤال 4/4:\nلونك المفضل؟ وشكل الكرت دايرو عمودي ولا افقي؟",
    ],
    "cv_new": [
        "📄 سيرة ذاتية - سؤال 1/4:\nالوظيفة الانت مقدم ليها شنو؟",
        "سؤال 2/4:\nاكتب خبراتك السابقة (وين اشتغلت وكم سنة)؟",
        "سؤال 3/4:\nتعليمك شنو؟ (جامعة، تخصص، سنة التخرج)",
        "سؤال 4/4:\nمهاراتك؟ ولغاتك؟ (عربي/انجليزي)",
    ],
    "cv_update": ["رسل سيرتك القديمة كملف او صورة، واكتب شنو داير تعدل فيها؟"],
    "cover_letter": ["خطاب التغطية لوظيفة شنو؟ وفي ياتو شركة؟ واكتب خبرتك في سطرين؟"],
    "linkedin": ["رسل رابط حساب لينكدإن حقك، والوظيفة الانت مستهدفها شنو؟"],
    "presentation": [
        "📊 عرض تقديمي - سؤال 1/4:\nموضوع العرض شنو بالضبط؟",
        "سؤال 2/4:\nكم شريحة داير؟ (مثلا 10 شرائح)",
        "سؤال 3/4:\nبالعربي ولا انجليزي؟",
        "سؤال 4/4:\nمتين دايرو؟ وعندك محتوى جاهز ولا نجهزو ليك؟",
    ],
    "research": [
        "📚 بحث جامعي - سؤال 1/4:\nعنوان البحث شنو؟",
        "سؤال 2/4:\nكم صفحة؟ والجامعة واسم المادة؟",
        "سؤال 3/4:\nمتين التسليم؟",
        "سؤال 4/4:\nعندك مراجع او ملاحظات من الدكتور؟",
    ],
    "assignment": ["الواجب عن شنو؟ ومتين التسليم؟ ورسل صورة الواجب لو عندك؟"],
    "thesis": ["عنوان مشروع التخرج؟ وكم فصل؟ ومتين التسليم؟"],
    "logo": [
        "🔰 شعار - سؤال 1/3:\nاسم البراند / المحل شنو؟",
        "سؤال 2/3:\nمجالك شنو؟ (مطعم، محل ملابس...)",
        "سؤال 3/3:\nالوانك المفضلة؟ وشكل الشعار دايرو كيف؟",
    ],
    "design": ["التصميم عن شنو؟ (اعلان، بوست...) واكتب النص العايزو يتكتب في التصميم؟ والالوان؟"],
    "poster": ["البوستر لمناسبة شنو؟ واكتب النص العايزو فيهو؟ ومتين دايرو؟"],
    "business_plan": ["المشروع شنو؟ وراس مالك كم؟ ومتين دايرو؟"],
    "cv_ar_en": ["رسل سيرتك كملف، وداير تترجمها من عربي لانجليزي ولا العكس؟"],
    "other": ["اشرح طلبك المخصص بالتفصيل: شنو داير؟ ومتين دايرو؟ وميزانيتك كم؟"],
}

CHOOSE_CAT, CHOOSE_SERVICE, GET_PHONE, GET_NAME, GET_DETAILS, GET_RECEIPT = range(6)

def normalize_arabic(t):
    if not t: return ""
    t=t.lower(); t=re.sub(r'[أإآ]','ا',t); t=t.replace('ة','ه').replace('ى','ي').replace('ؤ','و'); t=re.sub(r'[^\w\s]',' ',t); return re.sub(r'\s+',' ',t).strip()

def ocr_image(image_bytes):
    # يحاول 3 مرات - لو فشل ما بيقول شبكة ضعيفة
    attempts = [
        {"apikey": OCR_API_KEY, "language": "ara", "OCREngine": "2", "scale": True, "isOverlayRequired": False},
        {"apikey": OCR_API_KEY, "language": "ara", "OCREngine": "1", "scale": True, "isOverlayRequired": False},
        {"apikey": OCR_API_KEY, "language": "eng", "OCREngine": "2", "scale": True, "isOverlayRequired": False},
    ]
    for att in attempts:
        try:
            r=requests.post("https://api.ocr.space/parse/image", files={"file": ("receipt.jpg", image_bytes)}, data=att, timeout=60)
            j=r.json()
            if j.get("IsErroredOnProcessing"): continue
            raw="".join([x.get("ParsedText","")+"\n" for x in j.get("ParsedResults",[])])
            if len(raw.strip())>10: return {"raw": raw, "error": None}
        except Exception as e: logger.error(f"OCR attempt failed: {e}"); continue
    return {"raw": "", "error": "all_failed"}

def extract_trx_id(raw):
    nums=re.findall(r'\b\d{8,}\b', raw.replace(",",""))
    for n in nums:
        if n not in ["10000","15000","5000","8000"]: return n
    return nums[0] if nums else ""

def check_receipt(raw, expected):
    raw_norm=normalize_arabic(raw); raw_nospace=re.sub(r'\s+','',raw)
    today=date.today(); yest=today-timedelta(days=1); date_ok=False; found=""
    for d in [today, yest]:
        for fmt in [d.strftime("%d-%b-%Y"), d.strftime("%d/%m/%Y"), d.strftime("%Y-%m-%d"), d.strftime("%d-%m-%Y")]:
            if fmt.lower() in raw.lower(): date_ok=True; found=fmt; break
        if date_ok: break
    name_found=sum(1 for p in OUR_NAME_PARTS if normalize_arabic(p) in raw_norm); name_ok=name_found>=3; acc_ok=OUR_ACCOUNT in raw_nospace
    amounts=[]
    for m in re.findall(r'[\d,]+', raw):
        try:
            v=int(m.replace(",",""))
            if 500<=v<=1000000: amounts.append(v)
        except: pass
    paid=0; amount_ok=False; diff=0
    for a in amounts:
        if abs(a-expected)<=500: amount_ok=True; paid=a; diff=a-expected; break
    if not amount_ok and amounts: paid=max(amounts); diff=paid-expected
    forgery={"مكتملة":"مكتمل" in raw_norm, "بنكك":"بنكك" in raw_norm, "رقم العملية":"رقم العمليه" in raw_norm, "من حساب":"من حساب" in raw_norm, "الى حساب":"الى حساب" in raw_norm, "المبلغ":"المبلغ" in raw_norm, "التاريخ":"التاريخ" in raw_norm}
    missing=[k for k,v in forgery.items() if not v]
    return {"date_ok":date_ok,"found_date":found,"name_ok":name_ok,"account_ok":acc_ok,"amount_ok":amount_ok,"paid":paid,"diff":diff,"is_suspicious":len(missing)>=2,"missing_format":missing,"trx_id":extract_trx_id(raw),"raw":raw}

def cat_kb(): return InlineKeyboardMarkup([[InlineKeyboardButton(v, callback_data=k)] for k,v in CATEGORIES.items()])
def svc_kb(cat):
    kb=[[InlineKeyboardButton(f"{v[0]} - {v[1]:,} ج" if v[1]>0 else v[0], callback_data=f"svc_{k}")] for k,v in SERVICES.items() if v[2]==cat]
    kb.append([InlineKeyboardButton("🔙 رجوع", callback_data="back_cat")]); return InlineKeyboardMarkup(kb)
def cancel_kb(): return InlineKeyboardMarkup([[InlineKeyboardButton("❌ الغاء الطلب", callback_data="cancel")]])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("👋 اهلا بيك في متجر KHIDMA ✨\n\nاختار القسم:", reply_markup=cat_kb()); return CHOOSE_CAT
async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query
    if q: await q.answer(); await q.edit_message_text("❌ تم الغاء الطلب. دوس /start عشان تبدا تاني")
    else: await update.message.reply_text("❌ تم الغاء الطلب. دوس /start")
    context.user_data.clear(); return ConversationHandler.END
async def choose_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer()
    if q.data=="cancel": return await cancel(update, context)
    context.user_data["cat"]=q.data; await q.edit_message_text(f"✅ {CATEGORIES[q.data]}\n\nاختار الخدمة:", reply_markup=svc_kb(q.data)); return CHOOSE_SERVICE
async def choose_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer()
    if q.data=="cancel": return await cancel(update, context)
    if q.data=="back_cat": await q.edit_message_text("اختار القسم:", reply_markup=cat_kb()); return CHOOSE_CAT
    key=q.data.replace("svc_",""); context.user_data["service_key"]=key; context.user_data["service_name"], context.user_data["expected"], _ = SERVICES[key]
    await q.edit_message_text(f"✅ اخترت: {context.user_data['service_name']} - {context.user_data['expected']:,} جنيه\n\n📱 رسل رقم تلفونك (واتساب):", reply_markup=cancel_kb()); return GET_PHONE
async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone=update.message.text.strip()
    if not re.match(r'^\+?[\d\s]{9,15}$', phone): await update.message.reply_text("⚠️ الرقم ما صحيح، رسل زي 0912345678:"); return GET_PHONE
    context.user_data["phone"]=phone; await update.message.reply_text("👤 رسل اسمك الكامل:", reply_markup=cancel_kb()); return GET_NAME
async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name=update.message.text.strip()
    if len(name)<3: await update.message.reply_text("⚠️ الاسم قصير، رسل اسمك الكامل:"); return GET_NAME
    context.user_data["name"]=name; context.user_data["details"]=""; context.user_data["q_index"]=0
    key=context.user_data.get("service_key","other"); qs=QUESTIONS.get(key, QUESTIONS["other"])
    context.user_data["questions"]=qs
    await update.message.reply_text(f"📝 **مواصفات {context.user_data['service_name']}**\n\n{qs[0]}", parse_mode="Markdown", reply_markup=cancel_kb())
    return GET_DETAILS

async def get_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # يقبل اي شي: نص، صورة، ملف، فويس - وما بيقول ما فهمت ابدا
    try:
        if update.message.photo or update.message.document:
            fid = update.message.document.file_id if update.message.document else update.message.photo[-1].file_id
            context.user_data["details"] = context.user_data.get("details","") + f"\n[ارسل ملف: {fid}]"
            await update.message.reply_text("✅ استلمت الملف، كمل باقي الاسئلة 👇", reply_markup=cancel_kb())
            return GET_DETAILS
        if update.message.voice:
            context.user_data["details"] += "\n[ارسل فويس]"
            await update.message.reply_text("✅ استلمت الفويس، كمل 👇", reply_markup=cancel_kb()); return GET_DETAILS
        text = (update.message.text or "").strip()
        if not text:
            await update.message.reply_text("اكتب ردك هنا 👇"); return GET_DETAILS
        # سجل الجواب
        qs = context.user_data.get("questions", [])
        idx = context.user_data.get("q_index", 0)
        # شيل ارقام الاسئلة من السؤال عشان التخزين يكون نضيف
        q_text = qs[idx] if idx < len(qs) else "سؤال"
        context.user_data["details"] += f"\n{q_text} => {text}"
        idx += 1; context.user_data["q_index"] = idx
        if idx < len(qs):
            await update.message.reply_text(f"✅ تمام!\n\n{qs[idx]}", reply_markup=cancel_kb())
            return GET_DETAILS
        # خلص كل الاسئلة - امشي للدفع
        data=context.user_data; exp=data.get("expected",0)
        await update.message.reply_text(
            f"📋 **ملخص طلبك الكامل:**\n\n🛠 الخدمة: {data.get('service_name')}\n💰 المبلغ: {exp:,} جنيه\n👤 الاسم: {data.get('name')}\n📱 التلفون: {data.get('phone')}\n📝 المواصفات:\n{data.get('details')}\n\n💳 حول على بنكك:\n**الاسم: {OUR_NAME}**\n**الحساب: {OUR_ACCOUNT_DISPLAY}**\n\nوبعد تحول، رسل صورة الاشعار هنا 📸",
            parse_mode="Markdown", reply_markup=cancel_kb())
        return GET_RECEIPT
    except Exception as e:
        logger.error(f"details error: {e}"); await update.message.reply_text("اكتب ردك هنا 👇"); return GET_DETAILS

async def get_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if not update.message or not update.message.photo:
            await update.message.reply_text("⚠️ دي ما صورة، رسل صورة الاشعار 📸"); return GET_RECEIPT
        uid=update.effective_user.id; username=update.effective_user.username or ""; data=context.user_data; expected=data.get("expected",0); service=data.get("service_name","خدمة"); details=data.get("details","") or "ما كتب تفاصيل"
        status_msg=await update.message.reply_text("⏳ جاري التأكد من الاشعار... انتظر ثواني 🔍")
        try:
            photo=update.message.photo[-1]; file=await photo.get_file(); image_bytes=await file.download_as_bytearray()
        except:
            await status_msg.edit_text("❌ ما قدرت انزل الصورة، حاول تاني 📸"); return GET_RECEIPT
        ocr=ocr_image(bytes(image_bytes))
        if ocr.get("error") or len(ocr.get("raw","").strip())<5:
            # ما بنقول شبكة ضعيفة تاني - بنرسل للادمن طوالي
            oid=save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, 0, "", photo.file_id, details)
            await status_msg.edit_text("✅ تم استلام اشعارك!\n⏳ الاشعار واضح لكن الفحص التلقائي ما قراه، رسلتو للادمن يراجعو يدوي وانتظر التأكيد 🙏")
            await send_to_admin(context, oid, uid, username, data, service, expected, 0, 0, "OCR ما قرا - الصورة واضحة لكن الفحص فشل - مراجعة يدوية", photo.file_id, "OCR failed", details)
            context.user_data.clear(); return ConversationHandler.END
        chk=check_receipt(ocr["raw"], expected)
        if chk["trx_id"] and is_trx_used(chk["trx_id"]):
            await status_msg.edit_text("❌ الاشعار ده اتستخدم قبل كده! 🚫"); context.user_data.clear(); return ConversationHandler.END
        if not chk["date_ok"]:
            await status_msg.edit_text(f"❌ التاريخ غلط!\n📅 لازم الاشعار يكون بتاع اليوم او امس\n🔍 اللقيتو: {chk['found_date'] or 'ما اتقرا'}\n\nرسل اشعار جديد 📸"); return GET_RECEIPT
        if not chk["name_ok"] and not chk["account_ok"]:
            await status_msg.edit_text(f"❌ الاشعار ده ما محول لحسابك!\n👤 المفروض يكون محول لـ:\n{OUR_NAME}\n{OUR_ACCOUNT_DISPLAY}\n\nالاشعار ده محول لزول تاني، راجع ورسل الصح 📸"); return GET_RECEIPT
        if chk["is_suspicious"]:
            oid=save_order(uid, username, data.get("name",""), data.get("phone",""), service, expected, chk["paid"], chk["trx_id"], photo.file_id, details)
            await status_msg.edit_text("✅ تم استلام اشعارك!\n⏳ فيهو حاجات ناقصة، رسلتو للادمن يراجعو يدوي 🔍")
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
        logger.error(f"CRITICAL receipt: {e}\n{traceback.format_exc()}")
        try: await update.message.reply_text("⚠️ حصل خطأ، رسل الاشعار تاني 🙏")
        except: pass
        return GET_RECEIPT

async def send_to_admin(context, oid, uid, username, data, service, expected, paid, diff, reason, photo_id, ocr_raw, details):
    if not ADMIN_ID: return
    caption=(f"🔔 طلب #{oid}\n📌 {reason}\n\n👤 {data.get('name')}\n📱 {data.get('phone')}\n🆔 @{username} - {uid}\n🛠 {service}\n💰 المطلوب: {expected:,} - المدفوع: {paid:,} - الفرق: {diff:,}\n\n📝 المواصفات:\n{details}\n\n📄 النص المقروء:\n{ocr_raw[:300]}")
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("✅ تأكيد الدفع", callback_data=f"approve_{oid}")],[InlineKeyboardButton("❌ رفض", callback_data=f"reject_{oid}")]])
    try: await context.bot.send_photo(chat_id=ADMIN_ID, photo=photo_id, caption=caption, reply_markup=kb)
    except Exception as e: logger.error(e)
async def admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer(); action, oid_str=q.data.split("_"); oid=int(oid_str); order=get_order(oid)
    if not order: await q.edit_message_caption("⚠️ الطلب ما موجود"); return
    _, user_id, username, name, phone, service, expected, paid, trx_id, status, photo_id, details, created_at = order if len(order)==13 else (*order, "")
    if status!="pending": await q.edit_message_caption(f"⚠️ اتعالج: {status}"); return
    if action=="approve":
        update_order_status(oid,"approved"); await q.edit_message_caption(f"✅ تم تأكيد #{oid}\n👤 {name} - {service} - {paid:,} ج")
        try: await context.bot.send_message(chat_id=user_id, text=f"🎉 تم تأكيد دفعك ✅\n🛠 {service}\n💰 {paid:,} جنيه\nح نبدا في طلبك وح نتواصل معاك في {phone} 🙏")
        except: pass
    else:
        update_order_status(oid,"rejected"); await q.edit_message_caption(f"❌ تم رفض #{oid}")
        try: await context.bot.send_message(chat_id=user_id, text=f"❌ تم رفض اشعارك: {service}")
        except: pass
async def orders_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id!=ADMIN_ID: await update.message.reply_text("⛔ ما الادمن"); return
    rows=get_pending()
    if not rows: await update.message.reply_text("✅ ما في طلبات معلقة"); return
    await update.message.reply_text("📋 المعلقة:\n\n"+"\n".join([f"#{r[0]} - {r[3]} - {r[5]} - {r[7]:,} ج" for r in rows]))
async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id!=ADMIN_ID: await update.message.reply_text("⛔ ما الادمن"); return
    total, ac, asum, pend=get_stats(); await update.message.reply_text(f"📊 اليوم:\n📦 {total}\n✅ {ac}\n💰 {asum:,} ج\n⏳ {pend}")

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
            # هنا الاصلاح: هاندلر واحد يقبل كل شي، وما في fallback يخطف الرسائل
            GET_DETAILS: [MessageHandler(filters.ALL & ~filters.COMMAND, get_details)],
            GET_RECEIPT: [MessageHandler(filters.PHOTO, get_receipt), MessageHandler(filters.TEXT & ~filters.COMMAND, get_receipt)],
        },
        fallbacks=[CommandHandler("cancel", cancel), CallbackQueryHandler(cancel, pattern="^cancel$")],
        allow_reentry=True,
    )
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(admin_action, pattern="^(approve|reject)_\\d+$"))
    app.add_handler(CommandHandler("orders", orders_cmd)); app.add_handler(CommandHandler("stats", stats_cmd))
    # شلت fallback نهائيا عشان ما يقول ما فهمت تاني
    print("🤖 Bot started..."); app.run_polling()
if __name__=="__main__": main()
