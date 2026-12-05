# Telegram helper bot (aiogram 3 + Business Connection)
import asyncio
import logging
import re
import os

from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    CallbackQuery,
    BufferedInputFile,
    BusinessConnection,
    ReactionTypeEmoji,
)
from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest

from config import BOT_TOKEN, ADMIN_ID
from database import (
    init_db,
    ensure_user,
    update_settings,
    set_ghost_chat,
    set_business_connection,
    is_muted,
    add_mute,
    remove_mute,
    get_muted_list,
    save_mute_notice,
    get_all_users,
    remember_chat,
    get_known_chats,
    add_nomute,
    remove_nomute,
    is_nomute,
)
from keyboards import (
    main_menu_kb,
    settings_kb,
    ghost_menu_kb,
    ghost_chats_kb,
    cancel_kb,
    mutes_kb,
    mute_notice_kb,
    admin_kb,
    admin_cancel_kb,
    back_kb,
)
from animations import animate_acu, animate_ace, animate_aha

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()

MAX_SPAM = 100

_owner_cache: dict[str, int] = {}


class GhostStates(StatesGroup):
    waiting_chat = State()
    active = State()


class AdminStates(StatesGroup):
    waiting_broadcast = State()


def is_admin(user_id: int) -> bool:
    return ADMIN_ID != 0 and user_id == ADMIN_ID


async def get_owner_id(connection_id: str) -> int | None:
    if connection_id in _owner_cache:
        return _owner_cache[connection_id]
    try:
        conn = await bot.get_business_connection(connection_id)
    except Exception as e:
        logger.error(f"Cannot get business connection: {e}")
        return None
    _owner_cache[connection_id] = conn.user.id
    return conn.user.id


async def notify(owner_id: int, text: str):
    try:
        await bot.send_message(owner_id, text)
    except Exception as e:
        logger.warning(f"Cannot notify {owner_id}: {e}")


async def send_text(chat_id: int, text: str, bc_id: str | None = None):
    for attempt in range(3):
        try:
            return await bot.send_message(
                chat_id=chat_id,
                text=text,
                business_connection_id=bc_id,
            )
        except TelegramRetryAfter as e:
            if attempt == 2:
                raise
            await asyncio.sleep(e.retry_after + 0.5)


async def delete_business_msg(bc_id: str, message_id: int):
    try:
        await bot.delete_business_messages(
            business_connection_id=bc_id,
            message_ids=[message_id],
        )
    except Exception as e:
        logger.warning(f"Cannot delete business message: {e}")


async def replace_message(callback: CallbackQuery, text: str, reply_markup=None):
    """Видалити старе повідомлення меню і надіслати нове вниз."""
    try:
        await callback.message.delete()
    except Exception:
        pass
    try:
        await callback.message.answer(text, reply_markup=reply_markup)
    except Exception as e:
        logger.warning(f"replace_message failed: {e}")


def parse_spam(text: str) -> tuple[str, int] | None:
    match = re.match(r"\.spam\s+(.+?)\s*\((\d+)\)\s*$", text, re.DOTALL | re.IGNORECASE)
    if match:
        content, count = match.group(1).strip(), int(match.group(2))
    else:
        parts = text[6:].rsplit(maxsplit=1)
        if len(parts) == 2 and parts[1].isdigit():
            content, count = parts[0].strip(), int(parts[1])
        else:
            return None
    if not content:
        return None
    return content, max(1, min(count, MAX_SPAM))


