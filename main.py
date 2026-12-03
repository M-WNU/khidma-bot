# -*- coding: utf-8 -*-
"""
KHIDMA | خدمة  —  V5 (اعادة بناء كاملة)
تشغيل:
    pip install "python-telegram-bot>=20.7"
    export TELEGRAM_TOKEN="..."   ADMIN_ID="123456789"
    python khidma_bot.py
"""
import os
import re
import html
import asyncio
import sqlite3
import logging
from contextlib import contextmanager
from datetime import datetime

from telegram import (
    Update, BotCommand,
    InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    ApplicationBuilder, ApplicationHandlerStop, CallbackQueryHandler,
    CommandHandler, ContextTypes, Defaults, MessageHandler, TypeHandler, filters,
)

logging.basicConfig(format="%(asctime)s | %(levelname)s | %(message)s", level=logging.INFO)
log = logging.getLogger("khidma")

# ════════════════════════ الاعدادات ════════════════════════
TOKEN = (os.getenv("TELEGRAM_TOKEN", "") or os.getenv("TOKEN", "")).strip().strip('"').strip("'")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
DB_PATH = os.getenv("DB_PATH", "orders.db")

SHOP = "KHIDMA | خدمة"
BANK_NAME = os.getenv("BANK_NAME", "بنكك (Bankak)")
OUR_NAME = os.getenv("OUR_NAME", "عبدالله ادم محمد سليمان")
OUR_ACCOUNT = os.getenv("OUR_ACCOUNT", "9879847")
WA = os.getenv("WA_LINK", "https://api.whatsapp.com/send?phone=249900623733&text=اهلا%20KHIDMA")

MAX_PENDING = 3          # اقصى عدد طلبات معلقة للزبون الواحد
LINE = "━━━━━━━━━━━━━━"

# ════════════════════════ المنتجات ════════════════════════
CATS = {
    "acad":   ("✍️", "الكتابة والاكاديمي"),
    "design": ("🎨", "التصميم"),
    "tech":   ("💻", "البرمجة والتقنية"),
    "mkt":    ("📣", "التسويق والمحتوى"),
    "trans":  ("🌐", "الترجمة"),
}

PRODUCTS = {}


def _p(pid, cat, emoji, name, price, days, rev, desc, inc, q):
    PRODUCTS[pid] = dict(id=pid, cat=cat, emoji=emoji, name=name, price=price,
                         days=days, rev=rev, desc=desc, inc=inc, q=q)


# ---- الكتابة والاكاديمي ----
_p("cv", "acad", "📄", "سيرة ذاتية احترافية", 10000, "1 - 2 يوم", "تعديلين مجانا",
   "سيرة ذاتية عصرية تبرز خبراتك وتزيد فرصك في القبول.",
   ["تصميم عصري متوافق مع انظمة ATS", "عربي او انجليزي (او الاتنين)", "تسليم PDF + Word",
    "صياغة احترافية للخبرات والمهارات"],
   "مجالك شنو؟ وخبرتك كم سنة؟ (اكتب اهم خبراتك ومؤهلاتك)")
_p("letter", "acad", "✉️", "كتابة خطاب رسمي", 5000, "نفس اليوم", "تعديل واحد مجاني",
   "خطابات رسمية بصياغة قوية: تقديم وظيفة، شكوى، طلب، استقالة، توصية.",
   ["صياغة رسمية سليمة", "جاهز للطباعة", "تسليم PDF + Word"],
   "الخطاب موجه لمنو؟ والسبب شنو؟ (اكتب التفاصيل)")
_p("research", "acad", "🎓", "بحث جامعي كامل", 15000, "3 - 5 ايام", "تعديلين مجانا",
   "بحث متكامل بمنهجية علمية وتنسيق جامعي جاهز للتسليم.",
   ["مقدمة ومنهجية وخاتمة", "مراجع بتوثيق APA", "تنسيق حسب شروط جامعتك", "غلاف وفهرس تلقائي",
    "تسليم Word + PDF"],
   "موضوع البحث شنو؟ وكم صفحة؟ والجامعة/التخصص؟")
_p("summary", "acad", "📚", "تلخيص كتب ومحاضرات", 6000, "1 - 2 يوم", "تعديل واحد مجاني",
   "نلخص ليك المحتوى الطويل في نقاط واضحة تسهل المذاكرة.",
   ["ملخص منظم بعناوين ونقاط", "ابراز اهم المفاهيم", "تسليم PDF"],
   "شنو المادة المراد تلخيصها؟ وكم عدد الصفحات؟")
_p("proof", "acad", "🔎", "تدقيق لغوي وتحرير", 4000, "نفس اليوم", "تعديل واحد مجاني",
   "مراجعة املائية ونحوية واسلوبية لنصوصك قبل التسليم.",
   ["تصحيح الاخطاء الاملائية والنحوية", "تحسين الاسلوب والصياغة", "ملف بالتعديلات الظاهرة"],
   "كم عدد صفحات او كلمات النص؟ وما نوعه (بحث، مقال، كتاب)؟")

# ---- التصميم ----
_p("logo", "design", "🏷", "تصميم شعار (لوجو)", 12000, "2 - 3 ايام", "3 تعديلات",
   "شعار مميز يعبر عن هويتك ويثبت في ذاكرة الزبون.",
   ["3 مقترحات اولية", "ملفات PNG + SVG شفافة", "نسخة للخلفية الفاتحة والداكنة"],
   "اسم المشروع؟ نشاطه؟ والالوان او الستايل المفضل؟")
_p("poster", "design", "🖼", "بوستر / اعلان", 8000, "1 - 2 يوم", "تعديلين مجانا",
   "تصميم بوستر جذاب لمناسبة او منتج او حملة.",
   ["مقاسات جاهزة للطباعة والنشر", "تصميم حسب هويتك", "تسليم PNG + PDF"],
   "داير بوستر لشنو؟ اكتب النص المطلوب والمقاس والالوان.")
_p("social", "design", "📱", "باقة سوشيال ميديا (10 تصاميم)", 20000, "3 - 4 ايام", "تعديلين مجانا",
   "10 تصاميم موحدة لحساباتك على انستغرام وفيسبوك وتيك توك.",
   ["10 بوستات بهوية موحدة", "مقاسات مناسبة لكل منصة", "ملفات مفتوحة للتعديل عند الطلب"],
   "نشاط حسابك شنو؟ واكتب الالوان والستايل واي نصوص مطلوبة.")
