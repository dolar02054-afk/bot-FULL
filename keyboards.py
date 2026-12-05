# Telegram helper bot — keyboards
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu_kb(is_admin: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings"),
        InlineKeyboardButton(text="📖 Как подключить", callback_data="how_to_connect"),
    )
    builder.row(
        InlineKeyboardButton(text="👻 Режим привида", callback_data="ghost_mode"),
        InlineKeyboardButton(text="🔇 Мьюты", callback_data="mutes"),
    )
    builder.row(
        InlineKeyboardButton(text="❓ Помощь", callback_data="help"),
    )
    if is_admin:
        builder.row(
            InlineKeyboardButton(text="🛠 Админка", callback_data="admin"),
        )
    return builder.as_markup()


def back_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="back_main"))
    return builder.as_markup()


def settings_kb(settings: dict) -> InlineKeyboardMarkup:
    def status(key: str) -> str:
        return "✅ ON" if settings.get(key) else "❌ OFF"

    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text=f"💾 Сохранение сообщений: {status('save_messages')}",
            callback_data="toggle_save_messages",
        )
    )
    builder.row(
        InlineKeyboardButton(text="◀️ Назад", callback_data="back_main"),
    )
    return builder.as_markup()


def ghost_menu_kb(has_chat: bool) -> InlineKeyboardMarkup:
    """Меню привида, коли чат уже вибраний (або коли немає відомих чатів)."""
    builder = InlineKeyboardBuilder()
    if has_chat:
        builder.row(
            InlineKeyboardButton(text="🔄 Змінити чат", callback_data="ghost_select_chat"),
            InlineKeyboardButton(text="❌ Вийти з привида", callback_data="ghost_exit"),
        )
    else:
        builder.row(
            InlineKeyboardButton(text="🔄 Змінити чат", callback_data="ghost_select_chat"),
        )
        builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="back_main"))
    return builder.as_markup()


def ghost_chats_kb(chats: list[dict]) -> InlineKeyboardMarkup:
    """Список відомих чатів для вибору + скасувати."""
    builder = InlineKeyboardBuilder()
    for c in chats:
        title = c.get("title") or str(c.get("chat_id"))
        builder.row(
            InlineKeyboardButton(
                text=f"👤 {title}",
                callback_data=f"ghost_pick:{c['chat_id']}",
            )
        )
    builder.row(
        InlineKeyboardButton(text="❌ Скасувати", callback_data="back_main"),
    )
    return builder.as_markup()


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Отмена")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def mutes_kb(muted: list[int]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for target_id in muted:
        builder.row(
            InlineKeyboardButton(
                text=f"🔊 Снять мьют: {target_id}",
                callback_data=f"unmute_{target_id}",
            )
        )
    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="back_main"))
    return builder.as_markup()


def mute_notice_kb(owner_id: int, target_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="🔓 Отключить мьют",
            callback_data=f"notice_unmute:{owner_id}:{target_id}",
        )
    )
    return builder.as_markup()


def admin_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="👥 Хто користується ботом", callback_data="admin_users"),
    )
    builder.row(
        InlineKeyboardButton(text="📢 Написати всім", callback_data="admin_broadcast"),
    )
    builder.row(
        InlineKeyboardButton(text="◀️ Назад", callback_data="back_main"),
    )
    return builder.as_markup()


def admin_cancel_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="❌ Скасувати", callback_data="admin"),
    )
    return builder.as_markup()