async def run_command(
    text: str,
    *,
    owner_id: int,
    chat_id: int,
    bc_id: str | None,
    msg_id: int | None = None,
    mute_target: int | None = None,
) -> bool:
    low = text.lower()

    if low.startswith(".acu "):
        content = text[5:].strip()
        if content:
            await animate_acu(bot, chat_id, content, bc_id, message_id=msg_id)
        return True

    if low.startswith(".ace "):
        content = text[5:].strip()
        if content:
            await animate_ace(bot, chat_id, content, bc_id, message_id=msg_id)
        return True

    if low in (".аха", ".aha"):
        await animate_aha(bot, chat_id, bc_id, message_id=msg_id)
        return True

    if low == ".mute" or low.startswith(".mute "):
        if mute_target is None:
            await notify(owner_id, "Напиши .mute прямо в чате с человеком.")
        elif await is_muted(owner_id, mute_target):
            await remove_mute(owner_id, mute_target)
            await notify(owner_id, f"🔊 Мьют снят с id {mute_target}.")
        else:
            await add_mute(owner_id, mute_target)
            if msg_id and bc_id:
                await delete_business_msg(bc_id, msg_id)
            try:
                notice_msg = await bot.send_message(
                    chat_id=chat_id,
                    text="🔇 Мьют включён, ти лох#",
                    business_connection_id=bc_id,
                    reply_markup=mute_notice_kb(owner_id, mute_target)
                )
                await save_mute_notice(owner_id, mute_target, chat_id, notice_msg.message_id)
            except Exception as e:
                logger.warning(f"Cannot send mute notice: {e}")
        return True

    if low == ".unmute" or low.startswith(".unmute "):
        if mute_target is not None:
            await remove_mute(owner_id, mute_target)
            await notify(owner_id, f"🔊 Мьют снят с id {mute_target}.")
        if msg_id and bc_id:
            await delete_business_msg(bc_id, msg_id)
        return True

    if low == ".nomute":
        if await is_nomute(owner_id, chat_id):
            await remove_nomute(owner_id, chat_id)
            await notify(owner_id, "🛡 Анти-мьют выключен.")
        else:
            await add_nomute(owner_id, chat_id)
            await notify(owner_id, "🛡 Анти-мьют включён. Твои сообщения будут дублироваться от бота.")
        if msg_id and bc_id:
            await delete_business_msg(bc_id, msg_id)
        return True

    if low.startswith(".spam "):
        parsed = parse_spam(text)
        if not parsed:
            await notify(owner_id, "Формат: .spam текст (количество)")
            if msg_id and bc_id:
                await delete_business_msg(bc_id, msg_id)
            return True

        content, count = parsed
        if msg_id and bc_id:
            await delete_business_msg(bc_id, msg_id)

        sent = 0
        for _ in range(count):
            try:
                await send_text(chat_id, content, bc_id)
                sent += 1
            except Exception as e:
                await notify(owner_id, f"Ошибка спама: {e}")
                break
            await asyncio.sleep(0.1)
        else:
            if bc_id:
                await notify(owner_id, f"✅ Отправлено {sent} сообщений")
        return True

    return False


_FILENAMES = {
    "photo": "photo.jpg", "video": "video.mp4", "animation": "animation.mp4",
    "audio": "audio.mp3", "voice": "voice.ogg", "document": "file",
    "video_note": "video_note.mp4", "sticker": "sticker.webp",
}


def _get_media(message: Message):
    if message.photo:
        return "photo", message.photo[-1].file_id
    for kind in ("video", "animation", "audio", "voice", "document", "video_note", "sticker"):
        obj = getattr(message, kind, None)
        if obj:
            return kind, obj.file_id
    return None, None


async def send_content(message: Message, owner_id: int):
    if message.text:
        await bot.send_message(owner_id, message.text, entities=message.entities, parse_mode=None)
        return
    kind, file_id = _get_media(message)
    if not kind:
        await bot.send_message(owner_id, f"[тип сообщения не поддерживается: {message.content_type}]")
        return
    kwargs = {}
    if kind not in ("video_note", "sticker") and message.caption:
        kwargs["caption"] = message.caption
        kwargs["caption_entities"] = message.caption_entities
        kwargs["parse_mode"] = None
    send = getattr(bot, f"send_{kind}")
    try:
        await send(chat_id=owner_id, **{kind: file_id}, **kwargs)
    except Exception as e:
        logger.info(f"Send by file_id failed ({e}), trying re-upload")
        buf = await bot.download(file_id)
        if buf is None:
            raise
        name = _FILENAMES[kind]
        if kind == "document" and message.document and message.document.file_name:
            name = message.document.file_name
        data = BufferedInputFile(buf.read(), filename=name)
        await send(chat_id=owner_id, **{kind: data}, **kwargs)


