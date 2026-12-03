import os, re, json, hashlib, sqlite3, logging, io, random
from datetime import date, timedelta, datetime
from PIL import Image, ImageOps, ImageEnhance
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ====== بياناتك الثابتة ======
TOKEN = os.getenv("TELEGRAM_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
OCR_API_KEY = os.getenv("OCR_API_KEY", "helloworld")
OUR_NAME = "عبدالله ادم محمد سليمان"
OUR_ACCOUNT = "9879847"
OUR_ACCOUNT_DISPLAY = "9879847"
WHATSAPP = os.getenv("WHATSAPP", "0910000000")
SHOP_NAME = "متجر عبدالله للخدمات ✅"

# ====== الخدمات والاسعار ======
SERVICES = {
    "cv": {"name": "📄 سيرة ذاتية احترافية", "price": 10000, "time": "خلال 24 ساعة", "desc": "سيرة ذاتية CV احترافية بالعربي والانجليزي"},
    "card": {"name": "💳 كرت شخصي / عمل", "price": 15000, "time": "خلال 24 ساعة", "desc": "تصميم كرت فخم وجاهز للطباعة"},
    "presentation": {"name": "📊 عرض تقديمي", "price": 20000, "time": "خلال يومين", "desc": "عرض PowerPoint احترافي"},
    "poster": {"name": "🖼️ بوستر / اعلان", "price": 12000, "time": "خلال 24 ساعة", "desc": "بوستر سوشيال ميديا جذاب"},
    "custom": {"name": "✨ طلب مخصص", "price": 0, "time": "حسب الاتفاق", "desc": "عندك فكرة تانية؟ اطلبها هنا"},
}
DISCOUNTS = {"FIRST10": 0.10, "FRIEND": 0.10}

# ====== قاعدة البيانات ======
def db():
    c = sqlite3.connect("orders.db"); return c
def init_db():
    c=db(); cur=c.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT, service TEXT, details TEXT, price INTEGER, status TEXT, trx_id TEXT, img_hash TEXT, created_at TEXT, lang TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT, points INTEGER DEFAULT 0, orders_count INTEGER DEFAULT 0, lang TEXT DEFAULT 'ar')")
    c.commit(); c.close()
init_db()

def get_user(uid):
    c=db(); cur=c.cursor(); cur.execute("SELECT * FROM users WHERE user_id=?", (uid,)); r=cur.fetchone(); c.close(); return r
def save_user(uid, username, lang="ar"):
    c=db(); cur=c.cursor(); cur.execute("INSERT OR IGNORE INTO users(user_id,username,points,orders_count,lang) VALUES(?,?,?,?,?)", (uid, username, 0, 0, lang)); c.commit(); c.close()
def add_points(uid, p=10):
    c=db(); cur=c.cursor(); cur.execute("UPDATE users SET points=points+?, orders_count=orders_count+1 WHERE user_id=?", (p, uid)); c.commit(); c.close()

# ====== ادوات ======
def normalize_arabic(t):
    if not t: return ""
    t=t.replace("أ","ا").replace("إ","ا").replace("آ","ا").replace("ة","ه").replace("ى","ي").replace("ؤ","و").replace("ئ","ي")
    return t.lower()
def extract_trx_id(raw):
    m=re.search(r'(\d{8,20})', raw or "")
    return m.group(1) if m else ""
def img_hash(b): return hashlib.md5(b).hexdigest()

# ====== OCR + قلب الالوان للاشعار الاخضر ======
def preprocess_image(image_bytes):
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        gray = img.convert("L")
        inverted = ImageOps.invert(gray.convert("RGB")).convert("L")
        enhanced = ImageEnhance.Contrast(inverted).enhance(2.0)
        buf=io.BytesIO(); enhanced.save(buf, format="JPEG", quality=95); return buf.getvalue()
    except Exception as e:
        logger.error(f"Preprocess: {e}"); return image_bytes

