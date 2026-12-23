import os
from threading import Thread
from flask import Flask
import json
import os
from telegram import (
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
    WebAppInfo,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# Set BOT_TOKEN in your environment or replace the fallback string
BOT_TOKEN = os.getenv("BOT_TOKEN", "9244849932:AAFcYpJh7omhCN8XrfQ0Vx4Yg-6ENY-KuWo")
WEB_APP_URL = "https://amizrakelsoftwaredev-lang.github.io/WorkMate-Verification/"

# Paste your numeric private group chat ID here (starts with -100), e.g. -1001234567890
# Note: Invite links like https://t.me/+p3ADyqpvjK8yNWFk cannot be passed directly to send_message.
PRIVATE_GROUP_CHAT_ID = int(-1005890550451)


def get_blocked_set(context: ContextTypes.DEFAULT_TYPE) -> set[int]:
    return context.bot_data.setdefault("blocked_users", set())


def get_submissions(context: ContextTypes.DEFAULT_TYPE) -> dict[str, dict]:
    # Maps submission_id -> {"user_id": int, "data": dict, "status": str}
    return context.bot_data.setdefault("submissions", {})


def get_pending_replies(context: ContextTypes.DEFAULT_TYPE) -> dict[int, int]:
    # Maps admin_user_id -> target_user_id for direct messaging
    return context.bot_data.setdefault("pending_replies", {})


def get_waiting_verification(context: ContextTypes.DEFAULT_TYPE) -> dict[int, dict]:
    # Maps user_id -> {"sub_id": str, "step": "payment" | "front" | "back"}
    return context.bot_data.setdefault("waiting_verification", {})


def build_group_keyboard(sub_id: str, is_blocked: bool) -> InlineKeyboardMarkup:
    mod_button = (
        InlineKeyboardButton("🔓 Unblock", callback_data=f"unblock:{sub_id}")
        if is_blocked
        else InlineKeyboardButton("🚫 Block", callback_data=f"block:{sub_id}")
    )
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Approve", callback_data=f"approve:{sub_id}"),
                InlineKeyboardButton("💬 Message", callback_data=f"msg:{sub_id}"),
            ],
            [mod_button],
        ]
    )


def build_payment_keyboard(sub_id: str, is_blocked: bool) -> InlineKeyboardMarkup:
    mod_button = (
        InlineKeyboardButton("🔓 Unblock", callback_data=f"unblock:{sub_id}")
        if is_blocked
        else InlineKeyboardButton("🚫 Block", callback_data=f"block:{sub_id}")
    )
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Verify Payment", callback_data=f"verify_pay:{sub_id}"),
                InlineKeyboardButton("💬 Message", callback_data=f"msg:{sub_id}"),
            ],
            [mod_button],
        ]
    )


