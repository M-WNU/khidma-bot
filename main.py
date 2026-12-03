# KHIDMA V4 FINAL - مجاني - Web Service - سيرفر وهمي + ازرار ادمن شغالة
import os, sqlite3, logging, re, threading, http.server
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

logging.basicConfig(level=logging.INFO)
TOKEN = (os.getenv("TELEGRAM_TOKEN","") or os.getenv("TOKEN","")).strip().strip('"').strip("'")
ADMIN_ID = int(os.getenv("ADMIN_ID","0") or 0)
SHOP = "KHIDMA | خدمة"
OUR_NAME = "عبدالله ادم محمد سليمان"
OUR_ACCOUNT = "9879847"
WA = "https://api.whatsapp.com/send?phone=249900623733&text=اهلا%20KHIDMA"

# سيرفر وهمي عشان Render المجاني ما يقول No open ports
def keep_alive():
    try:
        port = int(os.getenv("PORT", 10000))
        print(f"السيرفر شغال على البورت {port}")
        http.server.ThreadingHTTPServer(("0.0.0.0", port), http.server.SimpleHTTPRequestHandler).serve_forever()
    except Exception as e:
        print(f"خطأ السيرفر: {e}")
threading.Thread(target=keep_alive, daemon=True).start()

SERVICES = {
 "cv": {"name":"سيرة ذاتية احترافية","price":10000,"q":"مجالك شنو؟ وخبرتك كم سنة؟"},
 "research": {"name":"بحث جامعي","price":15000,"q":"موضوع البحث شنو؟ وكم صفحة؟"},
 "letter": {"name":"كتابة خطاب","price":5000,"q":"الخطاب موجه لمنو؟ والسبب شنو؟"},
 "design": {"name":"تصميم","price":8000,"q":"داير تصميم شنو بالضبط؟ بوستر، لوجو، ولا شنو؟"},
}

def db():
    c = sqlite3.connect("orders.db", check_same_thread=False)
    c.execute("""CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER, username TEXT, fullname TEXT, service TEXT, price INTEGER,
    details TEXT, receipt_name TEXT, trx_id TEXT, photo_id TEXT, status TEXT DEFAULT 'pending', reason TEXT, created TEXT)""")
    c.execute("CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT, fullname TEXT)")
    c.commit(); return c

def get_order(oid):
    c=db(); cur=c.cursor(); cur.execute("SELECT * FROM orders WHERE id=?",(oid,)); r=cur.fetchone(); c.close(); return r

def order_card(o):
    s=SERVICES.get(o[4],{"name":o[4],"price":o[5]})
    st={"pending":"قيد المراجعة","approved":"تم القبول","done":"تم التنفيذ","rejected":"تم الرفض","cancelled":"تم الالغاء"}.get(o[10],o[10])
    return (f"طلب جديد ORD-{o[0]}\n"
            f"----------------\n"
            f"الزبون: {o[3]} (@{o[2] or 'بدون'})\n"
            f"الخدمة: {s['name']} - {o[5]:,} ج\n"
            f"تفاصيل الطلب: {o[6]}\n"
            f"----------------\n"
            f"الاسم في الاشعار: {o[7]}\n"
            f"رقم العملية: {o[8]}\n"
            f"الحالة: {st}\n"
            f"التاريخ: {o[12]}\n"
            f"----------------\n"
            f"قارن المبلغ في الصورة مع {o[5]:,} ج قبل القبول")

def main_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("سيرة ذاتية - 10,000", callback_data="svc_cv"), InlineKeyboardButton("بحث جامعي - 15,000", callback_data="svc_research")],
        [InlineKeyboardButton("خطاب - 5,000", callback_data="svc_letter"), InlineKeyboardButton("تصميم - 8,000", callback_data="svc_design")],
        [InlineKeyboardButton("تتبع طلبي", callback_data="track"), InlineKeyboardButton("طلباتي", callback_data="myorders")],
        [InlineKeyboardButton("واتساب العادي", url=WA)],
    ])

def admin_kb(oid):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("قبول", callback_data=f"approve_{oid}"), InlineKeyboardButton("رفض", callback_data=f"reject_{oid}")],
        [InlineKeyboardButton("تم التنفيذ", callback_data=f"done_{oid}"), InlineKeyboardButton("الغاء الطلب", callback_data=f"cancel_{oid}")],
        [InlineKeyboardButton("رد على الزبون", callback_data=f"reply_{oid}")],
    ])

