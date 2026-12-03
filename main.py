# ============================================================
# ✨ KHIDMA | خِدمَة ✨ - V3 النهائية
# تحقق اشعار + واتساب عادي + ادمن كامل + بدون اخطاء
# ============================================================
import os, re, sqlite3, logging, hashlib
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TOKEN = (os.getenv("TELEGRAM_TOKEN", "") or os.getenv("TOKEN", "") or os.getenv("BOT_TOKEN", "")).strip().strip('"').strip("'")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
SHOP_NAME = "✨ KHIDMA | خِدمَة ✨"
OUR_NAME = "عبدالله ادم محمد سليمان"
OUR_ACCOUNT = "9879847"
WHATSAPP = "249900623733"
WHATSAPP_DISPLAY = "+249900623733"
# رابط الواتساب العادي - بيخير الزبون بين العادي والاعمال
WHATSAPP_LINK = f"https://api.whatsapp.com/send?phone={WHATSAPP}&text={ 'اهلا KHIDMA عايز استفسر' }".replace(" ", "%20")
WHATSAPP_BUSINESS = f"https://wa.me/{WHATSAPP}"

SERVICES = {
    "cv": {"name": "📄 سيرة ذاتية احترافية", "price": 10000, "desc": "سيرة ذاتية CV احترافية بالعربي والانجليزي", "time": "24 ساعة", "rate": "4.9"},
    "research": {"name": "🎓 بحث جامعي", "price": 15000, "desc": "بحوث جامعية مرتبة وموثقة", "time": "48 ساعة", "rate": "4.8"},
    "letter": {"name": "📝 كتابة خطاب", "price": 5000, "desc": "خطاب رسمي احترافي", "time": "12 ساعة", "rate": "5.0"},
    "design": {"name": "🎨 تصميم", "price": 8000, "desc": "تصميم سوشيال وبوسترات", "time": "24 ساعة", "rate": "4.9"},
}