async def relay_to_owner(message: Message, owner_id: int, ghost: bool = False):
    sender = message.from_user
    name = sender.full_name if sender else (message.chat.full_name or "unknown")
    header = ("👻 " if ghost else "📥 ") + f"Сообщение от {name}"
    if sender and sender.username:
        header += f" (@{sender.username})"
    header += f"\nid: {sender.id if sender else message.chat.id}"
    try:
        await bot.send_message(owner_id, header)
        if ghost and message.text:
            # У привиді — тільки текст, явно від бота
            await bot.send_message(owner_id, message.text)
        else:
            await send_content(message, owner_id)
    except Exception as e:
        logger.warning(f"Cannot save message: {e}")


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await ensure_user(message.from_user.id)

    try:
        await bot.set_message_reaction(
            chat_id=message.chat.id,
            message_id=message.message_id,
            reaction=[ReactionTypeEmoji(emoji="👍")],
        )
    except Exception:
        pass

    try:
        await message.delete()
    except Exception:
        pass

    await message.answer(
        "привет 👋 выбери действие:",
        reply_markup=main_menu_kb(is_admin(message.from_user.id)),
    )


@router.callback_query(F.data == "back_main")
async def back_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await replace_message(
        callback,
        "Главное меню:",
        main_menu_kb(is_admin(callback.from_user.id)),
    )
    await callback.answer()


@router.callback_query(F.data == "help")
async def help_menu(callback: CallbackQuery):
    text = (
        "❓ Команды\n\n"
        ".acu / .ace / .аха — анимации\n"
        ".mute / .unmute / .nomute\n"
        ".spam текст (N)\n\n"
        "👻 привид: /ghost_exit"
    )
    await replace_message(callback, text, back_kb())
    await callback.answer()


@router.callback_query(F.data == "how_to_connect")
async def how_to_connect(callback: CallbackQuery):
    text = (
        "📖 Подключение\n\n"
        "BotFather → Business Mode\n"
        "Настройки → Автоматизация чатов → добавить бота\n"
        "Права: читать, отвечать, удалять"
    )
    await replace_message(callback, text, back_kb())
    await callback.answer()


async def _show_mutes(callback: CallbackQuery):
    muted = await get_muted_list(callback.from_user.id)
    text = "🔇 Мьюты\n\nНажми, чтобы снять." if muted else "🔇 Мьюты\n\nПусто. Напиши .mute в диалоге."
    await replace_message(callback, text, mutes_kb(muted))


@router.callback_query(F.data == "mutes")
async def mutes_menu(callback: CallbackQuery):
    await _show_mutes(callback)
    await callback.answer()


@router.callback_query(F.data.startswith("unmute_"))
async def unmute_btn(callback: CallbackQuery):
    target = int(callback.data.removeprefix("unmute_"))
    await remove_mute(callback.from_user.id, target)
    await _show_mutes(callback)
    await callback.answer("Мьют снят")


@router.callback_query(F.data.startswith("notice_unmute:"))
async def notice_unmute_btn(callback: CallbackQuery):
    try:
        _, owner_s, target_s = callback.data.split(":")
        owner_id, target_id = int(owner_s), int(target_s)
    except ValueError:
        await callback.answer("Ошибка")
        return

    if callback.from_user.id != owner_id:
        await callback.answer("Это не твоя кнопка 😏", show_alert=True)
        return

    await remove_mute(owner_id, target_id)
    await callback.answer("Мьют отключён ✅")

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


@router.callback_query(F.data == "settings")
async def open_settings(callback: CallbackQuery):
    user = await ensure_user(callback.from_user.id)
    await replace_message(callback, "⚙️ Настройки:", settings_kb(user["settings"]))
    await callback.answer()


@router.callback_query(F.data.startswith("toggle_"))
async def toggle_setting(callback: CallbackQuery):
    key = callback.data.replace("toggle_", "")
    user = await ensure_user(callback.from_user.id)
    settings = user["settings"]
    settings[key] = not settings.get(key, False)
    await update_settings(callback.from_user.id, settings)

    await replace_message(callback, "⚙️ Настройки:", settings_kb(settings))
    await callback.answer(f"{'Включено' if settings[key] else 'Выключено'}")


# ===================== GHOST MODE =====================

@router.callback_query(F.data == "ghost_mode")
async def ghost_menu(callback: CallbackQuery, state: FSMContext):
    user = await ensure_user(callback.from_user.id)
    ghost_chat_id = user.get("ghost_chat_id")

    if ghost_chat_id:
        text = f"👻 Режим привида\n\nСтатус: активен (чат {ghost_chat_id})"
        kb = ghost_menu_kb(True)
    else:
        chats = await get_known_chats(callback.from_user.id)
        if chats:
            text = "👻 Режим привида\n\nОбери чат:"
            kb = ghost_chats_kb(chats)
        else:
            text = (
                "👻 Режим привида\n\n"
                "Немає відомих чатів. Натисни «Змінити чат» і перешли повідомлення з потрібного чату."
            )
            kb = ghost_menu_kb(False)

    await replace_message(callback, text, kb)
    await callback.answer()