def reject_kb(oid):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("صورة غير واضحة", callback_data=f"rej_{oid}_صورة الاشعار غير واضحة")],
        [InlineKeyboardButton("المبلغ ناقص / مختلف", callback_data=f"rej_{oid}_المبلغ في الاشعار ما مطابق لسعر الخدمة")],
        [InlineKeyboardButton("الاسم ما مطابق", callback_data=f"rej_{oid}_الاسم في الاشعار ما مطابق")],
        [InlineKeyboardButton("اشعار مكرر", callback_data=f"rej_{oid}_الاشعار مكرر")],
        [InlineKeyboardButton("سبب تاني - اكتب", callback_data=f"reject_custom_{oid}")],
    ])

async def safe_edit(q, text, kb=None):
    try:
        if q.message.photo:
            await q.edit_message_caption(caption=text, reply_markup=kb)
        else:
            await q.edit_message_text(text, reply_markup=kb)
    except:
        try: await q.message.reply_text(text, reply_markup=kb)
        except: pass

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u=update.effective_user; c=db(); cur=c.cursor(); cur.execute("INSERT OR IGNORE INTO users VALUES(?,?,?)",(u.id,u.username or "",u.full_name or "")); c.commit(); c.close()
    txt=f"{SHOP}\nاهلا بيك يا {u.first_name}\nاختار الخدمة:\n\nبنكك: {OUR_ACCOUNT}\nالاسم: {OUR_NAME}"
    if update.message: await update.message.reply_text(txt, reply_markup=main_kb())
    else: await safe_edit(update.callback_query, txt, main_kb())

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id!=ADMIN_ID: await update.message.reply_text("ما عندك صلاحية"); return
    c=db(); cur=c.cursor(); p=cur.execute("SELECT COUNT(*) FROM orders WHERE status='pending'").fetchone()[0]; t=cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0]; c.close()
    kb=InlineKeyboardMarkup([[InlineKeyboardButton(f"المعلقة ({p})",callback_data="admin_pending")],[InlineKeyboardButton("كل الطلبات",callback_data="admin_all")],[InlineKeyboardButton("احصائيات",callback_data="admin_stats")],[InlineKeyboardButton("رسالة جماعية",callback_data="admin_broadcast")],[InlineKeyboardButton("اختبار الادمن",callback_data="admin_test")]])
    await update.message.reply_text(f"لوحة الادمن\nمعلقة: {p} | الكل: {t}", reply_markup=kb)

async def on_cb_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer(); d=q.data
    if d=="home": await start(update, context); return
    if d=="track": context.user_data["await_track"]=True; await safe_edit(q,"اكتب رقم طلبك: ORD-1024", InlineKeyboardMarkup([[InlineKeyboardButton("رجوع",callback_data="home")]])); return
    if d=="myorders":
        c=db(); cur=c.cursor(); cur.execute("SELECT id,service,status FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 5",(q.from_user.id,)); rows=cur.fetchall(); c.close()
        if not rows: await safe_edit(q,"ما عندك طلبات", main_kb()); return
        t="طلباتك:\n"+"\n".join([f"ORD-{r[0]} | {SERVICES.get(r[1],{}).get('name',r[1])} | {r[2]}" for r in rows]); await safe_edit(q,t, main_kb()); return
    if d.startswith("svc_"):
        key=d.replace("svc_",""); context.user_data.clear(); context.user_data["service"]=key; context.user_data["step"]="name"
        s=SERVICES[key]; await safe_edit(q, f"{s['name']} - {s['price']:,} ج\n\nاكتب اسمك الكامل:"); return