def ocr_image(image_bytes):
    for img_data in [preprocess_image(image_bytes), image_bytes]:
        for att in [
            {"apikey": OCR_API_KEY, "language": "ara", "OCREngine": "2", "scale": True, "isOverlayRequired": False},
            {"apikey": OCR_API_KEY, "language": "ara", "OCREngine": "1", "scale": True, "isOverlayRequired": False},
            {"apikey": OCR_API_KEY, "language": "eng", "OCREngine": "2", "scale": True, "isOverlayRequired": False},
        ]:
            try:
                r=requests.post("https://api.ocr.space/parse/image", files={"file": ("receipt.jpg", img_data)}, data=att, timeout=60)
                j=r.json()
                if j.get("IsErroredOnProcessing"): continue
                raw="".join([x.get("ParsedText","")+"\n" for x in j.get("ParsedResults",[])])
                if len(raw.strip())>10: return {"raw": raw, "error": None}
            except Exception as e: logger.error(f"OCR: {e}"); continue
    return {"raw": "", "error": "all_failed"}

def check_receipt(raw, expected):
    raw_norm=normalize_arabic(raw); clean=re.sub(r'\s+',' ',raw)
    to_match=re.search(r'الى حساب\s*[:\s]*([\d\s]{10,25})', clean)
    from_match=re.search(r'من حساب\s*[:\s]*([\d\s]{10,25})', clean)
    to_account=re.sub(r'\D','', to_match.group(1)) if to_match else ""
    from_account=re.sub(r'\D','', from_match.group(1)) if from_match else ""
    if OUR_ACCOUNT in from_account:
        return {"is_my_outgoing": True, "raw": raw, "to_account": to_account}
    acc_ok = OUR_ACCOUNT in to_account
    today=date.today(); yest=today-timedelta(days=1); date_ok=False; found=""
    for d in [today, yest]:
        for fmt in [d.strftime("%d-%b-%Y"), d.strftime("%d/%m/%Y"), d.strftime("%Y-%m-%d"), d.strftime("%d-%m-%Y")]:
            if fmt.lower() in raw.lower(): date_ok=True; found=fmt; break
        if date_ok: break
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
    return {"date_ok":date_ok,"found_date":found,"account_ok":acc_ok,"to_account":to_account,"amount_ok":amount_ok,"paid":paid,"diff":diff,"is_suspicious":len(missing)>=3,"missing_format":missing,"trx_id":extract_trx_id(raw),"raw":raw}

# ====== لوحات المفاتيح ======
def main_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🛒 اطلب هسي", callback_data="order"), InlineKeyboardButton("💰 الاسعار", callback_data="prices")],
        [InlineKeyboardButton("📸 اعمالنا", callback_data="works"), InlineKeyboardButton("⭐ اراء الزبائن", callback_data="reviews")],
        [InlineKeyboardButton("📦 طلباتي", callback_data="myorders"), InlineKeyboardButton("📞 تواصل مع الادمن", callback_data="contact")],
    ])
def services_kb():
    btns=[]
    for k,v in SERVICES.items(): btns.append([InlineKeyboardButton(f"{v['name']} - {v['price'] if v['price'] else 'حسب الاتفاق'} ج", callback_data=f"svc:{k}")])
    btns.append([InlineKeyboardButton("🔙 رجوع", callback_data="home")]); return InlineKeyboardMarkup(btns)

def prices_text():
    t=f"💰 *اسعار {SHOP_NAME}*\n\n"
    for k,v in SERVICES.items():
        p=f"{v['price']} جنيه" if v['price'] else "حسب الاتفاق"
        t+=f"{v['name']}\n💵 السعر: {p}\n⏱️ التسليم: {v['time']}\n📝 {v['desc']}\n\n"
    t+=f"🎁 كود خصم: `FIRST10` خصم 10% لاول طلب\n💳 الدفع: بنكك - {OUR_NAME} - {OUR_ACCOUNT_DISPLAY}"
    return t

