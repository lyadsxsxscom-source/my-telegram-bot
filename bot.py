import os
import json
from datetime import datetime, timedelta
import threading
from flask import Flask, request
import requests
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
    WebAppInfo,
)
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ==================== 1. الإعدادات الأساسية ====================
BOT_TOKEN = "8710651174:AAFpF6QJ29WD3PgEUDXdMiX7EGDJb84rsS0"
ADMIN_ID = 8507901184  # آيدي التلغرام الخاص بك
MIN_WITHDRAW = 10.00  # الحد الأدنى للسحب بالدولار
DAILY_BONUS_AMOUNT = 0.005  # قيمة المكافأة اليومية
AD_REWARD_AMOUNT = 0.001  # قيمة مكافأة مشاهدة الإعلان
REFERRAL_REWARD_AMOUNT = 0.01  # مكافأة دعوة صديق (مرة واحدة)
REFERRAL_PERCENTAGE = 0.05  # نسبة 5% من أرباح الإعلانات الخاصة بالصديق

DB_FILE = "database.json"

# تحميل قاعدة البيانات والحفاظ عليها من الضياع
def load_data():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                data["balances"] = {int(k): v for k, v in data.get("balances", {}).items()}
                data["referrers"] = {int(k): int(v) for k, v in data.get("referrers", {}).items()}
                data["referred_users"] = set(data.get("referred_users", []))
                return data
        except Exception as e:
            print("Error loading DB:", e)
    return {"balances": {}, "last_claim": {}, "referred_users": set(), "referrers": {}}

def save_data():
    data_to_save = {
        "balances": user_balances,
        "last_claim": {str(k): v.isoformat() for k, v in last_bonus_claim.items()},
        "referred_users": list(referred_users),
        "referrers": referrers,
    }
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data_to_save, f, ensure_ascii=False, indent=2)

db_data = load_data()
user_balances = db_data["balances"]
referred_users = db_data["referred_users"]
referrers = db_data["referrers"]
last_bonus_claim = {}

for k, v in db_data.get("last_claim", {}).items():
    try:
        last_bonus_claim[int(k)] = datetime.fromisoformat(v)
    except:
        pass

app = Flask(__name__)

@app.route("/", methods=["GET"])
def home():
    return "Bot is running 24/7!", 200

@app.route("/postback", methods=["GET", "POST"])
def postback():
    user_id = request.args.get("userId") or request.args.get("subid")
    payout = request.args.get("payout")
    password = request.args.get("password")

    if password == "123456":
        if user_id:
            try:
                uid = int(user_id)
                payout_val = float(payout) if payout else 0.0

                user_balances[uid] = user_balances.get(uid, 0.0) + payout_val

                if uid in referrers:
                    parent_id = referrers[uid]
                    commission = payout_val * REFERRAL_PERCENTAGE
                    user_balances[parent_id] = user_balances.get(parent_id, 0.0) + commission

                    try:
                        msg_ref = (
                            f"🎁 **عمولة إحالة جديدة!**\n"
                            f"كسبت **{commission:.5f}$** (5%) من مشاهدة صديقك للإعلان! 🔥"
                        )
                        requests.get(
                            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage?chat_id={parent_id}&text={msg_ref}&parse_mode=Markdown"
                        )
                    except Exception as e:
                        print(f"Error notifying referrer: {e}")

                save_data()

                msg = (
                    f"🎉 **مبروك! تم إكمال مشاهدة الإعلان بنجاح.**\n"
                    f"💰 تمت إضافة المكافأة: **{payout_val}$** إلى حسابك!"
                )
                requests.get(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage?chat_id={uid}&text={msg}&parse_mode=Markdown"
                )
            except Exception as e:
                print(f"Error processing postback: {e}")
        return "OK", 200
    return "Unauthorized", 401

def run_flask():
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)

threading.Thread(target=run_flask, daemon=True).start()

# ==================== 2. الدالة المساعدة للقائمة الرئيسية ====================