_p("card", "design", "🪪", "كرت شخصي (Business Card)", 6000, "1 - 2 يوم", "تعديلين مجانا",
   "كرت اعمال انيق بوجهين جاهز للطباعة.",
   ["وجهين (امامي وخلفي)", "جاهز للطباعة بدقة عالية", "QR Code اختياري"],
   "اكتب الاسم والمسمى الوظيفي وارقام التواصل والشعار ان وجد.")
_p("slides", "design", "📊", "عرض تقديمي (PowerPoint)", 12000, "2 - 3 ايام", "تعديلين مجانا",
   "شرائح احترافية للمناقشات والمشاريع والعروض.",
   ["حتى 15 شريحة", "تصميم موحد وانيق", "تسليم PPTX + PDF"],
   "موضوع العرض؟ وكم شريحة؟ والمحتوى جاهز ولا نكتبو؟")

# ---- البرمجة والتقنية ----
_p("tgbot", "tech", "🤖", "بوت تيليجرام مخصص", 60000, "4 - 7 ايام", "تعديلين بعد التسليم",
   "بوت مبني حسب فكرتك: طلبات، متجر، دعم، اشتراكات وغيرها.",
   ["لوحة ادمن بازرار", "قاعدة بيانات", "شرح تشغيل ورفع على استضافة", "دعم فني اسبوع"],
   "اشرح فكرة البوت وشنو الميزات المطلوبة بالتفصيل.")
_p("landing", "tech", "🚀", "صفحة هبوط (Landing Page)", 45000, "3 - 5 ايام", "تعديلين مجانا",
   "صفحة واحدة قوية لتسويق منتجك او خدمتك.",
   ["متجاوبة مع الجوال", "ازرار واتساب وتواصل", "سرعة تحميل عالية", "ملفات كاملة للاستضافة"],
   "شنو المنتج او الخدمة؟ ولو عندك مرجع او موقع شبه المطلوب ارسل رابطو.")
_p("website", "tech", "🌍", "موقع تعريفي كامل", 120000, "7 - 14 يوم", "3 تعديلات",
   "موقع متكامل لشركتك او مشروعك بعدة صفحات.",
   ["حتى 6 صفحات", "تصميم متجاوب", "نموذج تواصل", "تهيئة SEO اساسية"],
   "اكتب نوع المشروع والصفحات المطلوبة والالوان والمحتوى المتوفر.")
_p("excel", "tech", "📈", "جداول اكسل ذكية", 10000, "1 - 3 ايام", "تعديل واحد مجاني",
   "جداول بمعادلات ولوحات متابعة للمخزون والحسابات والرواتب.",
   ["معادلات تلقائية", "تنسيق احترافي", "رسوم بيانية", "شرح استخدام مختصر"],
   "شنو الجدول المطلوب؟ وشنو البيانات والعمليات الحسابية؟")
_p("script", "tech", "🐍", "سكربت بايثون / اتمتة", 25000, "2 - 4 ايام", "تعديلين مجانا",
   "اتمتة مهامك المتكررة: ملفات، تقارير، بيانات، ويب.",
   ["كود نظيف ومشروح", "تعليمات التشغيل", "اختبار قبل التسليم"],
   "اشرح المهمة المراد اتمتتها وشنو المدخلات والمخرجات.")

# ---- التسويق والمحتوى ----
_p("plan", "mkt", "🗓", "خطة محتوى شهرية", 15000, "2 - 3 ايام", "تعديل واحد مجاني",
   "جدول منشورات كامل لشهر مع افكار وعناوين وتوقيت النشر.",
   ["30 يوم محتوى", "افكار وعناوين وهاشتاقات", "جدول نشر منظم"],
   "نشاطك شنو؟ ولاي منصات؟ ومين جمهورك المستهدف؟")
_p("adcopy", "mkt", "📢", "كتابة اعلانات (5 نصوص)", 7000, "1 - 2 يوم", "تعديل واحد مجاني",
   "نصوص اعلانية مقنعة ترفع التفاعل والمبيعات.",
   ["5 نصوص بصيغ مختلفة", "عناوين جذابة + دعوة لاتخاذ اجراء", "مناسبة للمنصات الاعلانية"],
   "شنو المنتج؟ وشنو اهم مميزاتو؟ ولمين موجه؟")
_p("desc", "mkt", "🛒", "وصف منتجات المتجر (10 منتجات)", 8000, "1 - 2 يوم", "تعديل واحد مجاني",
   "اوصاف تسويقية تعرض منتجاتك بشكل يشجع على الشراء.",
   ["وصف مميز لكل منتج", "كلمات مفتاحية", "اسلوب موحد"],
   "اكتب اسماء المنتجات وصفاتها الاساسية.")
_p("brand", "mkt", "💎", "هوية تجارية متكاملة", 50000, "5 - 7 ايام", "3 تعديلات",
   "هوية كاملة: شعار، الوان، خطوط، ودليل استخدام.",
   ["شعار + نسخ فرعية", "لوحة الوان وخطوط", "تصميمات اساسية (كرت، ترويسة)", "دليل الهوية PDF"],
   "اسم المشروع ونشاطه والجمهور والانطباع المطلوب (فخم، شبابي ...)؟")

# ---- الترجمة ----
_p("trdoc", "trans", "📝", "ترجمة مستندات (عربي ↔ انجليزي)", 8000, "1 - 3 ايام", "تعديل واحد مجاني",
   "ترجمة دقيقة وسليمة لمستنداتك ومقالاتك.",
   ["حتى 5 صفحات", "مراجعة لغوية", "تسليم Word"],
   "اللغة من وإلى؟ وكم عدد الصفحات؟ ونوع المستند؟")
_p("trsub", "trans", "🎬", "ترجمة وتفريغ فيديو / صوت", 10000, "2 - 3 ايام", "تعديل واحد مجاني",
   "تفريغ نصي وترجمة وملف ترجمة SRT للفيديو.",
   ["تفريغ النص كامل", "ترجمة مع توقيت", "ملف SRT جاهز"],
   "كم مدة الفيديو؟ وشنو لغتو ولغة الترجمة؟")
_p("trcert", "trans", "🏛", "ترجمة شهادات ووثائق رسمية", 5000, "نفس اليوم", "تعديل واحد مجاني",
   "ترجمة شهادات ووثائق بصيغة رسمية مرتبة.",
   ["شهادة او وثيقة واحدة", "تنسيق مطابق للاصل", "تسليم PDF"],
   "شنو نوع الوثيقة؟ واللغة من وإلى؟")

