# ============================================================
# ✨ KHIDMA | خِدمَة ✨ - النسخة النهائية الشاملة
# قبول / رفض + لوحة ادمن + تتبع + جماليات عالمية + واتساب
# ============================================================
import os, re, sqlite3, logging
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ====== الاعدادات ======
TOKEN = os.getenv("TELEGRAM_TOKEN", "") or os.getenv("TOKEN", "") or os.getenv("BOT_TOKEN", "")
TOKEN = TOKEN.strip().strip('"').strip("'")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
SHOP_NAME = "✨ KHIDMA | خِدمَة ✨"
OUR_NAME = "عبدالله ادم محمد سليمان"
OUR_ACCOUNT = "9879847"
WHATSAPP = "249900623733"
WHATSAPP_DISPLAY = "+249900623733"
WHATSAPP_LINK = "https://wa.me/249900623733"

# ====== الخدمات ======
SERVICES = {
    "cv": {"name": "📄 سيرة ذاتية احترافية", "price": 10000, "desc": "سيرة ذاتية CV احترافية بالعربي والانجليزي"},
    "research": {"name": "🎓 بحث جامعي", "price": 15000, "desc": "بحوث جامعية مرتبة وموثقة"},
    "letter": {"name": "📝 كتابة خطاب", "price": 5000, "desc": "خطاب رسمي احترافي"},
    "design": {"name": "🎨 تصميم", "price": 8000, "desc": "تصميم سوشيال وبوسترات"},
}

