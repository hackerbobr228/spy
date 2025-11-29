import os
import random
from typing import Dict, List, Set, Tuple

from dotenv import load_dotenv
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from telegram.constants import ChatType
from telegram.error import Forbidden
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    ConversationHandler,
    filters,
)


ASK_SPIES, ASK_MODE = range(2)


COUNTRIES = [
    "США",
    "Казахстан",
    "Россия",
    "Узбекистан",
    "Киргизия",
    "Таджикистан",
    "Турция",
    "Германия",
    "Франция",
    "Италия",
    "Испания",
    "Польша",
    "Япония",
    "Южная Корея",
    "Китай",
    "Индия",
    "Канада",
    "Бразилия",
    "Аргентина",
    "Египет",
]


class GameState:
    def __init__(self, owner_id: int):
        self.owner_id = owner_id
        self.spies: int = 1
        self.mode: str = "Страны мира"
        self.players: List[Tuple[int, str]] = []
        self.started: bool = False
        self.configuring: bool = True

    def reset(self):
        self.spies = 1
        self.mode = "Страны мира"
        self.players = []
        self.started = False
        self.configuring = False


games: Dict[int, GameState] = {}


async def startgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await update.effective_message.reply_text("Эта команда работает только в группах.")
        return ConversationHandler.END

    chat_id = update.effective_chat.id
    user = update.effective_user

    games[chat_id] = GameState(owner_id=user.id)

    kb = ReplyKeyboardMarkup(
        [["1"], ["2"], ["3"]], resize_keyboard=True, one_time_keyboard=True
    )
    await update.effective_message.reply_text(
        "Запускаю игру Шпион. Сколько будет шпионов? (1-3)", reply_markup=kb
    )
    return ASK_SPIES


async def ask_spies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    game = games.get(chat_id)
    if not game:
        return ConversationHandler.END

    text = (update.message.text or "").strip()
    if text not in {"1", "2", "3"}:
        await update.message.reply_text("Введите число 1, 2 или 3")
        return ASK_SPIES

    game.spies = int(text)

    kb = ReplyKeyboardMarkup(
        [["Страны мира"]], resize_keyboard=True, one_time_keyboard=True
    )
    await update.message.reply_text(
        "Выберите режим:", reply_markup=kb
    )
    return ASK_MODE


async def ask_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    game = games.get(chat_id)
    if not game:
        return ConversationHandler.END

    mode = (update.message.text or "").strip()
    if mode != "Страны мира":
        await update.message.reply_text("Пока доступен только режим ‘Страны мира’. Выберите его.")
        return ASK_MODE

    game.mode = mode
    game.configuring = False

    await update.message.reply_text(
        "Режим установлен. Игроки, введите /join чтобы присоединиться. Когда все будут готовы, организатор запустит /begin",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ConversationHandler.END


async def join_game(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await update.effective_message.reply_text("Присоединяться нужно в группе.")
        return

    chat_id = update.effective_chat.id
    user = update.effective_user
    game = games.get(chat_id)
    if not game:
        await update.effective_message.reply_text("Сначала начните игру: /startgame")
        return
    if game.started:
        await update.effective_message.reply_text("Игра уже началась.")
        return

    if user.id not in [uid for uid, _ in game.players]:
        game.players.append((user.id, user.full_name))
    await update.effective_message.reply_text(
        f"Игроков: {len(game.players)}. Участники: {', '.join(name for _, name in game.players)}"
    )


def choose_location(mode: str) -> str:
    if mode == "Страны мира":
        return random.choice(COUNTRIES)
    return ""


async def begin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await update.effective_message.reply_text("Запускать игру нужно в группе.")
        return

    chat_id = update.effective_chat.id
    user = update.effective_user
    game = games.get(chat_id)
    if not game:
        await update.effective_message.reply_text("Сначала начните игру: /startgame")
        return
    if user.id != game.owner_id:
        await update.effective_message.reply_text("Только организатор может запустить раздачу ролей.")
        return
    if game.configuring:
        await update.effective_message.reply_text("Сначала завершите настройку.")
        return
    if len(game.players) < max(3, game.spies + 2):
        await update.effective_message.reply_text(
            f"Мало игроков. Нужно минимум {max(3, game.spies + 2)}"
        )
        return

    game.started = True
    location = choose_location(game.mode)

    player_ids = [uid for uid, _ in game.players]
    spies_ids: Set[int] = set(random.sample(player_ids, k=game.spies))

    failed_users: List[str] = []
    for uid, name in game.players:
        try:
            if uid in spies_ids:
                await context.bot.send_message(
                    chat_id=uid,
                    text="Вы ШПИОН. Постарайтесь угадать локацию/тему по вопросам других."
                )
            else:
                await context.bot.send_message(
                    chat_id=uid,
                    text=f"Вы обычный игрок. Тема/локация: {location}"
                )
        except Forbidden:
            failed_users.append(name)

    if failed_users:
        await update.effective_message.reply_text(
            "Не удалось написать некоторым игрокам в ЛС. Им нужно открыть диалог с ботом и нажать Start: "
            + ", ".join(failed_users)
        )
    else:
        await update.effective_message.reply_text("Роли высланы в личные сообщения. Удачной игры!")


async def end_game(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await update.effective_message.reply_text("Завершать игру нужно в группе.")
        return

    chat_id = update.effective_chat.id
    if chat_id in games:
        del games[chat_id]
        await update.effective_message.reply_text("Игра завершена и сброшена.")
    else:
        await update.effective_message.reply_text("Нет активной игры.")


async def start_private(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type == ChatType.PRIVATE:
        await update.effective_message.reply_text(
            "Привет! Я бот для игры Шпион. Присоединяйтесь к игре в группе через /join."
        )


def build_application() -> Application:
    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN не задан в переменных окружения")

    app = ApplicationBuilder().token(token).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("startgame", startgame)],
        states={
            ASK_SPIES: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_spies)],
            ASK_MODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_mode)],
        },
        fallbacks=[CommandHandler("end", end_game)],
        per_chat=True,
        per_user=False,
        per_message=False,
    )

    app.add_handler(conv)
    app.add_handler(CommandHandler("join", join_game))
    app.add_handler(CommandHandler("begin", begin))
    app.add_handler(CommandHandler("end", end_game))
    app.add_handler(CommandHandler("start", start_private))

    return app


def main():
    app = build_application()

    use_webhook = os.getenv("WEBHOOK", "0") == "1"
    public_url = os.getenv("PUBLIC_URL")
    port = int(os.getenv("PORT", "8080"))

    if use_webhook and public_url:
        token = app.bot.token
        path = f"/webhook/{token}"
        listen = "0.0.0.0"

        # Run built-in aiohttp server with webhook
        app.run_webhook(
            listen=listen,
            port=port,
            secret_token=None,
            webhook_url=f"{public_url}{path}",
            path=path,
        )
    else:
        app.run_polling()


if __name__ == "__main__":
    main()