async def check_blocked(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = update.effective_user
    if user and user.id in get_blocked_set(context):
        if update.message:
            await update.message.reply_text("You've been blocked.")
        elif update.callback_query:
            await update.callback_query.answer("You've been blocked.", show_alert=True)
        return True
    return False


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await check_blocked(update, context) or not update.message:
        return

    # Reply keyboard button supports Telegram.WebApp.sendData() -> WEB_APP_DATA
    keyboard = ReplyKeyboardMarkup(
        [
            [
                KeyboardButton(
                    text="Open Verification Form",
                    web_app=WebAppInfo(url=WEB_APP_URL),
                )
            ]
        ],
        resize_keyboard=True,
    )
    await update.message.reply_text(
        "Welcome to Workmate! Tap below to begin your verification:\n\n"
        "እንኳን ወደ Workmate በደህና መጡ! ማረጋገጫዎን ለመጀመር ከታች ይንኩ፦",
        reply_markup=keyboard,
    )


async def unblock_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not context.args:
        if update.message:
            await update.message.reply_text("Usage: /unblock <user_id>")
        return

    try:
        target_user_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Invalid user ID. Example: /unblock 123456789")
        return

    blocked = get_blocked_set(context)
    if target_user_id in blocked:
        blocked.remove(target_user_id)
        await update.message.reply_text(
            f"User `{target_user_id}` has been unblocked.", parse_mode="Markdown"
        )
    else:
        await update.message.reply_text(
            f"User `{target_user_id}` is not currently blocked.", parse_mode="Markdown"
        )


async def handle_web_app_data(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await check_blocked(update, context) or not update.message or not update.message.web_app_data:
        return

    user = update.effective_user
    if not user:
        return

    raw_data = update.message.web_app_data.data

    try:
        payload = json.loads(raw_data)
    except json.JSONDecodeError:
        payload = {"raw": raw_data}

    submissions = get_submissions(context)
    sub_id = f"{user.id}_{update.message.message_id}"
    submissions[sub_id] = {
        "user_id": user.id,
        "data": payload,
        "status": "Pending",
    }

    details_lines = [
        "🆕 *New Verification Submission — Status: Pending*",
        f"*Telegram User:* {user.full_name} (`{user.id}`)"
        + (f" (@{user.username})" if user.username else ""),
    ]
    for key, val in payload.items():
        if isinstance(val, list):
            formatted_val = ", ".join(str(item) for item in val)
        else:
            formatted_val = str(val)
        details_lines.append(f"*{key}:* {formatted_val}")

    if PRIVATE_GROUP_CHAT_ID != 0:
        try:
            await context.bot.send_message(
                chat_id=PRIVATE_GROUP_CHAT_ID,
                text="\n".join(details_lines),
                parse_mode="Markdown",
                reply_markup=build_group_keyboard(sub_id, is_blocked=False),
            )
        except Exception as exc:
            await update.message.reply_text(
                f"Failed to forward submission to group ({PRIVATE_GROUP_CHAT_ID}): {exc}"
            )
            return
    else:
        await update.message.reply_text(
            "PRIVATE_GROUP_CHAT_ID is still 0 in bot.py. Add your numeric group ID (starting with -100) so submissions can be forwarded."
        )
        return

    get_waiting_verification(context)[user.id] = {
        "sub_id": sub_id,
        "step": "payment",
    }

    await update.message.reply_text(
        "Your details have been received and are *Pending* review.\n\n"
        "First, please make the one time registration payment *500 ETB* to this number *+251906185592* on telebirr only and send your *Telebirr payment screenshot* here in this chat.\n\n"
        "መረጃዎ ደርሶናል እና በግምገማ ላይ ይገኛል።\n\n"
        "በመጀመሪያ እባክዎ የ አገልግሎት ማስጀመሪያ ክፍያ *500  ETB* በዚህ ቁጥር *+2519061855923* በ telebirr ብቻ ይክፈሉ ከዚያ የ *Telebirr ክፍያ ስክሪንሾት (screenshot)* በዚህ ውይይት ውስጥ ይላኩ።",
        parse_mode="Markdown",
    )


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await check_blocked(update, context) or not update.message or not update.message.photo:
        return

    # Only process verification uploads in private chat with the bot
    if update.effective_chat and update.effective_chat.type != "private":
        return

    user = update.effective_user
    if not user:
        return

    waiting = get_waiting_verification(context)
    state = waiting.get(user.id)
    if not state:
        return

    best_photo = update.message.photo[-1]
    step = state["step"]
    sub_id = state["sub_id"]
    blocked = get_blocked_set(context)
    is_blocked = user.id in blocked

    if step == "payment":
        if PRIVATE_GROUP_CHAT_ID != 0:
            try:
                await context.bot.send_photo(
                    chat_id=PRIVATE_GROUP_CHAT_ID,
                    photo=best_photo.file_id,
                    caption=(
                        "💳 *Telebirr Payment Screenshot*\n"
                        f"*User:* {user.full_name} (`{user.id}`)"
                        + (f" (@{user.username})" if user.username else "")
                        + f"\n*Submission:* `{sub_id}`"
                    ),
                    parse_mode="Markdown",
                    reply_markup=build_payment_keyboard(sub_id, is_blocked=is_blocked),
                )
            except Exception as exc:
                await update.message.reply_text(
                    f"Could not forward your payment screenshot. Please try sending it again. ({exc})"
                )
                return

        await update.message.reply_text(
            "We have received your *Telebirr payment screenshot*.\n\n"
            "Please wait while we verify your payment. Once verified, we will ask for your *National ID Front* picture.\n\n"
            "የ *Telebirr ክፍያ ስክሪንሾት* ደርሶናል።\n\n"
            "እባክዎ ክፍያዎ እስኪረጋገጥ ይጠብቁ። ክፍያው እንደተረጋገጠ የ *ፋይዳ መታወቂያዎን የፊት ገጽ* ፎቶ እንዲልኩ እንጠይቃለን።",
            parse_mode="Markdown",
        )
        return

    side_label = "ID Front" if step == "front" else "ID Back"

    if PRIVATE_GROUP_CHAT_ID != 0:
        try:
            await context.bot.send_photo(
                chat_id=PRIVATE_GROUP_CHAT_ID,
                photo=best_photo.file_id,
                caption=(
                    f"🪪 *{side_label}*\n"
                    f"*User:* {user.full_name} (`{user.id}`)"
                    + (f" (@{user.username})" if user.username else "")
                    + f"\n*Submission:* `{sub_id}`"
                ),
                parse_mode="Markdown",
            )
        except Exception as exc:
            await update.message.reply_text(
                f"Could not forward your {side_label} photo. Please try sending it again. ({exc})"
            )
            return

    if step == "front":
        state["step"] = "back"
        await update.message.reply_text(
            "We have received the *National ID Front* picture. Now please send your *National ID Back* picture.\n\n"
            "የ *ፋይዳ መታወቂያዎን የፊት ገጽ* ፎቶ ተቀብለናል። አሁን እባክዎ የ *ፋይዳ መታወቂያዎን የኋላ ገጽ* ፎቶ ይላኩ።",
            parse_mode="Markdown",
        )
    else:
        waiting.pop(user.id, None)
        await update.message.reply_text(
            "Both *National ID Front* and *National ID Back* pictures have been sent for review.\n\n"
            "Your verification status remains *Pending* until an admin approves it. You will get a verification message once it is approved.\n\n"
            "የ *መታወቂያዎ የፊት እና የኋላ ገጽ* ፎቶዎች ለግምገማ ተልከዋል። ግምገማውን ሲያልፍ የማረጋገጫ መልእክት ይደርሶታል።",
            parse_mode="Markdown",
        )


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.message:
        return
    await query.answer()

    data = query.data or ""
    if ":" not in data:
        return

    action, sub_id = data.split(":", 1)
    submissions = get_submissions(context)
    record = submissions.get(sub_id)

    if not record:
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text("This submission record is no longer active.")
        return

    target_user_id = record["user_id"]
    blocked = get_blocked_set(context)
    current_text = query.message.text or query.message.caption or ""

    if action == "verify_pay":
        waiting = get_waiting_verification(context)
        waiting[target_user_id] = {
            "sub_id": sub_id,
            "step": "front",
        }

        try:
            await context.bot.send_message(
                chat_id=target_user_id,
                text=(
                    "✅ Your *Telebirr payment* has been verified!\n\n"
                    "Now please send your *National ID Front* picture here in this chat.\n\n"
                    "የ *Telebirr ክፍያዎ* ተረጋግጧል!\n\n"
                    "እባክዎ አሁን የ *ፋይዳ መታወቂያዎን የፊት ገጽ* ፎቶ በዚህ ውይይት ውስጥ ይላኩ።"
                ),
                parse_mode="Markdown",
            )
        except Exception as exc:
            await query.message.reply_text(f"Could not DM user: {exc}")

        if query.message.caption is not None:
            new_caption = current_text + "\n*Payment Status:* ✅ Verified"
            await query.edit_message_caption(
                caption=new_caption,
                parse_mode="Markdown",
                reply_markup=build_group_keyboard(sub_id, is_blocked=target_user_id in blocked),
            )
        else:
            await query.edit_message_reply_markup(
                reply_markup=build_group_keyboard(sub_id, is_blocked=target_user_id in blocked)
            )

    elif action == "approve":
        record["status"] = "Approved"
        try:
            await context.bot.send_message(
                chat_id=target_user_id,
                text=(
                    "🎉 Your verification information has been *Approved*!\n\n"
                    "የማረጋገጫ መረጃዎ *ጸድቋል (Approved)*!"
                ),
                parse_mode="Markdown",
            )
        except Exception as exc:
            await query.message.reply_text(f"Could not DM user: {exc}")

        updated_text = current_text.replace(
            "Status: Pending", "Status: ✅ Approved"
        ).replace("Status: 🚫 Blocked", "Status: ✅ Approved")
        await query.edit_message_text(
            text=updated_text,
            parse_mode="Markdown",
            reply_markup=build_group_keyboard(sub_id, is_blocked=target_user_id in blocked),
        )

    elif action == "msg":
        admin_id = query.from_user.id
        get_pending_replies(context)[admin_id] = target_user_id
        await query.message.reply_text(
            f"Send your next message here and I will forward it to user `{target_user_id}`:",
            parse_mode="Markdown",
            reply_markup=ForceReply(selective=True),
        )

    elif action == "block":
        blocked.add(target_user_id)
        get_waiting_verification(context).pop(target_user_id, None)
        record["status"] = "Blocked"
        updated_text = current_text.replace(
            "Status: Pending", "Status: 🚫 Blocked"
        ).replace("Status: ✅ Approved", "Status: 🚫 Blocked")
        await query.edit_message_text(
            text=updated_text,
            parse_mode="Markdown",
            reply_markup=build_group_keyboard(sub_id, is_blocked=True),
        )
        await query.message.reply_text(
            f"User `{target_user_id}` has been blocked.", parse_mode="Markdown"
        )

    elif action == "unblock":
        blocked.discard(target_user_id)
        record["status"] = "Pending"
        updated_text = current_text.replace("Status: 🚫 Blocked", "Status: Pending")
        await query.edit_message_text(
            text=updated_text,
            parse_mode="Markdown",
            reply_markup=build_group_keyboard(sub_id, is_blocked=False),
        )
        await query.message.reply_text(
            f"User `{target_user_id}` has been unblocked.", parse_mode="Markdown"
        )


async def handle_text_messages(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await check_blocked(update, context):
        return

    sender = update.effective_user
    pending_replies = get_pending_replies(context)

    if sender and sender.id in pending_replies and update.message and update.message.text:
        target_user_id = pending_replies.pop(sender.id)
        try:
            await context.bot.send_message(
                chat_id=target_user_id,
                text=f"📩 *Message regarding your verification:*\n{update.message.text}",
                parse_mode="Markdown",
            )
            await update.message.reply_text("Message sent to the user.")
        except Exception as exc:
            await update.message.reply_text(f"Failed to send message to user: {exc}")


def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("unblock", unblock_command))
    app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, handle_web_app_data))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_messages))

    print("Bot is running...")
    Thread(target=run_web, daemon=True).start()
    app.run_polling()


if __name__ == "__main__":
    main()
    
app = Flask(__name__)

@app.route("/")
def health():
    return "OK", 200
def run_web():
    port = int(os.environ.get("PORT", 800))
    app.run(host="0.0.0.0", port=port)