# ====== DB - اصلاح خطأ fetchone ======
def get_conn():
    conn = sqlite3.connect("orders.db", check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, username TEXT, fullname TEXT,
        service TEXT, price INTEGER, details TEXT,
        receipt_name TEXT, receipt_amount INTEGER, trx_id TEXT, photo_id TEXT,
        status TEXT DEFAULT 'pending', reason TEXT, created TEXT
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY, username TEXT, fullname TEXT
    )""")
    conn.commit()
    return conn

def save_user(user):
    conn = get_conn(); cur = conn.cursor()
    cur.execute("INSERT OR IGNORE INTO users(user_id,username,fullname) VALUES(?,?,?)", (user.id, user.username or "", user.full_name or ""))
    conn.commit(); conn.close()

def get_order(oid):
    conn = get_conn(); cur = conn.cursor()
    cur.execute("SELECT * FROM orders WHERE id=?", (oid,)); r = cur.fetchone(); conn.close(); return r

def card_order(o):
    # o: 0 id,1 user,2 username,3 fullname,4 service,5 price,6 details,7 receipt_name,8 receipt_amount,9 trx,10 photo,11 status,12 reason,13 created
    m = {"pending": "⏳ قيد المراجعة", "approved": "✅ تم القبول - قيد التنفيذ", "done": "🎉 تم التنفيذ", "rejected": "❌ تم الرفض", "cancelled": "🗑️ تم الالغاء"}
    match = "✅ متطابق" if o[8] == o[5] else f"⚠️ مختلف! المتوقع {o[5]:,} و الحولو {o[8]:,}" if o[8] else "—"
    name_warn = "✅" if (o[7] or "").strip().lower() in (o[3] or "").lower() or (o[3] or "").lower() in (o[7] or "").lower() else "⚠️ الاسم مختلف - راجع!"
    return (f"🔔 طلب جديد - ORD-{o[0]}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"👤 الزبون: {o[3]}\n"
            f"🆔 @{o[2] or 'بدون'}\n"
            f"📄 الخدمة: {SERVICES.get(o[4], {}).get('name', o[4])}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"💳 الاسم في الاشعار: {o[7] or '-'} {name_warn}\n"
            f"💰 المبلغ المتوقع: {o[5]:,} ج\n"
            f"💰 المبلغ الحولو: {o[8]:,} ج - {match}\n"
            f"🧾 رقم العملية: {o[9] or '-'}\n"
            f"📝 التفاصيل: {o[6]}\n"
            f"⏳ الحالة: {m.get(o[11], o[11])}\n"
            f"🕐 {o[13]}\n"
            f"━━━━━━━━━━━━━━━")

def main_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📄 سيرة ذاتية", callback_data="svc_cv"), InlineKeyboardButton("🎓 بحث جامعي", callback_data="svc_research")],
        [InlineKeyboardButton("📝 كتابة خطاب", callback_data="svc_letter"), InlineKeyboardButton("🎨 تصميم", callback_data="svc_design")],
        [InlineKeyboardButton("🔍 تتبع طلبي", callback_data="track"), InlineKeyboardButton("📋 طلباتي", callback_data="myorders")],
        [InlineKeyboardButton("💬 واتساب العادي 📲", url=WHATSAPP_LINK)],
        [InlineKeyboardButton("💼 واتساب الأعمال", url=WHATSAPP_BUSINESS), InlineKeyboardButton("⭐ قيّمنا", callback_data="rate")],
    ])

def admin_kb(oid):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ قبول", callback_data=f"approve_{oid}"), InlineKeyboardButton("❌ رفض", callback_data=f"reject_{oid}")],
        [InlineKeyboardButton("🗑️ إلغاء الطلب", callback_data=f"cancel_{oid}"), InlineKeyboardButton("⚙️ تم التنفيذ", callback_data=f"done_{oid}")],
        [InlineKeyboardButton("💬 رد على الزبون", callback_data=f"reply_{oid}"), InlineKeyboardButton("📋 تفاصيل", callback_data=f"detail_{oid}")],
    ])

def reject_kb(oid):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📸 صورة غير واضحة", callback_data=f"rejreason_{oid}_صورة الاشعار غير واضحة")],
        [InlineKeyboardButton("💰 المبلغ ناقص", callback_data=f"rejreason_{oid}_المبلغ المرسل ناقص")],
        [InlineKeyboardButton("👤 الاسم ما مطابق", callback_data=f"rejreason_{oid}_الاسم في الاشعار ما مطابق لاسم الطلب")],
        [InlineKeyboardButton("🔁 اشعار مكرر", callback_data=f"rejreason_{oid}_الاشعار ده اترسل قبل كده")],
        [InlineKeyboardButton("✍️ سبب تاني", callback_data=f"reject_custom_{oid}")],
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user; save_user(user)
    text = (f"{SHOP_NAME}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"أهلاً بيك يا {user.first_name} 👋✨\n"
            f"نورت متجرنا، اختار الخدمة الدايرها 👇\n\n"
            f"💳 بنكك: {OUR_ACCOUNT}\n"
            f"👤 الاسم: {OUR_NAME}\n"
            f"💬 واتساب: {WHATSAPP_DISPLAY} (العادي)")
    if update.message:
        await update.message.reply_text(text, reply_markup=main_kb())
    else:
        try: await update.callback_query.edit_message_text(text, reply_markup=main_kb())
        except: await update.callback_query.message.reply_text(text, reply_markup=main_kb())

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ ما عندك صلاحية"); return
    conn = get_conn(); cur = conn.cursor()
    pending = cur.execute("SELECT COUNT(*) FROM orders WHERE status='pending'").fetchone()[0]
    total = cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    done = cur.execute("SELECT COUNT(*) FROM orders WHERE status='done'").fetchone()[0]
    money = cur.execute("SELECT COALESCE(SUM(price),0) FROM orders WHERE status IN ('approved','done')").fetchone()[0]
    conn.close()
    text = (f"👑 لوحة تحكم الأدمن - {SHOP_NAME}\n━━━━━━━━━━━━━━━\n"
            f"📥 معلقة: {pending} | 📋 الكل: {total} | ✅ منفذة: {done}\n💰 الدخل: {money:,} ج\n━━━━━━━━━━━━━━━")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"📥 المعلقة ({pending})", callback_data="admin_pending")],
        [InlineKeyboardButton("📋 كل الطلبات", callback_data="admin_all"), InlineKeyboardButton("📊 احصائيات", callback_data="admin_stats")],
        [InlineKeyboardButton("📢 رسالة جماعية", callback_data="admin_broadcast"), InlineKeyboardButton("👥 الزبائن", callback_data="admin_users")],
        [InlineKeyboardButton("🧪 اختبار الأدمن", callback_data="admin_test")],
        [InlineKeyboardButton("💬 واتساب العادي", url=WHATSAPP_LINK)],
    ])
    await update.message.reply_text(text, reply_markup=kb)

async def choose_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if q.data == "track":
        context.user_data["await_track"] = True
        await q.edit_message_text("اكتب رقم طلبك زي: ORD-1024", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 رجوع", callback_data="home")]])); return
    if q.data == "myorders":
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT id,service,status FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)); rows = cur.fetchall(); conn.close()
        if not rows: await q.edit_message_text("ما عندك طلبات لسه 📭", reply_markup=main_kb()); return
        t = "📋 طلباتك:\n━━━━━━━━━━━━━━━\n"
        for r in rows: t += f"ORD-{r[0]} | {SERVICES.get(r[1],{}).get('name',r[1])} | {r[2]}\n"
        await q.edit_message_text(t, reply_markup=main_kb()); return
    if q.data == "home": await start(update, context); return
    if q.data == "contact":
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("💬 افتح واتساب العادي 📲", url=WHATSAPP_LINK)], [InlineKeyboardButton("🔙 رجوع", callback_data="home")]])
        await q.edit_message_text(f"📞 للتواصل:\nواتساب العادي: {WHATSAPP_DISPLAY}\nدوس الزر واختار واتساب العادي 👇", reply_markup=kb); return
    if q.data == "rate": await q.edit_message_text("⭐ شكراً ليك! قيّمنا من 1 لـ 5", reply_markup=main_kb()); return
    if q.data.startswith("svc_"):
        key = q.data.replace("svc_", ""); context.user_data["service"] = key; context.user_data["step"] = "name"
        s = SERVICES[key]
        await q.edit_message_text(f"{s['name']}\n━━━━━━━━━━━━━━━\n{s['desc']}\n⭐ {s['rate']} | ⏱️ {s['time']}\n💰 السعر: {s['price']:,} ج\n\nالخطوة 1/5 ✍️\nاكتب اسمك الكامل:")
        return

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user; text = (update.message.text or "").strip()
    # ادمن - رد
    if user.id == ADMIN_ID and "reply_to" in context.user_data:
        uid = context.user_data.pop("reply_to")
        await context.bot.send_message(uid, f"💬 رسالة من الادمن - {SHOP_NAME}:\n{text}")
        await update.message.reply_text("✅ تم ارسال ردك"); return
    if user.id == ADMIN_ID and "rejecting" in context.user_data:
        oid = context.user_data.pop("rejecting"); o = get_order(oid)
        if o:
            conn = get_conn(); cur = conn.cursor(); cur.execute("UPDATE orders SET status='rejected', reason=? WHERE id=?", (text, oid)); conn.commit(); conn.close()
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("💬 واتساب العادي", url=WHATSAPP_LINK)]])
            await context.bot.send_message(o[1], f"❌ تم رفض طلبك ORD-{oid}\nالسبب: {text}", reply_markup=kb)
            await update.message.reply_text("✅ تم ارسال سبب الرفض"); return
    if user.id == ADMIN_ID and "broadcast" in context.user_data:
        context.user_data.pop("broadcast")
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT user_id FROM users"); users = cur.fetchall(); conn.close()
        sent = 0
        for (uid,) in users:
            try: await context.bot.send_message(uid, f"📢 اعلان من {SHOP_NAME}:\n{text}"); sent += 1
            except: pass
        await update.message.reply_text(f"✅ تم الارسال لـ {sent} زبون"); return
    if context.user_data.get("await_track"):
        context.user_data.pop("await_track")
        m = re.search(r"(\d+)", text); oid = int(m.group(1)) if m else 0; o = get_order(oid)
        if not o: await update.message.reply_text("الطلب ما موجود ❌", reply_markup=main_kb()); return
        await update.message.reply_text(card_order(o), reply_markup=main_kb()); return
    step = context.user_data.get("step")
    if step == "name":
        context.user_data["fullname"] = text; context.user_data["step"] = "details"
        await update.message.reply_text("الخطوة 2/5 📝\nاكتب تفاصيل طلبك:"); return
    if step == "details":
        context.user_data["details"] = text; context.user_data["step"] = "receipt_name"
        await update.message.reply_text("الخطوة 3/5 💳\nاكتب الاسم المكتوب في الاشعار زي ما هو في بنكك:"); return
    if step == "receipt_name":
        context.user_data["receipt_name"] = text; context.user_data["step"] = "receipt_amount"
        await update.message.reply_text("الخطوة 4/5 💰\nاكتب المبلغ الحولو بالضبط (ارقام بس، مثلا 10000):"); return
    if step == "receipt_amount":
        if not text.replace(",", "").replace(" ", "").isdigit():
            await update.message.reply_text("اكتب المبلغ ارقام بس، مثلا 10000"); return
        amt = int(text.replace(",", "").replace(" ", ""))
        key = context.user_data.get("service"); expected = SERVICES[key]["price"]
        if amt != expected:
            await update.message.reply_text(f"⚠️ المبلغ غلط! المتوقع {expected:,} وانت كتبت {amt:,}\nاكتب المبلغ الصحيح:")
            return
        context.user_data["receipt_amount"] = amt; context.user_data["step"] = "trx"
        await update.message.reply_text("الخطوة 5/5 🧾\nاكتب رقم العملية المكتوب في الاشعار:"); return
    if step == "trx":
        context.user_data["trx_id"] = text; context.user_data["step"] = "photo"
        await update.message.reply_text(f"أخيراً 📸\nحول على بنكك:\n👤 {OUR_NAME}\n💳 {OUR_ACCOUNT}\n\nارسل صورة الاشعار هسي:")
        return
    await update.message.reply_text("اختار من القائمة 👇", reply_markup=main_kb())

async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if context.user_data.get("step") != "photo":
        await update.message.reply_text("اختار خدمة وأكمل الخطوات أولاً 👇", reply_markup=main_kb()); return
    photo_id = update.message.photo[-1].file_id
    # منع تكرار الاشعار
    conn = get_conn(); cur = conn.cursor()
    cur.execute("SELECT id FROM orders WHERE photo_id=?", (photo_id,)); dup = cur.fetchone()
    if dup:
        conn.close()
        await update.message.reply_text(f"🚨 الاشعار ده اترسل قبل كده في الطلب ORD-{dup[0]}\nما ممكن ترسلو تاني.")
        try: await context.bot.send_message(ADMIN_ID, f"🚨 تنبيه: زبون حاول يرسل اشعار مكرر - الطلب القديم ORD-{dup[0]}")
        except: pass
        return
    key = context.user_data["service"]; s = SERVICES[key]
    cur.execute("INSERT INTO orders(user_id,username,fullname,service,price,details,receipt_name,receipt_amount,trx_id,photo_id,status,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (user.id, user.username or "", context.user_data.get("fullname", user.full_name), key, s["price"], context.user_data.get("details", ""), context.user_data.get("receipt_name", ""), context.user_data.get("receipt_amount", 0), context.user_data.get("trx_id", ""), photo_id, "pending", datetime.now().strftime("%Y-%m-%d %H:%M")))
    oid = cur.lastrowid; conn.commit(); conn.close()
    await update.message.reply_text(f"✅ تم استلام طلبك بنجاح\n━━━━━━━━━━━━━━━\n🆔 ORD-{oid}\n📄 {s['name']}\n💰 {s['price']:,} ج ✅ متطابق\n⏳ قيد المراجعة", reply_markup=main_kb())
    # ارسال للادمن - مع حماية من الفشل
    try:
        await context.bot.send_photo(ADMIN_ID, photo_id, caption=card_order(get_order(oid)), reply_markup=admin_kb(oid))
    except Exception as e:
        logger.error(f"Send photo to admin failed: {e}")
        try: await context.bot.send_message(ADMIN_ID, card_order(get_order(oid)), reply_markup=admin_kb(oid))
        except Exception as e2: logger.error(f"Send text to admin failed: {e2}")
    context.user_data.clear()

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer(); data = q.data
    if data == "admin_pending":
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 5"); rows = cur.fetchall(); conn.close()
        if not rows: await q.edit_message_text("مافي طلبات معلقة ✅"); return
        for o in rows: await context.bot.send_message(ADMIN_ID, card_order(o), reply_markup=admin_kb(o[0]))
        return
    if data == "admin_all":
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 5"); rows = cur.fetchall(); conn.close()
        if not rows: await q.edit_message_text("مافي طلبات لسه"); return
        for o in rows: await context.bot.send_message(ADMIN_ID, card_order(o), reply_markup=admin_kb(o[0]))
        return
    if data == "admin_stats":
        conn = get_conn(); cur = conn.cursor(); total = cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0]; done = cur.execute("SELECT COUNT(*) FROM orders WHERE status='done'").fetchone()[0]; rej = cur.execute("SELECT COUNT(*) FROM orders WHERE status='rejected'").fetchone()[0]; conn.close()
        await q.edit_message_text(f"📊 احصائيات {SHOP_NAME}\nكل الطلبات: {total}\n✅ منفذة: {done}\n❌ مرفوضة: {rej}"); return
    if data == "admin_users":
        conn = get_conn(); cur = conn.cursor(); n = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]; conn.close()
        await q.edit_message_text(f"👥 عدد الزبائن: {n}"); return
    if data == "admin_broadcast":
        context.user_data["broadcast"] = True; await q.edit_message_text("📢 اكتب الرسالة الجماعية هسي:"); return
    if data == "admin_test":
        await context.bot.send_message(ADMIN_ID, "🧪 اختبار الأدمن شغال ✅ - الطلبات حتوصلك هنا"); return
    if data.startswith("approve_"):
        oid = int(data.split("_")[1]); o = get_order(oid)
        if not o: return
        conn = get_conn(); cur = conn.cursor(); cur.execute("UPDATE orders SET status='approved' WHERE id=?", (oid,)); conn.commit(); conn.close()
        await q.edit_message_text(f"✅ تم قبول ORD-{oid}")
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("💬 واتساب العادي", url=WHATSAPP_LINK)]])
        await context.bot.send_message(o[1], f"✅ تم قبول طلبك ORD-{oid} ❤️\nحيتم تنفيذه في أقرب زمن.", reply_markup=kb); return
    if data.startswith("reject_") and not data.startswith("reject_custom") and not data.startswith("rejreason_"):
        oid = int(data.split("_")[1]); await q.edit_message_text(f"❌ حترفض ORD-{oid}\nاختار سبب:", reply_markup=reject_kb(oid)); return
    if data.startswith("rejreason_"):
        parts = data.split("_", 2); oid = int(parts[1]); reason = parts[2]; o = get_order(oid)
        conn = get_conn(); cur = conn.cursor(); cur.execute("UPDATE orders SET status='rejected', reason=? WHERE id=?", (reason, oid)); conn.commit(); conn.close()
        await q.edit_message_text(f"❌ تم رفض ORD-{oid}\nالسبب: {reason}")
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("💬 واتساب العادي", url=WHATSAPP_LINK)]])
        await context.bot.send_message(o[1], f"❌ تم رفض طلبك ORD-{oid}\nالسبب: {reason}", reply_markup=kb); return
    if data.startswith("reject_custom_"):
        oid = int(data.split("_")[2]); context.user_data["rejecting"] = oid; await q.edit_message_text(f"✍️ اكتب سبب رفض ORD-{oid}:"); return
    if data.startswith("cancel_"):
        oid = int(data.split("_")[1]); o = get_order(oid)
        conn = get_conn(); cur = conn.cursor(); cur.execute("UPDATE orders SET status='cancelled' WHERE id=?", (oid,)); conn.commit(); conn.close()
        await q.edit_message_text(f"🗑️ تم إلغاء ORD-{oid}")
        await context.bot.send_message(o[1], f"🗑️ تم إلغاء طلبك ORD-{oid}\nلو عندك استفسار راسلنا."); return
    if data.startswith("done_"):
        oid = int(data.split("_")[1]); o = get_order(oid)
        conn = get_conn(); cur = conn.cursor(); cur.execute("UPDATE orders SET status='done' WHERE id=?", (oid,)); conn.commit(); conn.close()
        await q.edit_message_text(f"🎉 تم تنفيذ ORD-{oid}")
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⭐ قيّمنا", callback_data="rate")], [InlineKeyboardButton("💬 واتساب العادي", url=WHATSAPP_LINK)]])
        await context.bot.send_message(o[1], f"🎉 تم تنفيذ طلبك يا {o[3]}!\n🆔 ORD-{oid}\nشكراً لثقتك في {SHOP_NAME} ✅", reply_markup=kb); return
    if data.startswith("reply_"):
        oid = int(data.split("_")[1]); o = get_order(oid); context.user_data["reply_to"] = o[1]; await q.edit_message_text(f"💬 اكتب ردك لزبون ORD-{oid}:"); return
    if data.startswith("detail_"):
        oid = int(data.split("_")[1]); o = get_order(oid); await q.edit_message_text(card_order(o), reply_markup=admin_kb(oid)); return

def main():
    if not TOKEN:
        print("❌ TELEGRAM_TOKEN ناقص"); return
    print(f"✅ TOKEN loaded len={len(TOKEN)} ADMIN_ID={ADMIN_ID}")
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CallbackQueryHandler(choose_service, pattern="^(svc_|track|myorders|home|contact|rate)"))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^(approve_|reject_|rejreason_|reject_custom_|cancel_|done_|reply_|detail_|admin_)"))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    print("🤖 البوت شغال...")
    app.run_polling()

if __name__ == "__main__":
    main()