@router.callback_query(F.data.startswith("ghost_pick:"))
async def ghost_pick(callback: CallbackQuery, state: FSMContext):
    try:
        chat_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer("Помилка", show_alert=True)
        return

    known = {c["chat_id"] for c in await get_known_chats(callback.from_user.id)}
    if chat_id not in known:
        await callback.answer("Цей чат не твій", show_alert=True)
        return

    await set_ghost_chat(callback.from_user.id, chat_id)
    await state.set_state(GhostStates.active)
    await replace_message(
        callback,
        f"👻 Режим привида\n\nСтатус: активен (чат {chat_id})",
        ghost_menu_kb(True),
    )
    await callback.answer("Готово")


@router.callback_query(F.data == "ghost_select_chat")
async def ghost_select(callback: CallbackQuery, state: FSMContext):
    await state.set_state(GhostStates.waiting_chat)
    await callback.message.answer(
        "Перешли сообщение из чата или напиши id.\nОтмена — кнопка ниже.",
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "ghost_exit")
async def ghost_exit(callback: CallbackQuery, state: FSMContext):
    await set_ghost_chat(callback.from_user.id, None)
    await state.clear()
    await replace_message(
        callback,
        "Режим привида выключен.",
        main_menu_kb(is_admin(callback.from_user.id)),
    )
    await callback.answer()


def extract_forward_chat_id(message: Message) -> int | None:
    origin = getattr(message, "forward_origin", None)
    if origin is not None:
        t = getattr(origin, "type", None)
        if t == "user": return origin.sender_user.id
        if t == "chat": return origin.sender_chat.id
        if t == "channel": return origin.chat.id
        return None
    chat = getattr(message, "forward_from_chat", None)
    if chat: return chat.id
    user = getattr(message, "forward_from", None)
    if user: return user.id
    return None


@router.message(GhostStates.waiting_chat)
async def ghost_set_chat(message: Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_menu_kb(is_admin(message.from_user.id)))
        return

    chat_id = extract_forward_chat_id(message)
    if chat_id is None and message.text:
        text = message.text.strip()
        if text.startswith("@"):
            try:
                chat = await bot.get_chat(text)
                chat_id = chat.id
            except Exception:
                await message.answer("Не смог найти такой чат.")
                return
        elif text.lstrip("-").isdigit():
            chat_id = int(text)

    if not chat_id:
        await message.answer("Не понял чат. Перешли сообщение или напиши id.")
        return

    await set_ghost_chat(message.from_user.id, chat_id)
    await state.set_state(GhostStates.active)
    await message.answer(
        f"👻 Режим привида\n\nСтатус: активен (чат {chat_id})\n"
        f"Пиши боту — уйдёт туда. Выход — /ghost_exit.",
        reply_markup=ghost_menu_kb(True),
    )


@router.message(Command("ghost_exit"))
async def cmd_ghost_exit(message: Message, state: FSMContext):
    await set_ghost_chat(message.from_user.id, None)
    await state.clear()
    await message.answer("Режим привида выключен.")


# ===================== ADMIN =====================