async def send_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_name = update.effective_user.first_name
    keyboard = [
        ["🎯 المهام والمهن", "🎬 مشاهدة إعلانات"],
        ["🎁 المكافأة اليومية", "🔗 تخطي الروابط"],
        ["💰 رصيدي", "🔗 رابط الإحالة"],
        ["🏧 سحب الأرباح"],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    msg = f"أهلاً بك يا {user_name} في بوت الأرباح الشامل! 🎁\n\nاختر من القائمة أدناه الطريقة التي تفضلها للربح اليومي:"
    await update.message.reply_text(msg, reply_markup=reply_markup)

# ==================== 3. الأوامر ومعالجة الأزرار ====================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if context.args and user_id not in referred_users:
        try:
            referrer_id = int(context.args[0])
            if referrer_id != user_id:
                referrers[user_id] = referrer_id
                user_balances[referrer_id] = user_balances.get(referrer_id, 0.0) + REFERRAL_REWARD_AMOUNT
                referred_users.add(user_id)
                save_data()

                try:
                    await context.bot.send_message(
                        chat_id=referrer_id,
                        text=(
                            f"🎉 **انضم مستخدم جديد عن طريق رابطك!**\n"
                            f"💰 تم إضافة **{REFERRAL_REWARD_AMOUNT}$** إلى رصيدك كمكافأة فوريّة.\n"
                            f"🔥 ستحصل أيضاً على **5%** من جميع أرباح الإعلانات التي يكسبها مستقبلاً!"
                        ),
                        parse_mode="Markdown",
                    )
                except Exception as e:
                    print(f"Could not notify referrer: {e}")
        except ValueError:
            pass

    await send_main_menu(update, context)

async def handle_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.effective_user.id
    balance = user_balances.get(user_id, 0.0)

    if text == "🔙 القائمة الرئيسية":
        await send_main_menu(update, context)
        return

    if text == "🎯 المهام والمهن":
        offerwall_url = "https://www.mobtrk.link/wall/UG2x1"
        await update.message.reply_text(
            f"🎯 **العروض والمهام المتاحة:**\n\n"
            f"قم بإنهاء العروض المتاحة عبر الرابط التالي للحصول على أرباح مرتفعة:\n\n"
            f"🔗 {offerwall_url}",
            parse_mode="Markdown",
        )

    elif text == "🎬 مشاهدة إعلانات":
        mini_app_url = "https://lyadsxsxscom-source.github.io/ad1-mini-app/"

        keyboard = ReplyKeyboardMarkup(
            [
                [
                    KeyboardButton(
                        "🎬 فتح شاشة الإعلانات",
                        web_app=WebAppInfo(url=mini_app_url),
                    )
                ],
                [KeyboardButton("🔙 القائمة الرئيسية")],
            ],
            resize_keyboard=True,
        )

        await update.message.reply_text(
            "🎬 **مشاهدة الإعلانات السريعة:**\n\n"
            "اضغط على زر (🎬 فتح شاشة الإعلانات) الموجود في أسفل الشاشة لبدء المشاهدة وحساب النقاط تلقائياً! ⏱️\n\n"
            "أو اضغط على (🔙 القائمة الرئيسية) للعودة.",
            reply_markup=keyboard,
            parse_mode="Markdown",
        )

    elif text == "🎁 المكافأة اليومية":
        now = datetime.now()
        last_claim = last_bonus_claim.get(user_id)

        if last_claim and (now - last_claim) < timedelta(hours=24):
            remaining = timedelta(hours=24) - (now - last_claim)
            hours, remainder = divmod(remaining.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            await update.message.reply_text(
                f"⏳ لقد حصلت على مكافأتك اليومية بالفعل!\nعد بعد **{hours} ساعة و {minutes} دقيقة**.",
                parse_mode="Markdown",
            )
        else:
            user_balances[user_id] = balance + DAILY_BONUS_AMOUNT
            last_bonus_claim[user_id] = now
            save_data()
            await update.message.reply_text(
                f"🎉 مبروك! تمت إضافة **{DAILY_BONUS_AMOUNT}$** إلى رصيدك كمكافأة يومية! 🎁",
                parse_mode="Markdown",
            )

    elif text == "🔗 تخطي الروابط":
        await update.message.reply_text(
            "🔗 **تخطي الروابط المختصرة:**\n\n"
            "قم بتخطي الرابط التالي واستلم نقطتك مباشرة:\n"
            "https://shrinkme.io/your_link_here",
            parse_mode="Markdown",
        )

    elif text == "💰 رصيدي":
        await update.message.reply_text(
            f"💰 **رصيدك الحالي:** {balance:.4f}$", parse_mode="Markdown"
        )

    elif text == "🔗 رابط الإحالة":
        bot_username = (await context.bot.get_me()).username
        ref_link = f"https://t.me/{bot_username}?start={user_id}"
        await update.message.reply_text(
            f"🔗 **رابط الإحالة الخاص بك:**\n`{ref_link}`\n\n"
            f"📢 شارك الرابط مع أصدقائك واحصل على:\n"
            f"1️⃣ **{REFERRAL_REWARD_AMOUNT}$** فور دخول كل صديق جديد عبر رابطك! 🎁\n"
            f"2️⃣ **5%** من كافة أرباح الإعلانات التي يكسبها أصدقاؤك مدى الحياة! 🔥",
            parse_mode="Markdown",
        )

    elif text == "🏧 سحب الأرباح":
        if balance < MIN_WITHDRAW:
            await update.message.reply_text(
                f"❌ **عذراً، رصيدك غير كافي للسحب!**\n\n"
                f"💰 رصيدك الحالي: **{balance:.4f}$**\n"
                f"📌 الحد الأدنى للسحب هو: **{MIN_WITHDRAW:.2f}$**\n\n"
                f"قم بجمع المزيد من الأرباح عبر الإعلانات والمكافآت اليومية.",
                parse_mode="Markdown",
            )
        else:
            inline_keyboard = [
                [
                    InlineKeyboardButton(
                        "📱 سيرياتيل كاش (Syriatel Cash)",
                        callback_data="withdraw_syriatel",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "💳 شام كاش (Sham Cash)", callback_data="withdraw_sham"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🪙 بينانس (Binance Pay / USDT)",
                        callback_data="withdraw_binance",
                    )
                ],
            ]
            reply_markup = InlineKeyboardMarkup(inline_keyboard)

            await update.message.reply_text(
                f"🏧 **قسم سحب الأرباح:**\n\n"
                f"💰 رصيدك المتاح: **{balance:.4f}$**\n"
                f"📌 اختر طريقة السحب المناسبة لك:",
                reply_markup=reply_markup,
                parse_mode="Markdown",
            )

async def handle_web_app_data(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_balances[user_id] = user_balances.get(user_id, 0.0) + AD_REWARD_AMOUNT

    if user_id in referrers:
        parent_id = referrers[user_id]
        commission = AD_REWARD_AMOUNT * REFERRAL_PERCENTAGE
        user_balances[parent_id] = user_balances.get(parent_id, 0.0) + commission
        try:
            await context.bot.send_message(
                chat_id=parent_id,
                text=(
                    f"🎁 **عمولة إحالة جديدة!**\n"
                    f"كسبت **{commission:.6f}$** (5%) من مشاهدة صديقك للإعلان! 🔥"
                ),
                parse_mode="Markdown",
            )
        except Exception as e:
            print(f"Error notifying referrer: {e}")

    save_data()

    await update.message.reply_text(
        f"🎉 **مبروك!** تمت مشاهدة الإعلان بنجاح واكتمل العداد.\n"
        f"💰 تم إيداع **{AD_REWARD_AMOUNT}$** في رصيدك مباشرة!",
        parse_mode="Markdown",
    )

async def handle_text_inputs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    balance = user_balances.get(user_id, 0.0)
    text = update.message.text

    if context.user_data.get("waiting_for_amount"):
        try:
            amount = float(text)
            if amount < MIN_WITHDRAW:
                await update.message.reply_text(
                    f"❌ المبلغ أقل من الحد الأدنى للسحب ({MIN_WITHDRAW:.2f}$). أعد كتابة مبلغ أكبر:"
                )
                return
            if amount > balance:
                await update.message.reply_text(
                    f"❌ المبلغ المطلوب ({amount:.2f}$) أكبر من رصيدك المتاح ({balance:.4f}$). أدخل مبلغاً صحيحاً:"
                )
                return

            context.user_data["withdraw_amount"] = amount
            context.user_data["waiting_for_amount"] = False
            context.user_data["waiting_for_wallet"] = True

            await update.message.reply_text(
                "✍️ **الآن، أرسل رقم الهاتف أو عنوان المحفظة الخاص بك:**",
                parse_mode="Markdown",
            )
        except ValueError:
            await update.message.reply_text(
                "⚠️ يرجى كتابة مبلغ السحب كأرقام فقط (مثال: 1.50):"
            )

    elif context.user_data.get("waiting_for_wallet"):
        wallet_info = text
        method = context.user_data.get("selected_method", "غير محدد")
        amount = context.user_data.get("withdraw_amount", 0.0)
        user = update.effective_user

        user_balances[user_id] = balance - amount
        save_data()

        username_str = f" (@{user.username})" if user.username else ""
        user_display = f"{user.first_name}{username_str}"

        admin_msg = (
            f"📥 **طلب سحب جديد!**\n\n"
            f"👤 **المستخدم:** {user_display}\n"
            f"🆔 **الآيدي:** `{user.id}`\n"
            f"💰 **المبلغ:** {amount:.2f}$\n"
            f"💳 **طريقة السحب:** {method}\n"
            f"📌 **بيانات المحفظة:** `{wallet_info}`"
        )

        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID, text=admin_msg, parse_mode="Markdown"
            )
            await update.message.reply_text(
                f"✅ تم إرسال طلب سحب بقيمة **{amount:.2f}$** بنجاح! سيتم التحقق والتحويل قريباً."
            )
        except Exception as e:
            await update.message.reply_text(
                "حدث خطأ أثناء إرسال الطلب، يرجى التواصل مع الدعم."
            )

        context.user_data["waiting_for_wallet"] = False

    else:
        await handle_buttons(update, context)

async def handle_withdraw_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    method_name = ""
    if query.data == "withdraw_syriatel":
        method_name = "سيرياتيل كاش (Syriatel Cash)"
    elif query.data == "withdraw_sham":
        method_name = "شام كاش (Sham Cash)"
    elif query.data == "withdraw_binance":
        method_name = "بينانس (Binance Pay / USDT)"

    context.user_data["selected_method"] = method_name
    context.user_data["waiting_for_amount"] = True

    await query.message.reply_text(
        f"✅ لقد اخترت السحب عبر **{method_name}**.\n\n"
        f"💵 **يرجى كتابة المبلغ الذي تريد سحبه الآن (بالدولار):**",
        parse_mode="Markdown",
    )

if __name__ == "__main__":
    application = ApplicationBuilder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(handle_withdraw_callbacks))
    application.add_handler(
        MessageHandler(filters.StatusUpdate.WEB_APP_DATA, handle_web_app_data)
    )
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_inputs)
    )

    print("🤖 تم تشغيل البوت بنجاح...")
    application.run_polling()
