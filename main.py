    elif s == "wal":
        # صيغة: ايدي المبلغ ملاحظة  مثال: 123456 5000 تعويض
        parts = txt.split(None, 2)
        if len(parts) < 2:
            await msg.reply_text("❌ الصيغة: <code>ايدي المبلغ ملاحظة</code>", reply_markup=back)
            return True
        try:
            target = int(parts[0])
            amount = int(parts[1].replace(",", ""))
        except ValueError:
            await msg.reply_text("❌ ايدي او مبلغ غير صحيح.", reply_markup=back)
            return True
        note = parts[2] if len(parts) > 2 else "تعديل ادمن"
        with db() as c:
            u = c.execute("SELECT 1 FROM users WHERE user_id=?", (target,)).fetchone()
            if not u:
                await msg.reply_text("❌ المستخدم غير موجود.", reply_markup=back)
                return True
            wallet_add(c, target, amount, note)
        await msg.reply_text(f"✅ تم تعديل رصيد {target} بمقدار {money(amount)}.", reply_markup=back)
        await notify(context.bot, target, f"💼 <b>تم تعديل رصيد محفظتك</b>\nالمبلغ: <b>{money(amount)}</b>\nالسبب: {e(note)}")
        return True
    elif s == "coupon":
        # صيغة: CODE نسبة عدد  مثال: RAMADAN 20 50  |  او: off CODE
        parts = txt.strip().split()
        if len(parts) >= 2 and parts[0].lower() == "off":
            with db() as c:
                c.execute("UPDATE coupons SET active=0 WHERE code=?", (parts[1].upper(),))
            await msg.reply_text(f"✅ تم ايقاف الكود {parts[1].upper()}.", reply_markup=back)
            return True
        if len(parts) >= 2:
            try:
                code = parts[0].upper()
                pct = int(parts[1])
                mx = int(parts[2]) if len(parts) > 2 else 0
                if not 1 <= pct <= 90:
                    raise ValueError
            except ValueError:
                await msg.reply_text("❌ الصيغة: <code>CODE نسبة عدد</code> مثال: <code>RAMADAN 20 50</code>", reply_markup=back)
                return True
            with db() as c:
                c.execute("INSERT INTO coupons(code,percent,max_uses,used,active,created) VALUES(?,?,?,?,1,?) "
                          "ON CONFLICT(code) DO UPDATE SET percent=excluded.percent, max_uses=excluded.max_uses, active=1",
                          (code, pct, mx, now()))
            await msg.reply_text(f"✅ الكود <code>{code}</code> خصم {pct}% - حد {mx or 'بلا حد'}.", reply_markup=back)
            return True
        await msg.reply_text("❌ الصيغة: <code>CODE نسبة عدد</code>", reply_markup=back)
        return True
    # لو الادمن كتب شي بدون حالة معينة
    await msg.reply_text("🛠 اكتب /admin للوحة الادمن.", reply_markup=back)
    return True