async def on_cb_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer(); d=q.data
    if d=="admin_pending":
        c=db(); cur=c.cursor(); cur.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 5"); rows=cur.fetchall(); c.close()
        if not rows: await safe_edit(q,"مافي طلبات معلقة"); return
        for o in rows:
            try: await context.bot.send_photo(ADMIN_ID, o[9], caption=order_card(o), reply_markup=admin_kb(o[0]))
            except: await context.bot.send_message(ADMIN_ID, order_card(o), reply_markup=admin_kb(o[0]))
        return
    if d=="admin_all":
        c=db(); cur=c.cursor(); cur.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 5"); rows=cur.fetchall(); c.close()
        for o in rows:
            try: await context.bot.send_photo(ADMIN_ID, o[9], caption=order_card(o), reply_markup=admin_kb(o[0]))
            except: await context.bot.send_message(ADMIN_ID, order_card(o), reply_markup=admin_kb(o[0]))
        return
    if d=="admin_stats":
        c=db(); cur=c.cursor(); t=cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0]; done=cur.execute("SELECT COUNT(*) FROM orders WHERE status='done'").fetchone()[0]; c.close()
        await safe_edit(q, f"احصائيات\nالكل: {t}\nمنفذة: {done}"); return
    if d=="admin_broadcast": context.user_data["broadcast"]=True; await safe_edit(q,"اكتب الرسالة الجماعية:"); return
    if d=="admin_test": await context.bot.send_message(ADMIN_ID,"اختبار الادمن شغال - الطلبات حتوصلك هنا"); return
    if d.startswith("approve_"):
        oid=int(d.split("_")[1]); o=get_order(oid)
        c=db(); cur=c.cursor(); cur.execute("UPDATE orders SET status='approved' WHERE id=?",(oid,)); c.commit(); c.close()
        await safe_edit(q, f"تم قبول ORD-{oid}\n{order_card(get_order(oid))}", None)
        await context.bot.send_message(o[1], f"تم قبول طلبك ORD-{oid} - حنبدا التنفيذ", reply_markup=main_kb()); return
    if d.startswith("reject_") and not d.startswith("reject_custom"):
        oid=int(d.split("_")[1]); await safe_edit(q, f"اختار سبب رفض ORD-{oid}:", reject_kb(oid)); return
    if d.startswith("rej_"):
        _,oid,reason=d.split("_",2); oid=int(oid); o=get_order(oid)
        c=db(); cur=c.cursor(); cur.execute("UPDATE orders SET status='rejected',reason=? WHERE id=?",(reason,oid)); c.commit(); c.close()
        await safe_edit(q, f"تم رفض ORD-{oid}\nالسبب: {reason}")
        await context.bot.send_message(o[1], f"تم رفض طلبك ORD-{oid}\nالسبب: {reason}\nراسلنا للتوضيح", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("واتساب",url=WA)]])); return
    if d.startswith("reject_custom_"):
        oid=int(d.split("_")[2]); context.user_data["rejecting"]=oid; await safe_edit(q,f"اكتب سبب رفض ORD-{oid}:"); return
    if d.startswith("cancel_"):
        oid=int(d.split("_")[1]); o=get_order(oid)
        c=db(); cur=c.cursor(); cur.execute("UPDATE orders SET status='cancelled' WHERE id=?",(oid,)); c.commit(); c.close()
        await safe_edit(q, f"تم الغاء ORD-{oid}")
        await context.bot.send_message(o[1], f"تم الغاء طلبك ORD-{oid}"); return
    if d.startswith("done_"):
        oid=int(d.split("_")[1]); o=get_order(oid)
        c=db(); cur=c.cursor(); cur.execute("UPDATE orders SET status='done' WHERE id=?",(oid,)); c.commit(); c.close()
        await safe_edit(q, f"تم تنفيذ ORD-{oid}")
        await context.bot.send_message(o[1], f"تم تنفيذ طلبك ORD-{oid} - شكرا ليك", reply_markup=main_kb()); return
    if d.startswith("reply_"):
        oid=int(d.split("_")[1]); o=get_order(oid); context.user_data["reply_to"]=o[1]; await safe_edit(q,f"اكتب ردك لزبون ORD-{oid}:"); return

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u=update.effective_user; txt=(update.message.text or "").strip()
    if u.id==ADMIN_ID and "reply_to" in context.user_data:
        uid=context.user_data.pop("reply_to"); await context.bot.send_message(uid, f"رسالة من الادمن:\n{txt}"); await update.message.reply_text("تم الارسال"); return
    if u.id==ADMIN_ID and "rejecting" in context.user_data:
        oid=context.user_data.pop("rejecting"); o=get_order(oid)
        c=db(); cur=c.cursor(); cur.execute("UPDATE orders SET status='rejected',reason=? WHERE id=?",(txt,oid)); c.commit(); c.close()
        await context.bot.send_message(o[1], f"تم رفض طلبك ORD-{oid}\nالسبب: {txt}"); await update.message.reply_text("تم الرفض"); return
    if u.id==ADMIN_ID and "broadcast" in context.user_data:
        context.user_data.pop("broadcast")
        c=db(); cur=c.cursor(); cur.execute("SELECT user_id FROM users"); users=cur.fetchall(); c.close()
        for (uid,) in users:
            try: await context.bot.send_message(uid, f"اعلان من {SHOP}:\n{txt}")
            except: pass
        await update.message.reply_text("تم ارسال الرسالة الجماعية"); return
    if context.user_data.get("await_track"):
        context.user_data.pop("await_track"); m=re.search(r"(\d+)",txt); o=get_order(int(m.group(1))) if m else None
        if not o: await update.message.reply_text("الطلب ما موجود", reply_markup=main_kb()); return
        await update.message.reply_text(order_card(o), reply_markup=main_kb()); return
    step=context.user_data.get("step")
    if step=="name": context.user_data["fullname"]=txt; context.user_data["step"]="details"; await update.message.reply_text(SERVICES[context.user_data["service"]]["q"]); return
    if step=="details": context.user_data["details"]=txt; context.user_data["step"]="photo"; await update.message.reply_text(f"حول على بنكك:\nالاسم: {OUR_NAME}\nالحساب: {OUR_ACCOUNT}\nالسعر: {SERVICES[context.user_data['service']]['price']:,} ج\n\nارسل صورة الاشعار هسي:"); return
    if step=="trx": context.user_data["trx_id"]=txt; context.user_data["step"]="receipt_name"; await update.message.reply_text("اكتب الاسم المكتوب في الاشعار:"); return
    if step=="receipt_name":
        context.user_data["receipt_name"]=txt
        c=db(); cur=c.cursor()
        cur.execute("SELECT id FROM orders WHERE trx_id=? AND trx_id!=''",(context.user_data["trx_id"],)); dup_trx=cur.fetchone()
        if dup_trx: c.close(); await update.message.reply_text(f"رقم العملية ده اتستخدم قبل كده في ORD-{dup_trx[0]}"); return
        cur.execute("INSERT INTO orders(user_id,username,fullname,service,price,details,receipt_name,trx_id,photo_id,status,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (u.id,u.username or "",context.user_data["fullname"],context.user_data["service"],SERVICES[context.user_data["service"]]["price"],context.user_data["details"],context.user_data["receipt_name"],context.user_data["trx_id"],context.user_data["photo_id"],"pending",datetime.now().strftime("%Y-%m-%d %H:%M")))
        oid=cur.lastrowid; c.commit(); c.close(); context.user_data.clear()
        await update.message.reply_text(f"تم استلام طلبك ORD-{oid}\nقيد المراجعة - حنرد عليك قريب", reply_markup=main_kb())
        o=get_order(oid)
        try: await context.bot.send_photo(ADMIN_ID, o[9], caption=order_card(o), reply_markup=admin_kb(oid))
        except Exception as e: await context.bot.send_message(ADMIN_ID, order_card(o), reply_markup=admin_kb(oid))
        return
    await update.message.reply_text("اختار من القائمة", reply_markup=main_kb())

async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("step")!="photo": await update.message.reply_text("اختار خدمة اول", reply_markup=main_kb()); return
    pid=update.message.photo[-1].file_id
    c=db(); cur=c.cursor(); cur.execute("SELECT id FROM orders WHERE photo_id=?",(pid,)); dup=cur.fetchone(); c.close()
    if dup: await update.message.reply_text(f"الاشعار ده اترسل قبل كده في ORD-{dup[0]} - ما ممكن يتكرر"); return
    context.user_data["photo_id"]=pid; context.user_data["step"]="trx"
    await update.message.reply_text("اكتب رقم العملية المكتوب في الاشعار:")

def main():
    if not TOKEN:
        print("TOKEN ناقص")
        return
    from telegram.ext import Application
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CallbackQueryHandler(on_cb_user, pattern="^(svc_|track|myorders|home)"))
    app.add_handler(CallbackQueryHandler(on_cb_admin, pattern="^(approve_|reject_|rej_|reject_custom_|cancel_|done_|reply_|admin_)"))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    print("البوت شغال V4 FINAL")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