# ════════════════════════ الحالات ════════════════════════
STATUS = {
    "pending":   ("⏳", "قيد المراجعة"),
    "approved":  ("✅", "تم القبول - جاري التنفيذ"),
    "done":      ("🎉", "تم التنفيذ"),
    "rejected":  ("❌", "مرفوض"),
    "cancelled": ("🚫", "ملغي"),
}
PROGRESS = {
    "pending":  "🟢 استلام ➜ 🟡 مراجعة ➜ ⚪ تنفيذ ➜ ⚪ تسليم",
    "approved": "🟢 استلام ➜ 🟢 مراجعة ➜ 🟡 تنفيذ ➜ ⚪ تسليم",
    "done":     "🟢 استلام ➜ 🟢 مراجعة ➜ 🟢 تنفيذ ➜ 🟢 تسليم",
}
REJECT_REASONS = {
    "blur": "صورة الاشعار غير واضحة",
    "amt":  "المبلغ في الاشعار غير مطابق لسعر الخدمة",
    "name": "الاسم في الاشعار غير مطابق",
    "dup":  "الاشعار مكرر او مستخدم سابقا",
}


# ════════════════════════ قاعدة البيانات ════════════════════════
@contextmanager
def db():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _add_col(c, table, col, typ):
    cols = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
    if col not in cols:
        c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")