# ════════════════════════ رسائل الزبون ════════════════════════
async def user_text(update, context, txt):
    ud = context.user_data
    msg = update.message
    u = update.effective_user
    state = ud.get("state")
    t = txt.strip()

    # ازرار الادمن لو الادمن كتبها كنص
    if is_admin(u.id) and t in ADMIN_BTNS:
        act = ADMIN_BTNS[t]
        if act == "panel":
            await show_dashboard(update)
        elif act == "pend":
            await send_pending(context.bot, u.id)
        elif act == "sales":
            await send_sales(context.bot, u.id)
        elif act == "stats":
            await show(update, stats_text(), STATS_KB)
        elif act == "bak":
            await do_backup_cmd(update, context)
        elif act == "rst":
            ud["astate"] = "restore"
            await msg.reply_text("♻️ ارسل ملف النسخة (.db) هنا.")
        elif act == "shop":
            set_setting("open", "1" if get_setting("open", "1") == "0" else "0")
            await show_dashboard(update)
        return True

    if not state:
        # بحث بالاسم في الخدمات
        q = t.lower()
        found = [p for p in PRODUCTS.values() if q in p["name"].lower() or q in p["desc"].lower()]
        if found:
            p = found[0]
            await show(update, product_text(p), prod_kb(p["id"]))
        else:
            await show(update, welcome_text(u.first_name or "صديقنا"), main_kb(u.id))
        return True

    if state == "name":
        if len(t) < 2:
            await msg.reply_text("❌ اكتب اسمك الكامل:", reply_markup=abort_kb())
            return True
        ud["fullname"] = t
        ud["state"] = "phone"
        await msg.reply_text("📞 <b>الخطوة 2/5</b>\nاكتب رقم تلفونك (واتساب):", reply_markup=abort_kb())
    elif state == "phone":
        ud["phone"] = t
        ud["state"] = "details"
        p = PRODUCTS.get(ud.get("pid"))
        await msg.reply_text(f"📝 <b>الخطوة 3/5</b>\n{p['q'] if p else 'اكتب تفاصيل الطلب:'}", reply_markup=abort_kb())
    elif state == "details":
        ud["details"] = t
        ud["state"] = "coupon"
        ud["discount"] = 0
        ud["coupon"] = ""
        await msg.reply_text("🎟 <b>الخطوة 4/5</b>\nعندك كود خصم؟ اكتبو هنا، او اكتب <b>تخطي</b>:", reply_markup=abort_kb())
    elif state == "coupon":
        if t.lower() in ("تخطي", "تخطى", "-", "لا", "skip", "no"):
            ud["discount"] = 0
            await payment_screen(update, context)
        else:
            r, err = check_coupon(t, u.id)
            if err:
                await msg.reply_text(f"{err}\nاكتب كود تاني او اكتب <b>تخطي</b>:", reply_markup=abort_kb())
            else:
                ud["coupon"] = r["code"]
                ud["discount"] = int(PRODUCTS[ud["pid"]]["price"] * r["percent"] / 100)
                await msg.reply_text(f"✅ تم تطبيق خصم {r['percent']}% 🎉")
                await payment_screen(update, context)
    elif state == "track":
        m = re.search(r"\d+", t)
        o = get_order(int(m.group())) if m else None
        if not o or o["user_id"] != u.id:
            await msg.reply_text("❌ الطلب غير موجود.", reply_markup=back_home_kb())
        else:
            await msg.reply_text(user_card(o), reply_markup=Kb([[Btn("🔙 طلباتي", callback_data="my"), home_btn()]]))
        ud.pop("state", None)
    elif state == "support":
        await notify(context.bot, admin_chat(),
                     f"💬 <b>رسالة جديدة من زبون</b>\n👤 {e(u.full_name)} (@{e(u.username or 'بدون')})\n🆔 <code>{u.id}</code>\n{LINE}\n{e(t)}",
                     Kb([[Btn("💬 رد", callback_data=f"a:ru:{u.id}")]]))
        await msg.reply_text("✅ وصلت رسالتك للدعم، حنرد عليك هنا قريب 🌹", reply_markup=main_kb(u.id))
        ud.pop("state", None)
    elif state == "s_name":
        ud["s_name"] = t
        ud["state"] = "s_bank"
        await msg.reply_text("💰 <b>بيع حساب — الخطوة 2/4</b>\nاكتب <b>رقم حساب بنكك</b> (اللي حنحول ليهو):", reply_markup=abort_kb())
    elif state == "s_bank":
        ud["s_bank"] = t
        ud["state"] = "s_phone"
        await msg.reply_text("💰 <b>بيع حساب — الخطوة 3/4</b>\nاكتب <b>رقم حساب Alipay</b> (رقم التلفون المسجل بيهو):", reply_markup=abort_kb())
    elif state == "s_phone":
        ud["s_phone"] = t
        ud["state"] = "s_notes"
        await msg.reply_text("💰 <b>بيع حساب — الخطوة 4/4</b>\nاكتب اي ملاحظات اضافية، او اكتب <b>لا</b>:", reply_markup=abort_kb())
    elif state == "s_notes":
        ud["s_notes"] = "" if t.lower() in ("لا", "-", "no") else t
        ud["state"] = "s_confirm"
        await msg.reply_text(sale_summary(ud), reply_markup=Kb([[Btn("✅ تأكيد وارسال", callback_data="sconfirm")], [Btn("❌ الغاء", callback_data="abort")]]))
    elif state == "s_handover":
        await handover_forward(update, context, ud.get("sid"))
    elif state in ("photo", "confirm", "excess"):
        await msg.reply_text("📸 ارسل <b>لقطة شاشة الاشعار</b> (صورة) وليس نص.", reply_markup=abort_kb())
    else:
        ud.pop("state", None)
        await show(update, welcome_text(u.first_name or "صديقنا"), main_kb(u.id))
    return True