# ====== الرد الذكي على اي سؤال ======
async def smart_reply(update, text):
    n=normalize_arabic(text)
    if any(x in n for x in ["سلام","اهلا","هاي","مرحبا","صباح","مساء","السلام"]):
        await update.message.reply_text(f"اهلا بيك نورت {SHOP_NAME} 😍\nتحب تطلب شنو اليوم؟", reply_markup=main_kb()); return True
    if any(x in n for x in ["بكم","سعر","اسعار","تكلفه","تكلفة","price","كم"]):
        await update.message.reply_text(prices_text(), parse_mode="Markdown", reply_markup=main_kb()); return True
    if any(x in n for x in ["كيف اطلب","طريقه الطلب","طريقة","اطلب كيف","order"]):
        await update.message.reply_text("🛒 *طريقة الطلب سهلة:*\n1️⃣ اختار الخدمة\n2️⃣ اكتب التفاصيل\n3️⃣ حول على بنكك\n4️⃣ رسل الاشعار\n5️⃣ بنأكد ليك ونسلمك ✅", parse_mode="Markdown", reply_markup=services_kb()); return True
    if any(x in n for x in ["كيف ادفع","دفع","بنكك","تحويل","ادفع كيف","payment"]):
        await update.message.reply_text(f"💳 *الدفع على بنكك:*\nالاسم: {OUR_NAME}\nالحساب: `{OUR_ACCOUNT_DISPLAY}`\nبعد التحويل رسل الاشعار هنا 📸", parse_mode="Markdown"); return True
    if any(x in n for x in ["كم زمن","متين","زمن","تاخد كم","تسليم","متى"]):
        await update.message.reply_text("⏱️ *زمن التسليم:*\n📄 سيرة ذاتية: 24 ساعة\n💳 كرت: 24 ساعة\n📊 عرض: يومين\n🖼️ بوستر: 24 ساعة\n⚡ عندنا خدمة مستعجلة لو مستعجل!", parse_mode="Markdown"); return True
    if any(x in n for x in ["وين","مكانك","موقع","عنوان","واتساب","رقمك","تلفون"]):
        await update.message.reply_text(f"📍 احنا اونلاين، بنشتغل تليجرام وواتساب\n📱 واتساب: {WHATSAPP}\n📞 تليجرام: هنا طوالي", reply_markup=main_kb()); return True
    if any(x in n for x in ["طلبي","تتبع","وصل وين","track","حاله","حالة"]):
        await update.message.reply_text("📦 عشان اتتبع طلبك، اكتب `/track` ورقم الطلب\nمثال: `/track 5`\nاو دوس طلباتي", reply_markup=main_kb()); return True
    if any(x in n for x in ["الغي","استرجاع","الغاء","ارجع","refund","cancel"]):
        await update.message.reply_text("📜 *سياسة الالغاء:*\n- قبل ما نبدا الشغل: استرجاع كامل ✅\n- بعد ما بدينا: تعديل مجاني مرة واحدة ✅\n- لو عايز تلغي، اكتب `/cancel` ورقم الطلب"); return True
    if any(x in n for x in ["تعديل","عدل","غير","modify"]):
        await update.message.reply_text("✏️ التعديل مجاني مرة واحدة لأي طلب ✅\nرسل لي التعديل العايزو، ورقم الطلب"); return True
    if any(x in n for x in ["غالي","غاليه","سعر عالي","expensive"]):
        await update.message.reply_text("😍 عندنا ليك خصم! استخدم كود `FIRST10` خصم 10%\nوالجودة تستاهل والله، شوف اعمالنا 👇", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📸 اعمالنا", callback_data="works")]])); return True
    if any(x in n for x in ["مستعجل","سريع","urgent","بكره","بكرة"]):
        await update.message.reply_text("⚡ عندنا خدمة مستعجلة! رسل طلبك هسي واكتب `مستعجل` وحنحاول نخلصو ليك اسرع ما يمكن"); return True
    if any(x in n for x in ["شكرا","تمام","اوكي","تسلم","ممتاز","جميل"]):
        await update.message.reply_text("العفو 😍 نورتنا! تحب تطلب خدمة تانية؟", reply_markup=main_kb()); return True
    if any(x in n for x in ["روبوت","زول","بشر","انت منو","انت مين"]):
        await update.message.reply_text("انا مساعد المتجر 🤖، بس الادمن عبدالله بيراجع كل الطلبات بنفسو وبيسلمك الشغل ✅"); return True
    if any(x in n for x in ["خصم","عرض","تخفيض","discount","offer"]):
        await update.message.reply_text("🎁 عندك خصم 10% بكود `FIRST10`\nولو جبت صاحبك، انت وهو تاخدو خصم 10% بكود `FRIEND`"); return True
    return False

# ====== الاوامر ======
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u=update.effective_user; save_user(u.id, u.username or u.first_name)
    await update.message.reply_text(f"اهلا بيك {u.first_name} 😍\n\n🏪 *{SHOP_NAME}*\nسيرة ذاتية | كروت | عروض | بوسترات\n\nضمان استرجاع ✅ تعديل مجاني ✅ تسليم سريع ✅", parse_mode="Markdown", reply_markup=main_kb())

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🆘 *المساعدة:*\n/start - القائمة الرئيسية\n/prices - الاسعار\n/myorders - طلباتي\n/track 5 - تتبع طلب رقم 5\n/contact - التواصل مع الادمن\n/works - اعمالنا\n/reviews - اراء الزبائن\n/cancel - الغاء طلب", parse_mode="Markdown", reply_markup=main_kb())

async def prices_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(prices_text(), parse_mode="Markdown", reply_markup=main_kb())

async def myorders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid=update.effective_user.id; c=db(); cur=c.cursor(); cur.execute("SELECT id,service,price,status,created_at FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)); rows=cur.fetchall(); c.close()
    if not rows: await update.message.reply_text("لسة ما عندك طلبات، اطلب هسي 😍", reply_markup=services_kb()); return
    t="📦 *طلباتك:*\n\n"
    for r in rows: t+=f"رقم {r[0]} | {r[1]} | {r[2]} ج | {r[3]} | {r[4]}\n"
    await update.message.reply_text(t, parse_mode="Markdown")

async def track_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args: await update.message.reply_text("اكتب `/track 5` - رقم طلبك"); return
    oid=context.args[0]; c=db(); cur=c.cursor(); cur.execute("SELECT service,price,status FROM orders WHERE id=?", (oid,)); r=cur.fetchone(); c.close()
    if not r: await update.message.reply_text("الطلب ده ما موجود، اتاكد من الرقم"); return
    steps={"pending_receipt":"✅ تم الاستلام ⏳ بانتظار الاشعار","pending_admin":"✅ تم تأكيد الدفع 🔄 قيد المراجعة","confirmed":"✅ تم التأكيد 🔄 شغالين فيهو","delivered":"✅ تم التسليم 🎉","rejected":"❌ تم الرفض"}
    await update.message.reply_text(f"📦 *طلب رقم {oid}*\nالخدمة: {r[0]}\nالسعر: {r[1]} ج\nالحالة: {steps.get(r[2], r[2])}", parse_mode="Markdown")

async def contact_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"📞 *تواصل مع الادمن:*\nواتساب: {WHATSAPP}\nاو اكتب رسالتك هنا وحنوصلها للادمن طوالي", parse_mode="Markdown")
    context.user_data["contacting"]=True

async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("عشان تلغي، اكتب رقم الطلب، مثلا `الغي 5`")

async def works_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📸 *اعمالنا:*\n📄 سيرة ذاتية - طلبها 50 زبون واتقبلو في شغل\n💳 كرت عمل فخم - جاهز للطباعة\n📊 عرض تقديمي - لشركات وطلاب\n\nاطلب هسي وخلينا نعمل ليك زيها 😍", reply_markup=services_kb())

async def reviews_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⭐ *اراء الزبائن:*\n⭐⭐⭐⭐⭐ `شغل ممتاز وسريع، السي في اتقبلت` - احمد\n⭐⭐⭐⭐⭐ `الكرت طلع فخم شديد` - مريم\n⭐⭐⭐⭐⭐ `التعامل راقي والتسليم في وقتو` - محمد\n\nقيّم بعد ما تستلم طلبك 😍")

async def dashboard_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    c=db(); cur=c.cursor(); cur.execute("SELECT COUNT(*), SUM(price) FROM orders WHERE status='confirmed'"); a=cur.fetchone(); cur.execute("SELECT COUNT(*) FROM orders WHERE status LIKE 'pending%'"); b=cur.fetchone(); c.close()
    await update.message.reply_text(f"📊 *لوحة التحكم:*\n✅ طلبات مؤكدة: {a[0]}\n💰 اجمالي: {a[1] or 0} ج\n⏳ معلقة: {b[0]}", parse_mode="Markdown")

async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    msg=" ".join(context.args)
    if not msg: await update.message.reply_text("اكتب `/broadcast رسالتك`"); return
    c=db(); cur=c.cursor(); cur.execute("SELECT user_id FROM users"); rows=cur.fetchall(); c.close()
    sent=0
    for (uid,) in rows:
        try: await context.bot.send_message(uid, f"📣 *اعلان:*\n{msg}", parse_mode="Markdown"); sent+=1
        except: pass
    await update.message.reply_text(f"تم الارسال لـ {sent} زبون ✅")

async def deliver_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    if not context.args: await update.message.reply_text("اكتب `/deliver 5`"); return
    oid=context.args[0]; c=db(); cur=c.cursor(); cur.execute("SELECT user_id,service FROM orders WHERE id=?", (oid,)); r=cur.fetchone()
    if not r: await update.message.reply_text("الطلب ما موجود"); return
    cur.execute("UPDATE orders SET status='delivered' WHERE id=?", (oid,)); c.commit(); c.close()
    try: await context.bot.send_message(r[0], f"🎉 *تم تسليم طلبك رقم {oid}!*\nالخدمة: {r[1]}\n\nقيّم خدمتنا من 1 لـ 5 ⭐\nشكرا لثقتك فينا 😍", parse_mode="Markdown")
    except: pass
    await update.message.reply_text("تم التسليم ✅")

# ====== ازرار ======
async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer(); data=q.data
    if data=="home": await q.message.reply_text("القائمة الرئيسية", reply_markup=main_kb())
    elif data=="prices": await q.message.reply_text(prices_text(), parse_mode="Markdown", reply_markup=main_kb())
    elif data=="works": await works_cmd(update, context)
    elif data=="reviews": await reviews_cmd(update, context)
    elif data=="myorders": await myorders(update, context)
    elif data=="contact": await contact_cmd(update, context)
    elif data=="order": await q.message.reply_text("اختار الخدمة:", reply_markup=services_kb())
    elif data.startswith("svc:"):
        key=data.split(":")[1]; svc=SERVICES[key]; context.user_data["service"]=key; context.user_data["state"]="GET_DETAILS"
        price=f"{svc['price']} جنيه" if svc['price'] else "حسب الاتفاق"
        await q.message.reply_text(f"اخترت: *{svc['name']}*\n💵 {price}\n⏱️ {svc['time']}\n\nاكتب تفاصيل طلبك (اسمك، خبرتك، الالوان العايزها...)\nاو دوس تخطي", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⏭️ تخطي", callback_data="skip_details")]]))
    elif data=="skip_details":
        context.user_data["details"]="بدون تفاصيل"; context.user_data["state"]="GET_DISCOUNT"
        await q.message.reply_text("عندك كود خصم؟ اكتبو او دوس تخطي", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⏭️ تخطي", callback_data="skip_discount")]]))
    elif data=="skip_discount":
        await go_payment(q.message, context)
    elif data.startswith("admin_approve:"):
        oid=data.split(":")[1]; c=db(); cur=c.cursor(); cur.execute("SELECT user_id,service,price FROM orders WHERE id=?", (oid,)); r=cur.fetchone(); cur.execute("UPDATE orders SET status='confirmed' WHERE id=?", (oid,)); c.commit(); c.close()
        if r:
            add_points(r[0], 10)
            try: await context.bot.send_message(r[0], f"✅ *تم تأكيد طلبك رقم {oid}!*\nالخدمة: {r[1]}\nشغالين فيهو هسي 🔄", parse_mode="Markdown")
            except: pass
        await q.message.reply_text(f"تم التأكيد ✅ طلب {oid}")
    elif data.startswith("admin_reject:"):
        oid=data.split(":")[1]; c=db(); cur=c.cursor(); cur.execute("SELECT user_id FROM orders WHERE id=?", (oid,)); r=cur.fetchone(); cur.execute("UPDATE orders SET status='rejected' WHERE id=?", (oid,)); c.commit(); c.close()
        if r:
            try: await context.bot.send_message(r[0], f"❌ طلبك رقم {oid} اترفض، تواصل مع الادمن للتفاصيل")
            except: pass
        await q.message.reply_text(f"تم الرفض ❌ طلب {oid}")

async def go_payment(msg, context):
    key=context.user_data.get("service"); svc=SERVICES[key]; price=svc["price"]
    disc=context.user_data.get("discount", 0); final=int(price*(1-disc))
    context.user_data["final_price"]=final; context.user_data["state"]="GET_RECEIPT"
    c=db(); cur=c.cursor(); cur.execute("INSERT INTO orders(user_id,username,service,details,price,status,created_at) VALUES(?,?,?,?,?,?,?)", (msg.chat.id, msg.chat.username or "", svc["name"], context.user_data.get("details",""), final, "pending_receipt", datetime.now().strftime("%Y-%m-%d %H:%M"))); oid=cur.lastrowid; c.commit(); c.close()
    context.user_data["order_id"]=oid
    await msg.reply_text(f"🧾 *فاتورة رقم {oid}*\nالخدمة: {svc['name']}\nالسعر: {final} ج\n\n💳 *حول على بنكك:*\nالاسم: {OUR_NAME}\nالحساب: `{OUR_ACCOUNT_DISPLAY}`\n\nبعد التحويل رسل صورة الاشعار هنا 📸", parse_mode="Markdown")

# ====== الرسائل النصية ======
async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg=update.message; text=msg.text or ""
    state=context.user_data.get("state")
    # تواصل مع الادمن
    if context.user_data.get("contacting"):
        context.user_data["contacting"]=False
        try: await context.bot.send_message(ADMIN_ID, f"📩 رسالة من @{msg.from_user.username} ({msg.from_user.id}):\n{text}")
        except: pass
        await msg.reply_text("تم ارسال رسالتك للادمن ✅ حيرد عليك قريب"); return
    # الغاء
    if "الغي" in text or "الغاء" in text:
        m=re.search(r'(\d+)', text)
        if m:
            oid=m.group(1); c=db(); cur=c.cursor(); cur.execute("UPDATE orders SET status='cancelled' WHERE id=? AND user_id=?", (oid, msg.from_user.id)); c.commit(); c.close()
            await msg.reply_text(f"تم الغاء طلب {oid} ✅"); return
    if state=="GET_DETAILS":
        context.user_data["details"]=text; context.user_data["state"]="GET_DISCOUNT"
        await msg.reply_text("عندك كود خصم؟ اكتبو او دوس تخطي", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⏭️ تخطي", callback_data="skip_discount")]])); return
    if state=="GET_DISCOUNT":
        code=text.strip().upper()
        if code in DISCOUNTS: context.user_data["discount"]=DISCOUNTS[code]; await msg.reply_text(f"🎁 تم تطبيق خصم {int(DISCOUNTS[code]*100)}% ✅")
        else: context.user_data["discount"]=0; await msg.reply_text("الكود ده ما صحيح، حنكمل بدون خصم")
        await go_payment(msg, context); return
    # رد ذكي على اي سؤال
    if await smart_reply(update, text): return
    # لو ما فهم
    await msg.reply_text("ما فهمت قصدك بالظبط 🤔\nهل قصدك كده؟", reply_markup=main_kb())

# ====== الصور - الاشعار ======
async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg=update.message; state=context.user_data.get("state"); oid=context.user_data.get("order_id"); expected=context.user_data.get("final_price", 0)
    if state!="GET_RECEIPT" or not oid:
        await msg.reply_text("لو عايز ترسل اشعار، اطلب اول من القائمة 😍", reply_markup=main_kb()); return
    await msg.reply_text("⏳ جاري فحص الاشعار...")
    try:
        photo=msg.photo[-1]; f=await photo.get_file(); b=await f.download_as_bytearray(); b=bytes(b)
    except Exception as e:
        await msg.reply_text("ما قدرت اقرا الصورة، رسلها تاني"); return
    h=img_hash(b)
    c=db(); cur=c.cursor(); cur.execute("SELECT id FROM orders WHERE img_hash=?", (h,)); dup=cur.fetchone()
    if dup:
        await msg.reply_text(f"⚠️ الاشعار ده مستخدم قبل كده في طلب رقم {dup[0]}، ما ينفع يتكرر"); return
    ocr=ocr_image(b)
    if ocr["error"]:
        # لو OCR فشل، ارسل للادمن للمراجعة اليدوية
        try: await context.bot.send_photo(ADMIN_ID, msg.photo[-1].file_id, caption=f"⚠️ OCR فشل - مراجعة يدوية\nطلب {oid} | المبلغ {expected} | @{msg.from_user.username}")
        except: pass
        await msg.reply_text("⚠️ الاشعار واضح لكن الفحص التلقائي ما قراه، رسلناه للادمن حيراجعو يدوي ويرجع ليك ✅"); return
    chk=check_receipt(ocr["raw"], expected)
    if chk.get("is_my_outgoing"):
        await msg.reply_text(f"⚠️ ده اشعار طالع منك انت!\nانت رسلت من حسابك {OUR_ACCOUNT_DISPLAY} لزول تاني.\nالمفروض الزبون هو اليرسل ليك.\n\nالزبون لازم يحول ليك على:\nالاسم: {OUR_NAME}\nالحساب: {OUR_ACCOUNT_DISPLAY}"); return
    if not chk["account_ok"]:
        await msg.reply_text(f"❌ الاشعار ده ما محول ليك!\nالمستلم في الاشعار: {chk.get('to_account')}\nحسابك: {OUR_ACCOUNT_DISPLAY}\nاتاكد انو الزبون حول ليك انت."); return
    if not chk["date_ok"]:
        await msg.reply_text("❌ تاريخ الاشعار قديم، لازم يكون اليوم او امبارح"); return
    if not chk["amount_ok"]:
        await msg.reply_text(f"❌ المبلغ ما مطابق!\nالمطلوب: {expected} ج\nالمدفوع: {chk['paid']} ج\nالفرق: {chk['diff']} ج"); return
    # نجاح - احفظ وارسل للادمن
    c=db(); cur=c.cursor(); cur.execute("UPDATE orders SET status='pending_admin', trx_id=?, img_hash=? WHERE id=?", (chk["trx_id"], h, oid)); c.commit(); c.close()
    context.user_data["state"]=None
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("✅ تأكيد", callback_data=f"admin_approve:{oid}"), InlineKeyboardButton("❌ رفض", callback_data=f"admin_reject:{oid}")]])
    try: await context.bot.send_photo(ADMIN_ID, msg.photo[-1].file_id, caption=f"🧾 طلب جديد {oid}\n@{msg.from_user.username}\nالمبلغ: {chk['paid']} ج\nرقم العملية: {chk['trx_id']}", reply_markup=kb)
    except: pass
    await msg.reply_text(f"✅ *الاشعار مطابق!*\nالمبلغ: {chk['paid']} ج\nرقم العملية: {chk['trx_id']}\n\nرسلناه للادمن للتأكيد النهائي، وحنبلغك ✅", parse_mode="Markdown")

async def on_sticker(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("😂 ملصق جميل! تحب تطلب شنو؟", reply_markup=main_kb())
async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🎤 سمعنا فويسك، حنحولو للادمن ويرد عليك ✅")
    try: await context.bot.send_message(ADMIN_ID, f"🎤 فويس من @{update.message.from_user.username}")
    except: pass

def main():
    app=ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start)); app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("prices", prices_cmd)); app.add_handler(CommandHandler("myorders", myorders))
    app.add_handler(CommandHandler("track", track_cmd)); app.add_handler(CommandHandler("contact", contact_cmd))
    app.add_handler(CommandHandler("cancel", cancel_cmd)); app.add_handler(CommandHandler("works", works_cmd))
    app.add_handler(CommandHandler("reviews", reviews_cmd)); app.add_handler(CommandHandler("dashboard", dashboard_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd)); app.add_handler(CommandHandler("deliver", deliver_cmd))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_handler(MessageHandler(filters.Sticker.ALL, on_sticker))
    app.add_handler(MessageHandler(filters.VOICE, on_voice))
    print("Bot running..."); app.run_polling()

if __name__=="__main__": main()