@router.callback_query(F.data == "admin")
async def admin_menu(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Немає доступу", show_alert=True)
        return
    await state.clear()
    await replace_message(callback, "🛠 Адмінка:", admin_kb())
    await callback.answer()


@router.callback_query(F.data == "admin_users")
async def admin_users(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Немає доступу", show_alert=True)
        return

    users = await get_all_users()
    if not users:
        text = "👥 Користувачів немає."
    else:
        lines = ["👥 Користувачі:\n"]
        for u in users:
            uid = u["user_id"]
            connected = "✅ підключено" if u.get("business_connection_id") else "❌ не підключено"
            lines.append(f"• `{uid}` — {connected}")
        text = "\n".join(lines)

    await replace_message(callback, text, admin_kb())
    await callback.answer()


@router.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Немає доступу", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_broadcast)
    await replace_message(
        callback,
        "📢 Напиши текст, який треба розіслати всім користувачам.\n\n"
        "Скасувати — кнопка нижче.",
        admin_cancel_kb(),
    )
    await callback.answer()


@router.message(AdminStates.waiting_broadcast)
async def admin_broadcast_send(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return

    text = message.text
    if not text:
        await message.answer("Потрібен текстовий текст. Спробуй ще раз.")
        return

    users = await get_all_users()
    sent, failed = 0, 0
    for u in users:
        try:
            await bot.send_message(u["user_id"], text)
            sent += 1
        except Exception as e:
            logger.warning(f"Broadcast to {u['user_id']} failed: {e}")
            failed += 1

    await state.clear()
    await message.answer(
        f"✅ Розіслано: {sent}\n❌ Не вдалося: {failed}",
        reply_markup=main_menu_kb(True),
    )


# ===================== BUSINESS =====================

@router.business_connection()
async def on_business_connection(business_connection: BusinessConnection):
    user_id = business_connection.user.id
    await ensure_user(user_id)
    if business_connection.is_enabled:
        _owner_cache[business_connection.id] = user_id
        await set_business_connection(user_id, business_connection.id)
        try:
            await bot.send_message(user_id, "✅ Бот подключён к твоему аккаунту.")
        except Exception:
            pass
    else:
        _owner_cache.pop(business_connection.id, None)
        await set_business_connection(user_id, None)


@router.business_message()
async def on_business_message(message: Message):
    bc_id = message.business_connection_id
    if not bc_id:
        return
    if getattr(message, "sender_business_bot", None):
        return

    owner_id = await get_owner_id(bc_id)
    if owner_id is None:
        return

    chat_id = message.chat.id
    chat_title = message.chat.title or (message.chat.full_name if message.chat else None) or str(chat_id)
    await remember_chat(owner_id, chat_id, chat_title)

    user = await ensure_user(owner_id)
    settings = user["settings"]
    if user.get("business_connection_id") != bc_id:
        await set_business_connection(owner_id, bc_id)

    sender_id = message.from_user.id if message.from_user else None

    # ====== ВЛАСНИК ПИШЕ В БІЗНЕС-ЧАТ ======
    if sender_id == owner_id:
        if message.text and message.text.startswith("."):
            await run_command(
                message.text.strip(),
                owner_id=owner_id,
                chat_id=chat_id,
                bc_id=bc_id,
                msg_id=message.message_id,
                mute_target=chat_id,
            )
            return
        if await is_nomute(owner_id, chat_id):
            try:
                if message.text:
                    await bot.send_message(
                        chat_id=chat_id,
                        text=message.text,
                        business_connection_id=bc_id,
                    )
            except Exception as e:
                logger.warning(f"nomute mirror (owner) failed: {e}")
        return

    # ====== СПІВРОЗМОВНИК ПИШЕ ======
    if await is_muted(owner_id, chat_id):
        await delete_business_msg(bc_id, message.message_id)
        return

    is_ghost = user.get("ghost_chat_id") == chat_id
    if settings.get("save_messages") or is_ghost:
        await relay_to_owner(message, owner_id, ghost=is_ghost)


@router.message(F.text)
async def text_handler(message: Message, state: FSMContext):
    owner_id = message.from_user.id
    user = await ensure_user(owner_id)
    text = message.text.strip()
    business_connection_id = user.get("business_connection_id")
    ghost_chat_id = user.get("ghost_chat_id")

    if ghost_chat_id and not text.startswith((".", "/")):
        if not business_connection_id:
            await message.answer("Бот не подключён через «Автоматизация чатов».")
            return
        try:
            await send_text(ghost_chat_id, text, business_connection_id)
            try:
                await bot.set_message_reaction(
                    chat_id=message.chat.id,
                    message_id=message.message_id,
                    reaction=[ReactionTypeEmoji(emoji="👻")],
                )
            except Exception:
                pass
        except Exception as e:
            await message.answer(f"❌ {e}")
        return

    if text.startswith("."):
        target_chat = ghost_chat_id or message.chat.id
        bc_id = business_connection_id if ghost_chat_id else None
        handled = await run_command(
            text, owner_id=owner_id, chat_id=target_chat, bc_id=bc_id, msg_id=None, mute_target=ghost_chat_id,
        )
        if handled:
            return


# ==========================================
# ВЕБ-СЕРВЕР ДЛЯ RENDER
# ==========================================
async def handle_web(request):
    return web.Response(text="Bot is running!")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_web)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()


async def main():
    await init_db()
    dp.include_router(router)
    asyncio.create_task(start_web_server())
    logger.info("Bot starting...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())