# ════════════════════════ التوجيه الرئيسي ════════════════════════
async def on_callback(update, context):
    q = update.callback_query
    try:
        await q.answer()
    except TelegramError:
        pass
    u = update.effective_user
    if not u:
        return
    if not is_admin(u.id):
        with db() as c:
            r = c.execute("SELECT banned FROM users WHERE user_id=?", (u.id,)).fetchone()
        if r and r["banned"]:
            await q.answer("🚷 تم حظرك.", show_alert=True)
            return
    d = q.data or ""
    # ازرار الادمن
    if d.startswith("adm:") or d == "adm" or (d.startswith("a:") or d.startswith("s:")):
        if is_admin(u.id):
            await admin_cb(update, context, d)
            return
    await user_cb(update, context, d)

async def on_message(update, context):
    msg = update.message
    if not msg or not update.effective_user:
        return
    u = update.effective_user
    if not is_admin(u.id):
        with db() as c:
            r = c.execute("SELECT banned FROM users WHERE user_id=?", (u.id,)).fetchone()
        if r and r["banned"]:
            return
    ud = context.user_data

    # ملف استرداد
    if msg.document:
        if is_admin(u.id) and ud.get("astate") == "restore":
            await restore_db(update, context, msg.document)
            ud.pop("astate", None)
            return
        await msg.reply_text("⚠️ ارسل /restore اولاً ثم ارسل ملف النسخة.", reply_markup=back_home_kb())
        return

    # صور
    if msg.photo:
        if ud.get("state") == "s_handover":
            await handover_forward(update, context, ud.get("sid"))
            return
        if is_admin(u.id) and ud.get("astate") == "deliver":
            await deliver(update, context, ud.pop("aarg", 0))
            ud.pop("astate", None)
            return
        if ud.get("state") == "photo":
            await handle_receipt(update, context)
            return
        await msg.reply_text("📸 الصورة وصلت. لو في طلب مفتوح، ارسلها داخل خطوة الدفع.", reply_markup=back_home_kb())
        return

    txt = (msg.text or "").strip()
    if not txt:
        return
    # اوامر الادمن السريعة بالنص
    if is_admin(u.id) and ud.get("astate"):
        await admin_text(update, context, txt)
        return
    if is_admin(u.id) and txt in ADMIN_BTNS:
        await user_text(update, context, txt)
        return
    await user_text(update, context, txt)

# ════════════════════════ التشغيل ════════════════════════
def main():
    if not TOKEN:
        log.error("❌ TELEGRAM_TOKEN غير مضبوط في Environment Variables")
        return
    init_db()
    load_admins()
    app = ApplicationBuilder().token(TOKEN).defaults(Defaults(parse_mode=ParseMode.HTML)).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("myid", cmd_myid))
    app.add_handler(CommandHandler("claim", cmd_claim))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("pending", cmd_pending))
    app.add_handler(CommandHandler("sales", cmd_sales))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("backup", cmd_backup))
    app.add_handler(CommandHandler("restore", cmd_restore))
    app.add_handler(CommandHandler("shop", cmd_shop))
    app.add_handler(CommandHandler("find", cmd_find))
    app.add_handler(CommandHandler("saleprice", cmd_saleprice))

    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.ALL, on_message))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.add_handler(TypeHandler(type=Update, callback=guard), group=-1)

    if app.job_queue:
        app.job_queue.run_repeating(backup_job, interval=3600, first=3600)

    log.info("✅ KHIDMA V7 started")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