# ====== قاعدة البيانات ======
def db():
    conn = sqlite3.connect("orders.db", check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, username TEXT, fullname TEXT,
        service TEXT, price INTEGER, details TEXT,
        status TEXT DEFAULT 'pending', reason TEXT, created TEXT
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY, username TEXT, fullname TEXT, points INTEGER DEFAULT 0
    )""")
    conn.commit()
    return conn

def save_user(user):
    c = db(); c.execute("INSERT OR IGNORE INTO users(user_id,username,fullname) VALUES(?,?,?)",
        (user.id, user.username or "", user.full_name or "")); c.commit(); c.close()

def get_order(oid):
    c = db(); c.execute("SELECT * FROM orders WHERE id=?", (oid,)); r = c.fetchone(); c.close(); return r

def card_order(o):
    status_map = {"pending": "⏳ قيد المراجعة", "approved": "✅ تم القبول - قيد التنفيذ", "done": "🎉 تم التنفيذ", "rejected": "❌ تم الرفض"}
    return (f"━━━━━━━━━━━━━━━\n"
            f"🧾 طلب جديد - ORD-{o[0]}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"👤 الزبون: {o[3]}\n"
            f"🆔 يوزر: @{o[2] or 'بدون'}\n"
            f"📄 الخدمة: {SERVICES.get(o[4], {}).get('name', o[4])}\n"
            f"💰 السعر: {o[5]:,} ج.س\n"
            f"📝 التفاصيل: {o[6]}\n"
            f"⏳ الحالة: {status_map.get(o[7], o[7])}\n"
            f"🕐 الزمن: {o[9]}\n"
            f"━━━━━━━━━━━━━━━")

# ====== لوحات المفاتيح ======
def main_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📄 سيرة ذاتية", callback_data="svc_cv"), InlineKeyboardButton("🎓 بحث جامعي", callback_data="svc_research")],
        [InlineKeyboardButton("📝 كتابة خطاب", callback_data="svc_letter"), InlineKeyboardButton("🎨 تصميم", callback_data="svc_design")],
        [InlineKeyboardButton("🔍 تتبع طلبي", callback_data="track"), InlineKeyboardButton("📋 طلباتي", callback_data="myorders")],
        [InlineKeyboardButton("💬 واتسابنا 📲", url=WHATSAPP_LINK)],
        [InlineKeyboardButton("⭐ قيّمنا", callback_data="rate")],
    ])

def admin_kb(oid):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ قبول الطلب", callback_data=f"approve_{oid}"), InlineKeyboardButton("❌ رفض الطلب", callback_data=f"reject_{oid}")],
        [InlineKeyboardButton("💬 رد على الزبون", callback_data=f"reply_{oid}"), InlineKeyboardButton("⚙️ تم التنفيذ", callback_data=f"done_{oid}")],
        [InlineKeyboardButton("💬 واتساب الزبون", url=WHATSAPP_LINK)],
    ])

def reject_reasons_kb(oid):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📸 صورة غير واضحة", callback_data=f"rejreason_{oid}_صورة الاشعار غير واضحة")],
        [InlineKeyboardButton("💰 المبلغ ناقص", callback_data=f"rejreason_{oid}_المبلغ المرسل ناقص")],
        [InlineKeyboardButton("📝 بيانات ناقصة", callback_data=f"rejreason_{oid}_البيانات ناقصة، أعد ارسالها كاملة")],
        [InlineKeyboardButton("✍️ اكتب سبب تاني", callback_data=f"reject_custom_{oid}")],
    ])

# ====== START ======
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    save_user(user)
    text = (f"━━━━━━━━━━━━━━━\n"
            f"  {SHOP_NAME}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"أهلاً بيك يا {user.first_name} 👋✨\n"
            f"نورت متجرنا، اختار الخدمة الدايرها من تحت 👇\n\n"
            f"💳 الدفع عبر بنكك: {OUR_ACCOUNT}\n"
            f"👤 الاسم: {OUR_NAME}\n"
            f"💬 واتساب: {WHATSAPP_DISPLAY}")
    if update.message:
        await update.message.reply_text(text, reply_markup=main_kb())
    else:
        try: await update.callback_query.edit_message_text(text, reply_markup=main_kb())
        except: await update.callback_query.message.reply_text(text, reply_markup=main_kb())

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ ما عندك صلاحية"); return
    c = db()
    pending = c.execute("SELECT COUNT(*) FROM orders WHERE status='pending'").fetchone()[0]
    total = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    done = c.execute("SELECT COUNT(*) FROM orders WHERE status='done'").fetchone()[0]
    total_money = c.execute("SELECT COALESCE(SUM(price),0) FROM orders WHERE status IN ('approved','done')").fetchone()[0]
    c.close()
    text = (f"━━━━━━━━━━━━━━━\n  👑 لوحة تحكم الأدمن - {SHOP_NAME}\n━━━━━━━━━━━━━━━\n"
            f"📥 طلبات معلقة: {pending}\n📋 كل الطلبات: {total}\n✅ تم تنفيذها: {done}\n💰 اجمالي الدخل: {total_money:,} ج\n━━━━━━━━━━━━━━━")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"📥 الطلبات المعلقة ({pending})", callback_data="admin_pending")],
        [InlineKeyboardButton("📋 كل الطلبات", callback_data="admin_all"), InlineKeyboardButton("📊 احصائيات", callback_data="admin_stats")],
        [InlineKeyboardButton("📢 رسالة جماعية", callback_data="admin_broadcast"), InlineKeyboardButton("👥 الزبائن", callback_data="admin_users")],
        [InlineKeyboardButton("💬 واتساب 📲", url=WHATSAPP_LINK)],
    ])
    await update.message.reply_text(text, reply_markup=kb)

# ====== اختيار خدمة ======
async def choose_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if q.data == "track":
        context.user_data["await_track"] = True
        await q.edit_message_text("اكتب رقم طلبك زي: ORD-1024", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 رجوع", callback_data="home")]]))
        return
    if q.data == "myorders":
        c = db(); rows = c.execute("SELECT id,service,status FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (q.from_user.id,)).fetchall(); c.close()
        if not rows:
            await q.edit_message_text("ما عندك طلبات لسه 📭", reply_markup=main_kb()); return
        t = "📋 طلباتك:\n━━━━━━━━━━━━━━━\n"
        for r in rows: t += f"ORD-{r[0]} | {SERVICES.get(r[1],{}).get('name',r[1])} | {r[2]}\n"
        await q.edit_message_text(t, reply_markup=main_kb()); return
    if q.data == "home":
        await start(update, context); return
    if q.data == "contact":
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("💬 افتح واتسابنا 📲", url=WHATSAPP_LINK)],
            [InlineKeyboardButton("🔙 رجوع", callback_data="home")]
        ])
        await q.edit_message_text(f"📞 للتواصل:\nواتساب: {WHATSAPP_DISPLAY}\nدوس الزر تحت وبيوديك طوالي 👇", reply_markup=kb); return
    if q.data == "rate":
        await q.edit_message_text("⭐ شكراً ليك! قيّمنا من 1 لـ 5", reply_markup=main_kb()); return
    if q.data.startswith("svc_"):
        key = q.data.replace("svc_", "")
        context.user_data["service"] = key
        s = SERVICES[key]
        await q.edit_message_text(f"━━━━━━━━━━━━━━━\n{s['name']}\n━━━━━━━━━━━━━━━\n{s['desc']}\n💰 السعر: {s['price']:,} ج\n\nالخطوة 1/3 ✍️\nاكتب اسمك الكامل:")
        return

# ====== استقبال النصوص ======
async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user; text = update.message.text or ""
    if user.id == ADMIN_ID and "reply_to" in context.user_data:
        uid = context.user_data.pop("reply_to")
        await context.bot.send_message(uid, f"💬 رسالة من الادمن - {SHOP_NAME}:\n{text}")
        await update.message.reply_text("✅ تم ارسال ردك للزبون"); return
    if user.id == ADMIN_ID and "rejecting" in context.user_data:
        oid = context.user_data.pop("rejecting")
        o = get_order(oid)
        if o:
            c = db(); c.execute("UPDATE orders SET status='rejected', reason=? WHERE id=?", (text, oid)); c.commit(); c.close()
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("💬 واتسابنا 📲", url=WHATSAPP_LINK)]])
            await context.bot.send_message(o[1], f"❌ تم رفض طلبك ORD-{oid}\nالسبب: {text}", reply_markup=kb)
            await update.message.reply_text("✅ تم ارسال سبب الرفض للزبون"); return
    if user.id == ADMIN_ID and "broadcast" in context.user_data:
        context.user_data.pop("broadcast")
        c = db(); users = c.execute("SELECT user_id FROM users").fetchall(); c.close()
        sent = 0
        for (uid,) in users:
            try: await context.bot.send_message(uid, f"📢 اعلان من {SHOP_NAME}:\n{text}"); sent += 1
            except: pass
        await update.message.reply_text(f"✅ تم الارسال لـ {sent} زبون"); return
    if context.user_data.get("await_track"):
        context.user_data.pop("await_track")
        m = re.search(r"(\d+)", text); oid = int(m.group(1)) if m else 0
        o = get_order(oid)
        if not o: await update.message.reply_text("الطلب ما موجود ❌", reply_markup=main_kb()); return
        await update.message.reply_text(card_order(o), reply_markup=main_kb()); return
    if "service" in context.user_data and "fullname" not in context.user_data:
        context.user_data["fullname"] = text
        await update.message.reply_text("الخطوة 2/3 📝\nاكتب تفاصيل طلبك (مثلا: تخصصك، لغتك، اي ملاحظات):")
        return
    if "service" in context.user_data and "details" not in context.user_data:
        context.user_data["details"] = text
        await update.message.reply_text(f"الخطوة 3/3 🧾\nحول المبلغ على بنكك:\n👤 {OUR_NAME}\n💳 {OUR_ACCOUNT}\n\nبعدها ارسل صورة الاشعار هنا 📸")
        return
    await update.message.reply_text("اختار من القائمة 👇", reply_markup=main_kb())

async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if "service" not in context.user_data:
        await update.message.reply_text("اختار خدمة أولاً 👇", reply_markup=main_kb()); return
    key = context.user_data["service"]; s = SERVICES[key]
    fullname = context.user_data.get("fullname", user.full_name)
    details = context.user_data.get("details", "")
    c = db()
    cur = c.execute("INSERT INTO orders(user_id,username,fullname,service,price,details,status,created) VALUES(?,?,?,?,?,?,?,?)",
        (user.id, user.username or "", fullname, key, s["price"], details, "pending", datetime.now().strftime("%Y-%m-%d %H:%M")))
    oid = cur.lastrowid; c.commit(); c.close()
    await update.message.reply_text(f"✅ تم استلام طلبك بنجاح\n━━━━━━━━━━━━━━━\n🆔 رقم الطلب: ORD-{oid}\n📄 الخدمة: {s['name']}\n💰 السعر: {s['price']:,} ج\n⏳ الحالة: قيد المراجعة\n━━━━━━━━━━━━━━━", reply_markup=main_kb())
    caption = card_order(get_order(oid))
    try:
        photo_id = update.message.photo[-1].file_id
        await context.bot.send_photo(ADMIN_ID, photo_id, caption=caption, reply_markup=admin_kb(oid))
    except:
        await context.bot.send_message(ADMIN_ID, caption, reply_markup=admin_kb(oid))
    context.user_data.clear()

# ====== ازرار الادمن ======
async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    data = q.data
    if data == "admin_pending":
        c = db(); rows = c.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 5").fetchall(); c.close()
        if not rows: await q.edit_message_text("مافي طلبات معلقة ✅"); return
        for o in rows:
            await context.bot.send_message(ADMIN_ID, card_order(o), reply_markup=admin_kb(o[0]))
        return
    if data == "admin_all":
        c = db(); rows = c.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 5").fetchall(); c.close()
        if not rows: await q.edit_message_text("مافي طلبات لسه"); return
        for o in rows:
            await context.bot.send_message(ADMIN_ID, card_order(o), reply_markup=admin_kb(o[0]))
        return
    if data == "admin_stats":
        c = db(); total = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]; c.close()
        await q.edit_message_text(f"📊 احصائيات {SHOP_NAME}\nكل الطلبات: {total}"); return
    if data == "admin_users":
        c = db(); n = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]; c.close()
        await q.edit_message_text(f"👥 عدد الزبائن: {n}"); return
    if data == "admin_broadcast":
        context.user_data["broadcast"] = True
        await q.edit_message_text("📢 اكتب الرسالة الجماعية هسي:"); return
    if data.startswith("approve_"):
        oid = int(data.split("_")[1]); o = get_order(oid)
        if not o: return
        c = db(); c.execute("UPDATE orders SET status='approved' WHERE id=?", (oid,)); c.commit(); c.close()
        await q.edit_message_text(f"✅ تم قبول الطلب ORD-{oid}")
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("💬 واتسابنا 📲", url=WHATSAPP_LINK)]])
        await context.bot.send_message(o[1], f"✅ تم استلام طلبك بنجاح، وحتتم مراجعته في أقرب زمن، حنرجع ليك أول ما يتم التأكيد.\n🆔 ORD-{oid} ❤️", reply_markup=kb)
        return
    if data.startswith("reject_") and not data.startswith("reject_custom") and not data.startswith("rejreason_"):
        oid = int(data.split("_")[1])
        await q.edit_message_text(f"❌ حترفض الطلب ORD-{oid}\nاختار سبب جاهز:", reply_markup=reject_reasons_kb(oid))
        return
    if data.startswith("rejreason_"):
        parts = data.split("_", 2); oid = int(parts[1]); reason = parts[2]
        o = get_order(oid)
        c = db(); c.execute("UPDATE orders SET status='rejected', reason=? WHERE id=?", (reason, oid)); c.commit(); c.close()
        await q.edit_message_text(f"❌ تم رفض ORD-{oid}\nالسبب: {reason}")
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("💬 واتسابنا 📲", url=WHATSAPP_LINK)]])
        await context.bot.send_message(o[1], f"❌ عذراً، تم رفض طلبك ORD-{oid}\nالسبب: {reason}", reply_markup=kb)
        return
    if data.startswith("reject_custom_"):
        oid = int(data.split("_")[2]); context.user_data["rejecting"] = oid
        await q.edit_message_text(f"✍️ اكتب سبب رفض الطلب ORD-{oid} هسي:")
        return
    if data.startswith("done_"):
        oid = int(data.split("_")[1]); o = get_order(oid)
        c = db(); c.execute("UPDATE orders SET status='done' WHERE id=?", (oid,)); c.commit(); c.close()
        await q.edit_message_text(f"🎉 تم تنفيذ ORD-{oid}")
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("⭐ قيّمنا", callback_data="rate")],
            [InlineKeyboardButton("💬 واتسابنا 📲", url=WHATSAPP_LINK)],
        ])
        await context.bot.send_message(o[1], f"🎉 تم تنفيذ طلبك يا {o[3]}!\n🆔 ORD-{oid}\nشكراً لثقتك في {SHOP_NAME} ✅", reply_markup=kb)
        return
    if data.startswith("reply_"):
        oid = int(data.split("_")[1]); o = get_order(oid)
        context.user_data["reply_to"] = o[1]
        await q.edit_message_text(f"💬 اكتب ردك للزبون بتاع ORD-{oid}:")
        return

def main():
    if not TOKEN:
        print("❌ TELEGRAM_TOKEN ناقص في Render")
        return
    print(f"✅ TOKEN loaded len={len(TOKEN)}")
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CallbackQueryHandler(choose_service, pattern="^(svc_|track|myorders|home|contact|rate)"))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^(approve_|reject_|rejreason_|reject_custom_|done_|reply_|admin_)"))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    print("🤖 البوت شغال...")
    app.run_polling()

if __name__ == "__main__":
    main()