def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT, fullname TEXT,
            service TEXT, price INTEGER, details TEXT, receipt_name TEXT, trx_id TEXT,
            photo_id TEXT, status TEXT DEFAULT 'pending', reason TEXT, created TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY, username TEXT, fullname TEXT)""")
        # ترقية قواعد البيانات القديمة
        for col, typ in (("photo_uid", "TEXT"), ("phone", "TEXT"), ("rating", "INTEGER"), ("updated", "TEXT")):
            _add_col(c, "orders", col, typ)
        _add_col(c, "users", "banned", "INTEGER DEFAULT 0")
        _add_col(c, "users", "joined", "TEXT")


def get_order(oid):
    with db() as c:
        return c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()


def set_status(oid, status, reason=None):
    with db() as c:
        c.execute("UPDATE orders SET status=?, reason=?, updated=? WHERE id=?",
                  (status, reason, now(), oid))


def upsert_user(u):
    with db() as c:
        c.execute("INSERT OR IGNORE INTO users(user_id,username,fullname,joined) VALUES(?,?,?,?)",
                  (u.id, u.username or "", u.full_name or "", now()))
        c.execute("UPDATE users SET username=?, fullname=? WHERE user_id=?",
                  (u.username or "", u.full_name or "", u.id))


# ════════════════════════ ادوات مساعدة ════════════════════════
def e(x):
    return html.escape(str(x if x is not None else ""), quote=False)


def money(n):
    return f"{int(n or 0):,} ج"


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def is_admin(uid):
    return bool(ADMIN_ID) and uid == ADMIN_ID


def pname(key):
    p = PRODUCTS.get(key)
    return f"{p['emoji']} {p['name']}" if p else str(key)


def cat_products(cid):
    return [p for p in PRODUCTS.values() if p["cat"] == cid]


def st(status):
    return STATUS.get(status, ("•", str(status)))


def clip(s, n):
    s = str(s or "")
    return s if len(s) <= n else s[: n - 1] + "…"


async def safe_edit(q, text, kb=None):
    """تعديل الرسالة سواء كانت نص او صورة، مع حماية من الاخطاء."""
    try:
        if q.message.photo:
            await q.edit_message_caption(caption=text, reply_markup=kb)
        else:
            await q.edit_message_text(text, reply_markup=kb)
    except BadRequest as ex:
        if "not modified" in str(ex).lower():
            return
        try:
            await q.message.reply_text(text, reply_markup=kb)
        except TelegramError:
            pass
    except TelegramError:
        pass


async def show(update, text, kb=None):
    if update.callback_query:
        await safe_edit(update.callback_query, text, kb)
    else:
        await update.effective_message.reply_text(text, reply_markup=kb)


async def notify(bot, chat_id, text, kb=None):
    try:
        await bot.send_message(chat_id, text, reply_markup=kb)
        return True
    except TelegramError as ex:
        log.warning("notify failed %s: %s", chat_id, ex)
        return False


# ════════════════════════ لوحات الازرار ════════════════════════
def home_btn():
    return Btn("🏠 القائمة الرئيسية", callback_data="home")


def main_kb():
    cats = list(CATS.items())
    rows, row = [], []
    for cid, (em, name) in cats:
        row.append(Btn(f"{em} {name}", callback_data=f"cat:{cid}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows += [
        [Btn("🔎 تتبع طلبي", callback_data="track"), Btn("📦 طلباتي", callback_data="my")],
        [Btn("💳 طريقة الدفع", callback_data="pay"), Btn("❓ كيف اطلب", callback_data="help")],
        [Btn("💬 تواصل معنا", callback_data="contact"), Btn("📲 واتساب", url=WA)],
    ]
    return Kb(rows)


def cat_kb(cid):
    rows = [[Btn(f"{p['emoji']} {p['name']} • {p['price']:,} ج", callback_data=f"prod:{p['id']}")]
            for p in cat_products(cid)]
    rows.append([home_btn()])
    return Kb(rows)


def prod_kb(pid):
    p = PRODUCTS[pid]
    return Kb([
        [Btn("🛒 اطلب الان", callback_data=f"buy:{pid}")],
        [Btn("🔙 رجوع للقسم", callback_data=f"cat:{p['cat']}"), home_btn()],
    ])


def abort_kb():
    return Kb([[Btn("❌ الغاء الطلب", callback_data="abort")]])


def back_home_kb():
    return Kb([[home_btn()]])


def admin_kb(o):
    oid, s = o["id"], o["status"]
    rows = []
    if s == "pending":
        rows.append([Btn("✅ قبول", callback_data=f"a:ok:{oid}"), Btn("❌ رفض", callback_data=f"a:rej:{oid}")])
    if s == "approved":
        rows.append([Btn("🎉 تم التنفيذ", callback_data=f"a:done:{oid}")])
    row = [Btn("💬 رد على الزبون", callback_data=f"a:ru:{o['user_id']}")]
    if s in ("pending", "approved"):
        row.append(Btn("🚫 الغاء", callback_data=f"a:cx:{oid}"))
    rows.append(row)
    rows.append([Btn("🛠 لوحة الادمن", callback_data="adm")])
    return Kb(rows)


def reject_kb(oid):
    rows = [[Btn(txt, callback_data=f"a:rr:{oid}:{code}")] for code, txt in REJECT_REASONS.items()]
    rows.append([Btn("✍️ سبب اخر - اكتبه", callback_data=f"a:rc:{oid}")])
    rows.append([Btn("🔙 رجوع", callback_data=f"a:bk:{oid}")])
    return Kb(rows)


def admin_home_kb(pending):
    return Kb([
        [Btn(f"⏳ الطلبات المعلقة ({pending})", callback_data="adm:pend")],
        [Btn("📋 اخر الطلبات", callback_data="adm:all"), Btn("🔍 بحث برقم الطلب", callback_data="adm:find")],
        [Btn("📊 الاحصائيات", callback_data="adm:stats"), Btn("📢 رسالة جماعية", callback_data="adm:bc")],
        [Btn("🚷 حظر مستخدم", callback_data="adm:ban"), Btn("✅ فك حظر", callback_data="adm:unban")],
    ])


# ════════════════════════ النصوص والبطاقات ════════════════════════
def welcome_text(name):
    return (
        f"✨ <b>اهلا بيك في {SHOP}</b> ✨\n{LINE}\n"
        f"يا <b>{e(name)}</b> 👋 منصتك للخدمات الرقمية والاكاديمية.\n\n"
        f"🛍 <b>{len(PRODUCTS)}</b> خدمة في <b>{len(CATS)}</b> اقسام\n"
        f"⚡ تنفيذ سريع وجودة عالية\n"
        f"🔒 دفع امن عبر {e(BANK_NAME)}\n"
        f"🔁 تعديلات مجانية على كل خدمة\n{LINE}\n"
        f"👇 <b>اختار القسم اللي يهمك:</b>"
    )


def product_text(p):
    inc = "\n".join(f"  ▫️ {e(i)}" for i in p["inc"])
    return (
        f"{p['emoji']} <b>{e(p['name'])}</b>\n{LINE}\n"
        f"💰 <b>السعر:</b> {money(p['price'])}\n"
        f"⏱ <b>مدة التنفيذ:</b> {e(p['days'])}\n"
        f"🔁 <b>التعديلات:</b> {e(p['rev'])}\n{LINE}\n"
        f"📝 <b>الوصف:</b>\n{e(p['desc'])}\n\n"
        f"✨ <b>المواصفات:</b>\n{inc}\n{LINE}\n"
        f"اضغط <b>اطلب الان</b> للبدء 👇"
    )


def pay_text(price=None):
    amount = f"💰 المبلغ المطلوب: <b>{money(price)}</b>\n" if price else ""
    return (
        f"💳 <b>معلومات الدفع</b>\n{LINE}\n"
        f"🏦 البنك: <b>{e(BANK_NAME)}</b>\n"
        f"👤 الاسم: <b>{e(OUR_NAME)}</b>\n"
        f"🔢 رقم الحساب: <code>{e(OUR_ACCOUNT)}</code>\n"
        f"{amount}{LINE}\n"
        f"⚠️ حول المبلغ كامل، ثم ارسل صورة الاشعار."
    )


HELP_TEXT = (
    f"❓ <b>كيف اطلب؟</b>\n{LINE}\n"
    "1️⃣ اختار القسم ثم الخدمة وشوف المواصفات\n"
    "2️⃣ اضغط <b>اطلب الان</b> وجاوب على الاسئلة\n"
    "3️⃣ حول المبلغ على حسابنا\n"
    "4️⃣ ارسل صورة الاشعار ورقم العملية\n"
    "5️⃣ نراجع الدفع ونبدأ التنفيذ ونبلغك هنا\n"
    "6️⃣ نسلمك الشغل وتقيمنا ⭐\n\n"
    f"{LINE}\n"
    "📌 <b>اسئلة شائعة</b>\n"
    "• <b>متين يبدأ التنفيذ؟</b> بعد قبول الاشعار.\n"
    "• <b>لو الاشعار مرفوض؟</b> نوضح السبب وتقدر تطلب من جديد.\n"
    "• <b>ممكن الغي؟</b> نعم من «طلباتي» طالما الطلب قيد المراجعة.\n"
    "• <b>الاوامر:</b> /start /menu /orders /help /cancel"
)


def order_card(o):
    """بطاقة الادمن."""
    em, lab = st(o["status"])
    t = (
        f"🧾 <b>طلب ORD-{o['id']}</b>\n{LINE}\n"
        f"👤 {e(o['fullname'])} (@{e(o['username'] or 'بدون')})\n"
        f"🆔 <code>{o['user_id']}</code>\n"
        f"📞 {e(o['phone'] or '—')}\n{LINE}\n"
        f"🛍 {e(pname(o['service']))}\n"
        f"💰 {money(o['price'])}\n"
        f"📝 {e(clip(o['details'], 250))}\n{LINE}\n"
        f"💳 الاسم في الاشعار: {e(clip(o['receipt_name'], 50))}\n"
        f"🔢 رقم العملية: <code>{e(clip(o['trx_id'], 40))}</code>\n"
        f"📌 الحالة: {em} <b>{lab}</b>\n"
    )
    if o["reason"]:
        t += f"⚠️ السبب: {e(clip(o['reason'], 120))}\n"
    t += f"🕒 {e(o['created'])}\n{LINE}\n⚖️ قارن المبلغ في الصورة مع <b>{money(o['price'])}</b>"
    return t


def user_card(o):
    em, lab = st(o["status"])
    p = PRODUCTS.get(o["service"])
    t = (
        f"🧾 <b>طلب ORD-{o['id']}</b>\n{LINE}\n"
        f"🛍 {e(pname(o['service']))}\n"
        f"💰 {money(o['price'])}\n"
        f"📌 الحالة: {em} <b>{lab}</b>\n"
        f"🕒 {e(o['created'])}\n"
    )
    if p and o["status"] in ("pending", "approved"):
        t += f"⏱ المدة المتوقعة: {e(p['days'])}\n"
    if o["status"] == "rejected" and o["reason"]:
        t += f"⚠️ السبب: {e(o['reason'])}\n"
    if o["status"] in PROGRESS:
        t += f"{LINE}\n{PROGRESS[o['status']]}"
    if o["rating"]:
        t += f"\n⭐ تقييمك: {'⭐' * int(o['rating'])}"
    return t


async def send_order(bot, chat_id, o):
    kb = admin_kb(o)
    try:
        if o["photo_id"]:
            await bot.send_photo(chat_id, o["photo_id"], caption=order_card(o), reply_markup=kb)
            return
    except TelegramError as ex:
        log.warning("send_photo failed: %s", ex)
    try:
        await bot.send_message(chat_id, order_card(o), reply_markup=kb)
    except TelegramError as ex:
        log.error("send_order failed: %s", ex)


# ════════════════════════ الاوامر ════════════════════════
async def guard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """حظر المستخدمين المحظورين من كل التفاعلات."""
    u = update.effective_user
    if not u or is_admin(u.id):
        return
    with db() as c:
        r = c.execute("SELECT banned FROM users WHERE user_id=?", (u.id,)).fetchone()
    if r and r["banned"]:
        raise ApplicationHandlerStop


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    upsert_user(u)
    context.user_data.clear()
    await show(update, welcome_text(u.first_name or "صديقنا"), main_kb())


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("🚫 تم الالغاء.", reply_markup=main_kb())


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_TEXT, reply_markup=back_home_kb())


async def my_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    with db() as c:
        rows = c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall()
    if not rows:
        await show(update, "📭 ما عندك طلبات لسه.\nابدا اول طلب ليك الان 👇", main_kb())
        return
    kb = [[Btn(f"ORD-{r['id']} • {st(r['status'])[0]} {pname(r['service'])}", callback_data=f"ord:{r['id']}")]
          for r in rows]
    kb.append([home_btn()])
    await show(update, f"📦 <b>طلباتك (اخر {len(rows)})</b>\nاختار طلب لعرض تفاصيله:", Kb(kb))


async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ ما عندك صلاحية.")
        return
    context.user_data.pop("astate", None)
    await show_dashboard(update)


async def show_dashboard(update):
    with db() as c:
        p = c.execute("SELECT COUNT(*) FROM orders WHERE status='pending'").fetchone()[0]
        t = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        n = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    await show(update, f"🛠 <b>لوحة الادمن</b>\n{LINE}\n⏳ معلقة: <b>{p}</b>\n📦 كل الطلبات: <b>{t}</b>\n👥 الزبائن: <b>{n}</b>",
               admin_home_kb(p))


# ════════════════════════ ازرار الزبون ════════════════════════
async def start_order(update, context, pid):
    u = update.effective_user
    with db() as c:
        n = c.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND status='pending'", (u.id,)).fetchone()[0]
    if n >= MAX_PENDING:
        await show(update, f"⚠️ عندك {n} طلبات قيد المراجعة.\nانتظر الرد عليها قبل ما تطلب جديد.",
                   Kb([[Btn("📦 طلباتي", callback_data="my")], [home_btn()]]))
        return
    context.user_data.clear()
    context.user_data.update(state="name", pid=pid)
    p = PRODUCTS[pid]
    await show(update, f"{p['emoji']} <b>{e(p['name'])}</b> — {money(p['price'])}\n{LINE}\n"
                       f"👤 <b>الخطوة 1/6</b>\nاكتب اسمك الكامل:", abort_kb())


async def user_cb(update, context, d):
    q = update.callback_query
    u = update.effective_user
    ud = context.user_data

    if d == "home":
        ud.clear()
        await safe_edit(q, welcome_text(u.first_name or "صديقنا"), main_kb())
    elif d == "abort":
        ud.clear()
        await safe_edit(q, "🚫 تم الغاء الطلب.\nتقدر تبدا من جديد في اي وقت 👇", main_kb())
    elif d.startswith("cat:"):
        cid = d[4:]
        if cid in CATS:
            em, name = CATS[cid]
            await safe_edit(q, f"{em} <b>{name}</b>\n{LINE}\nاختار الخدمة لعرض مواصفاتها 👇", cat_kb(cid))
    elif d.startswith("prod:"):
        p = PRODUCTS.get(d[5:])
        if p:
            await safe_edit(q, product_text(p), prod_kb(p["id"]))
    elif d.startswith("buy:"):
        if d[4:] in PRODUCTS:
            await start_order(update, context, d[4:])
    elif d == "pay":
        await safe_edit(q, pay_text(), back_home_kb())
    elif d == "help":
        await safe_edit(q, HELP_TEXT, back_home_kb())
    elif d == "track":
        ud.clear()
        ud["state"] = "track"
        await safe_edit(q, "🔎 <b>تتبع الطلب</b>\nاكتب رقم طلبك (مثال: <code>ORD-12</code>):", abort_kb())
    elif d == "contact":
        ud.clear()
        ud["state"] = "support"
        await safe_edit(q, "💬 <b>تواصل معنا</b>\nاكتب رسالتك هنا وسيصلك الرد في البوت:", abort_kb())
    elif d == "my":
        await my_orders(update, context)
    elif d.startswith("ord:"):
        o = get_order(int(d[4:]))
        if not o or o["user_id"] != u.id:
            await safe_edit(q, "❌ الطلب غير موجود.", back_home_kb())
            return
        rows = []
        if o["status"] == "pending":
            rows.append([Btn("🚫 الغاء الطلب", callback_data=f"ucancel:{o['id']}")])
        rows.append([Btn("🔙 طلباتي", callback_data="my"), home_btn()])
        await safe_edit(q, user_card(o), Kb(rows))
    elif d.startswith("ucancel:"):
        o = get_order(int(d[8:]))
        if not o or o["user_id"] != u.id or o["status"] != "pending":
            await safe_edit(q, "⚠️ لا يمكن الغاء هذا الطلب.", back_home_kb())
            return
        set_status(o["id"], "cancelled", "الغاء من الزبون")
        await safe_edit(q, f"🚫 تم الغاء الطلب ORD-{o['id']}.", main_kb())
        if ADMIN_ID:
            await notify(context.bot, ADMIN_ID, f"🚫 الزبون {e(o['fullname'])} الغى الطلب ORD-{o['id']}.")
    elif d.startswith("rate:"):
        _, oid, n = d.split(":")
        o = get_order(int(oid))
        n = max(1, min(5, int(n)))
        if not o or o["user_id"] != u.id or o["status"] != "done" or o["rating"]:
            await safe_edit(q, "شكرا ليك 🌹", back_home_kb())
            return
        with db() as c:
            c.execute("UPDATE orders SET rating=? WHERE id=?", (n, o["id"]))
        await safe_edit(q, f"شكرا على تقييمك {'⭐' * n}\nنتشرف بخدمتك دايما 🌹", main_kb())
        if ADMIN_ID:
            await notify(context.bot, ADMIN_ID, f"⭐ تقييم جديد للطلب ORD-{o['id']}: {'⭐' * n}")
    elif d == "confirm":
        await confirm_order(update, context)


async def confirm_order(update, context):
    q = update.callback_query
    u = update.effective_user
    ud = context.user_data
    need = ("pid", "fullname", "details", "photo_id", "photo_uid", "trx", "rname")
    if ud.get("state") != "confirm" or any(k not in ud for k in need):
        await safe_edit(q, "⌛ انتهت الجلسة، ابدا الطلب من جديد.", main_kb())
        return
    p = PRODUCTS[ud["pid"]]
    with db() as c:
        dup = c.execute("SELECT id FROM orders WHERE (photo_uid=? OR UPPER(trx_id)=UPPER(?)) "
                        "AND status IN ('pending','approved','done')", (ud["photo_uid"], ud["trx"])).fetchone()
        if dup:
            await safe_edit(q, f"⚠️ هذا الاشعار او رقم العملية مستخدم في ORD-{dup['id']}.", main_kb())
            ud.clear()
            return
        cur = c.execute(
            "INSERT INTO orders(user_id,username,fullname,phone,service,price,details,receipt_name,trx_id,"
            "photo_id,photo_uid,status,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (u.id, u.username or "", ud["fullname"], ud.get("phone", ""), p["id"], p["price"], ud["details"],
             ud["rname"], ud["trx"], ud["photo_id"], ud["photo_uid"], "pending", now()))
        oid = cur.lastrowid
    ud.clear()
    await safe_edit(q, f"🎉 <b>تم استلام طلبك ORD-{oid}</b>\n{LINE}\n"
                       f"⏳ قيد المراجعة، سنرد عليك قريبا هنا.\n"
                       f"🔎 تقدر تتابعو من «طلباتي».", Kb([[Btn("📦 طلباتي", callback_data="my")], [home_btn()]]))
    if ADMIN_ID:
        await send_order(context.bot, ADMIN_ID, get_order(oid))
    else:
        log.warning("ADMIN_ID غير مضبوط - لن يصل الطلب لاحد")


# ════════════════════════ ازرار الادمن ════════════════════════
async def admin_cb(update, context, d):
    q = update.callback_query
    bot = context.bot
    ud = context.user_data
    parts = d.split(":")

    if d == "adm":
        ud.pop("astate", None)
        await show_dashboard(update)
    elif d == "adm:pend":
        with db() as c:
            rows = c.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 10").fetchall()
        if not rows:
            await safe_edit(q, "✅ ما في طلبات معلقة.", Kb([[Btn("🛠 لوحة الادمن", callback_data="adm")]]))
            return
        for o in rows:
            await send_order(bot, ADMIN_ID, o)
    elif d == "adm:all":
        with db() as c:
            rows = c.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 15").fetchall()
        kb = [[Btn(f"ORD-{o['id']} • {st(o['status'])[0]} {clip(o['fullname'], 14)} • {o['price']:,}",
                   callback_data=f"a:v:{o['id']}")] for o in rows]
        kb.append([Btn("🛠 لوحة الادمن", callback_data="adm")])
        await safe_edit(q, f"📋 <b>اخر {len(rows)} طلب</b>\nاختار طلب لعرضه:" if rows else "لا توجد طلبات.", Kb(kb))
    elif d == "adm:stats":
        await show_stats(q)
    elif d == "adm:find":
        ud["astate"] = "find"
        await safe_edit(q, "🔍 اكتب رقم الطلب (مثال: 12):")
    elif d == "adm:bc":
        ud["astate"] = "broadcast"
        await safe_edit(q, "📢 اكتب نص الرسالة الجماعية:")
    elif d == "adm:bcgo":
        text = ud.pop("bc_text", None)
        if not text:
            await safe_edit(q, "⌛ لا توجد رسالة جاهزة.")
            return
        with db() as c:
            users = [r["user_id"] for r in c.execute("SELECT user_id FROM users WHERE COALESCE(banned,0)=0")]
        await safe_edit(q, f"⏳ جاري الارسال الى {len(users)} مستخدم ...")
        ok = 0
        for uid in users:
            if await notify(bot, uid, f"📢 <b>اعلان من {SHOP}</b>\n{LINE}\n{e(text)}"):
                ok += 1
            await asyncio.sleep(0.05)
        await notify(bot, ADMIN_ID, f"✅ تم الارسال: {ok} / {len(users)}", Kb([[Btn("🛠 لوحة الادمن", callback_data="adm")]]))
    elif d in ("adm:ban", "adm:unban"):
        ud["astate"] = d[4:]
        await safe_edit(q, "🆔 ارسل ايدي المستخدم (ارقام):")
    elif parts[0] == "a" and len(parts) >= 3:
        await admin_order_action(update, context, parts)


async def show_stats(q):
    today = datetime.now().strftime("%Y-%m-%d")
    with db() as c:
        total = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        by = {r["status"]: r["n"] for r in c.execute("SELECT status, COUNT(*) n FROM orders GROUP BY status")}
        rev = c.execute("SELECT COALESCE(SUM(price),0) FROM orders WHERE status IN ('approved','done')").fetchone()[0]
        tod = c.execute("SELECT COUNT(*) FROM orders WHERE created LIKE ?", (today + "%",)).fetchone()[0]
        users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        banned = c.execute("SELECT COUNT(*) FROM users WHERE COALESCE(banned,0)=1").fetchone()[0]
        avg = c.execute("SELECT AVG(rating) FROM orders WHERE rating IS NOT NULL").fetchone()[0]
        top = c.execute("SELECT service, COUNT(*) n FROM orders GROUP BY service ORDER BY n DESC LIMIT 1").fetchone()
    lines = "\n".join(f"{st(k)[0]} {st(k)[1]}: <b>{by.get(k, 0)}</b>" for k in STATUS)
    t = (f"📊 <b>الاحصائيات</b>\n{LINE}\n📦 كل الطلبات: <b>{total}</b>\n📅 طلبات اليوم: <b>{tod}</b>\n{lines}\n{LINE}\n"
         f"💵 الايراد (مقبول + منفذ): <b>{money(rev)}</b>\n👥 الزبائن: <b>{users}</b> (محظور {banned})\n"
         f"⭐ متوسط التقييم: <b>{round(avg, 1) if avg else '—'}</b>\n"
         f"🔥 الاكثر طلبا: <b>{e(pname(top['service'])) if top else '—'}</b>")
    await safe_edit(q, t, Kb([[Btn("🛠 لوحة الادمن", callback_data="adm")]]))


async def admin_order_action(update, context, parts):
    q = update.callback_query
    bot = context.bot
    act, arg = parts[1], parts[2]

    if act == "ru":  # رد على زبون (arg = user id)
        context.user_data["astate"] = "reply"
        context.user_data["aarg"] = int(arg)
        await bot.send_message(ADMIN_ID, f"💬 اكتب ردك للزبون <code>{arg}</code>:")
        return

    o = get_order(int(arg))
    if not o:
        await safe_edit(q, "❌ الطلب غير موجود.")
        return
    oid, s = o["id"], o["status"]

    if act == "v":
        await send_order(bot, ADMIN_ID, o)
    elif act == "bk":
        await safe_edit(q, order_card(o), admin_kb(o))
    elif act == "rej":
        if s != "pending":
            await safe_edit(q, order_card(o), admin_kb(o))
            return
        await safe_edit(q, f"❌ اختار سبب رفض <b>ORD-{oid}</b>:", reject_kb(oid))
    elif act == "rc":
        context.user_data["astate"] = "reject"
        context.user_data["aarg"] = oid
        await bot.send_message(ADMIN_ID, f"✍️ اكتب سبب رفض ORD-{oid}:")
    elif act == "rr":
        reason = REJECT_REASONS.get(parts[3] if len(parts) > 3 else "", "غير محدد")
        await do_reject(context, o, reason, q)
    elif act == "ok":
        if s != "pending":
            await safe_edit(q, order_card(o), admin_kb(o))
            return
        set_status(oid, "approved")
        o = get_order(oid)
        await safe_edit(q, order_card(o), admin_kb(o))
        p = PRODUCTS.get(o["service"])
        eta = f"\n⏱ المدة المتوقعة: {e(p['days'])}" if p else ""
        await notify(bot, o["user_id"], f"✅ <b>تم قبول طلبك ORD-{oid}</b>\n{LINE}\n"
                                        f"🛍 {e(pname(o['service']))}\nبدأنا التنفيذ الان 🚀{eta}",
                     Kb([[Btn("🔎 تتبع الطلب", callback_data=f"ord:{oid}")]]))
    elif act == "done":
        if s != "approved":
            await safe_edit(q, f"⚠️ لازم يكون الطلب مقبولا اولا.\n\n{order_card(o)}", admin_kb(o))
            return
        set_status(oid, "done")
        o = get_order(oid)
        await safe_edit(q, order_card(o), admin_kb(o))
        stars = Kb([[Btn(f"{i}⭐", callback_data=f"rate:{oid}:{i}") for i in range(1, 6)], [home_btn()]])
        await notify(bot, o["user_id"], f"🎉 <b>تم تنفيذ طلبك ORD-{oid}</b>\n{LINE}\n"
                                        f"شكرا لثقتك فيك {SHOP} 🌹\nكيف كانت تجربتك؟ قيمنا:", stars)
    elif act == "cx":
        if s not in ("pending", "approved"):
            await safe_edit(q, order_card(o), admin_kb(o))
            return
        set_status(oid, "cancelled", "الغاء من الادارة")
        o = get_order(oid)
        await safe_edit(q, order_card(o), admin_kb(o))
        await notify(bot, o["user_id"], f"🚫 تم الغاء طلبك ORD-{oid}.\nللاستفسار تواصل معنا.",
                     Kb([[Btn("📲 واتساب", url=WA)]]))


async def do_reject(context, o, reason, q=None):
    oid = o["id"]
    if o["status"] != "pending":
        return False
    set_status(oid, "rejected", reason)
    o2 = get_order(oid)
    if q:
        await safe_edit(q, order_card(o2), admin_kb(o2))
    await notify(context.bot, o["user_id"],
                 f"❌ <b>تم رفض طلبك ORD-{oid}</b>\n{LINE}\n⚠️ السبب: {e(reason)}\n\nتقدر تطلب من جديد او تواصل معنا للتوضيح.",
                 Kb([[Btn("📲 واتساب", url=WA)], [home_btn()]]))
    return True


# ════════════════════════ الرسائل النصية ════════════════════════
async def admin_text(update, context, txt):
    ud = context.user_data
    s = ud.pop("astate", None)
    arg = ud.pop("aarg", None)
    msg = update.message
    back = Kb([[Btn("🛠 لوحة الادمن", callback_data="adm")]])

    if s == "reply":
        ok = await notify(context.bot, arg, f"💬 <b>رسالة من الدعم</b>\n{LINE}\n{e(txt)}",
                          Kb([[Btn("💬 رد", callback_data="contact")]]))
        await msg.reply_text("✅ تم الارسال." if ok else "⚠️ تعذر الارسال (ربما حظر البوت).", reply_markup=back)
    elif s == "reject":
        o = get_order(arg)
        if o and await do_reject(context, o, clip(txt, 200)):
            await msg.reply_text(f"✅ تم رفض ORD-{arg}.", reply_markup=back)
        else:
            await msg.reply_text("⚠️ لا يمكن رفض هذا الطلب.", reply_markup=back)
    elif s == "broadcast":
        ud["bc_text"] = txt
        await msg.reply_text(f"📢 <b>معاينة:</b>\n{LINE}\n{e(txt)}\n{LINE}\nارسال للجميع؟",
                             reply_markup=Kb([[Btn("✅ ارسال", callback_data="adm:bcgo"), Btn("❌ الغاء", callback_data="adm")]]))
    elif s == "find":
        m = re.search(r"\d+", txt)
        o = get_order(int(m.group())) if m else None
        if o:
            await send_order(context.bot, ADMIN_ID, o)
        else:
            await msg.reply_text("❌ الطلب غير موجود.", reply_markup=back)
    elif s in ("ban", "unban"):
        m = re.search(r"\d+", txt)
        if not m:
            await msg.reply_text("❌ ايدي غير صحيح.", reply_markup=back)
            return True
        uid = int(m.group())
        with db() as c:
            n = c.execute("UPDATE users SET banned=? WHERE user_id=?", (1 if s == "ban" else 0, uid)).rowcount
        await msg.reply_text(("🚷 تم الحظر." if s == "ban" else "✅ تم فك الحظر.") if n else "❌ المستخدم غير موجود.",
                             reply_markup=back)
    else:
        return False
    return True


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    msg = update.message
    txt = (msg.text or "").strip()
    ud = context.user_data
    upsert_user(u)

    if is_admin(u.id) and ud.get("astate"):
        if await admin_text(update, context, txt):
            return

    state = ud.get("state")

    if state == "name":
        if not 3 <= len(txt) <= 60:
            await msg.reply_text("⚠️ اكتب اسمك الكامل (3 الى 60 حرف):", reply_markup=abort_kb())
            return
        ud.update(fullname=txt, state="phone")
        await msg.reply_text("📞 <b>الخطوة 2/6</b>\nاكتب رقم واتساب للتواصل، او اكتب <b>تخطي</b>:", reply_markup=abort_kb())
    elif state == "phone":
        digits = re.sub(r"[^\d+]", "", txt)
        if txt in ("تخطي", "تخطى", "skip"):
            ud["phone"] = ""
        elif len(digits) >= 7:
            ud["phone"] = digits
        else:
            await msg.reply_text("⚠️ رقم غير صحيح. اكتب الرقم او <b>تخطي</b>:", reply_markup=abort_kb())
            return
        ud["state"] = "details"
        p = PRODUCTS[ud["pid"]]
        await msg.reply_text(f"📝 <b>الخطوة 3/6</b>\n{e(p['q'])}", reply_markup=abort_kb())
    elif state == "details":
        if not 5 <= len(txt) <= 600:
            await msg.reply_text("⚠️ اكتب تفاصيل اكثر (5 الى 600 حرف):", reply_markup=abort_kb())
            return
        ud.update(details=txt, state="photo")
        p = PRODUCTS[ud["pid"]]
        await msg.reply_text(f"{pay_text(p['price'])}\n\n📸 <b>الخطوة 4/6</b>\nارسل <b>صورة الاشعار</b> الان:",
                             reply_markup=abort_kb())
    elif state == "photo":
        await msg.reply_text("📸 ارسل صورة الاشعار (كصورة وليس نص).", reply_markup=abort_kb())
    elif state == "trx":
        if not 4 <= len(txt) <= 40:
            await msg.reply_text("⚠️ رقم العملية غير صحيح (4 الى 40 حرف):", reply_markup=abort_kb())
            return
        with db() as c:
            dup = c.execute("SELECT id FROM orders WHERE UPPER(trx_id)=UPPER(?) AND status IN ('pending','approved','done')",
                            (txt,)).fetchone()
        if dup:
            await msg.reply_text(f"⚠️ رقم العملية استخدم قبل كده في ORD-{dup['id']}.", reply_markup=abort_kb())
            return
        ud.update(trx=txt, state="rname")
        await msg.reply_text("💳 <b>الخطوة 6/6</b>\nاكتب الاسم المكتوب في الاشعار:", reply_markup=abort_kb())
    elif state == "rname":
        if not 2 <= len(txt) <= 60:
            await msg.reply_text("⚠️ اكتب الاسم كما في الاشعار:", reply_markup=abort_kb())
            return
        ud.update(rname=txt, state="confirm")
        p = PRODUCTS[ud["pid"]]
        summary = (f"📋 <b>ملخص طلبك</b>\n{LINE}\n"
                   f"🛍 {e(pname(p['id']))}\n💰 {money(p['price'])}\n👤 {e(ud['fullname'])}\n"
                   f"📞 {e(ud.get('phone') or '—')}\n📝 {e(clip(ud['details'], 300))}\n"
                   f"🔢 العملية: <code>{e(ud['trx'])}</code>\n💳 الاسم: {e(ud['rname'])}\n{LINE}\nكل شي تمام؟")
        await msg.reply_text(summary, reply_markup=Kb([[Btn("✅ تأكيد وارسال الطلب", callback_data="confirm")],
                                                       [Btn("❌ الغاء", callback_data="abort")]]))
    elif state == "confirm":
        await msg.reply_text("اضغط <b>تأكيد</b> لارسال الطلب او <b>الغاء</b>.")
    elif state == "track":
        ud.pop("state")
        m = re.search(r"\d+", txt)
        o = get_order(int(m.group())) if m else None
        if not o or (o["user_id"] != u.id and not is_admin(u.id)):
            await msg.reply_text("❌ الطلب غير موجود.", reply_markup=main_kb())
            return
        await msg.reply_text(user_card(o), reply_markup=back_home_kb())
    elif state == "support":
        ud.pop("state")
        if ADMIN_ID:
            await notify(context.bot, ADMIN_ID,
                         f"💬 <b>رسالة دعم جديدة</b>\n{LINE}\n👤 {e(u.full_name)} (@{e(u.username or 'بدون')})\n"
                         f"🆔 <code>{u.id}</code>\n\n{e(clip(txt, 1500))}",
                         Kb([[Btn("💬 رد", callback_data=f"a:ru:{u.id}")]]))
        await msg.reply_text("✅ وصلت رسالتك، سنرد عليك قريبا.", reply_markup=main_kb())
    else:
        await msg.reply_text("👇 اختار من القائمة:", reply_markup=main_kb())


async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ud = context.user_data
    msg = update.message
    if ud.get("state") != "photo":
        await msg.reply_text("📌 اختار خدمة اولا ثم ارسل الاشعار في الخطوة المناسبة.", reply_markup=main_kb())
        return
    ph = msg.photo[-1]
    with db() as c:
        dup = c.execute("SELECT id FROM orders WHERE photo_uid=? AND status IN ('pending','approved','done')",
                        (ph.file_unique_id,)).fetchone()
    if dup:
        await msg.reply_text(f"⚠️ هذا الاشعار ارسل قبل كده في ORD-{dup['id']} ولا يمكن تكراره.", reply_markup=abort_kb())
        return
    ud.update(photo_id=ph.file_id, photo_uid=ph.file_unique_id, state="trx")
    await msg.reply_text("🔢 <b>الخطوة 5/6</b>\nاكتب <b>رقم العملية</b> المكتوب في الاشعار:", reply_markup=abort_kb())


# ════════════════════════ الموجه العام ════════════════════════
async def on_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    d = q.data or ""
    await q.answer()
    try:
        if d == "adm" or d.startswith(("adm:", "a:")):
            if not is_admin(update.effective_user.id):
                return
            await admin_cb(update, context, d)
        else:
            upsert_user(update.effective_user)
            await user_cb(update, context, d)
    except (ValueError, KeyError, IndexError) as ex:
        log.warning("bad callback %r: %s", d, ex)


async def on_error(update, context: ContextTypes.DEFAULT_TYPE):
    log.error("Unhandled error", exc_info=context.error)


async def post_init(app):
    await app.bot.set_my_commands([
        BotCommand("start", "القائمة الرئيسية"),
        BotCommand("menu", "القائمة الرئيسية"),
        BotCommand("orders", "طلباتي"),
        BotCommand("help", "كيف اطلب"),
        BotCommand("cancel", "الغاء العملية الحالية"),
    ])


def main():
    if not TOKEN:
        raise SystemExit("❌ TELEGRAM_TOKEN غير مضبوط")
    if not ADMIN_ID:
        log.warning("ADMIN_ID غير مضبوط - لوحة الادمن معطلة")
    init_db()
    app = (ApplicationBuilder().token(TOKEN)
           .defaults(Defaults(parse_mode=ParseMode.HTML))
           .post_init(post_init).build())
    app.add_handler(TypeHandler(Update, guard), group=-1)
    app.add_handler(CommandHandler(["start", "menu"], cmd_start))
    app.add_handler(CommandHandler("orders", my_orders))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CallbackQueryHandler(on_cb))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(on_error)
    log.info("KHIDMA V5 شغال - %d خدمة", len(PRODUCTS))
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
