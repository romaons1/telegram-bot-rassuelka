import logging
import json
import asyncio
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

# === КОНФИГУРАЦИЯ ===
BOT_TOKEN = "ВАШ_ТОКЕН_БОТА_ЗДЕСЬ"  # Замените на токен от @BotFather

# Файлы данных
CHATS_FILE = 'chats.json'
AUTO_REPLIES_FILE = 'auto_replies.json'
STATS_FILE = 'stats.json'

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# === УТИЛИТЫ ДЛЯ РАБОТЫ С ДАННЫМИ ===
def load_json(filename, default):
    """Загружает данные из JSON файла"""
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default

def save_json(data, filename):
    """Сохраняет данные в JSON файл"""
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# === ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ ===
user_chats = load_json(CHATS_FILE, [])
auto_replies = load_json(AUTO_REPLIES_FILE, {})
bot_stats = load_json(STATS_FILE, {"total_messages": 0, "last_broadcast": None})
broadcast_lock = False  # Защита от параллельных рассылок

# === КОМАНДЫ БОТА ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка команды /start"""
    await update.message.reply_text(
        "🚀 **TG Sender LITE** - Простой бот для рассылки\n\n"
        "📋 **Команды:**\n"
        "/addchat - Добавить этот чат\n"
        "/listchats - Список чатов\n"
        "/broadcast - Начать рассылку\n"
        "/autoreply - Автоответы\n"
        "/stats - Статистика\n"
        "/help - Помощь",
        parse_mode='Markdown'
    )

async def add_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавление текущего чата в базу"""
    chat = update.effective_chat
    
    # Проверяем, добавлен ли уже чат
    for existing_chat in user_chats:
        if existing_chat['id'] == chat.id:
            await update.message.reply_text("⚠️ Этот чат уже в списке!")
            return
    
    # Добавляем новый чат
    chat_info = {
        'id': chat.id,
        'title': chat.title or chat.username or chat.first_name or f"Chat_{chat.id}",
        'type': chat.type,
        'added': datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    
    user_chats.append(chat_info)
    save_json(user_chats, CHATS_FILE)
    
    await update.message.reply_text(f"✅ Добавлен: {chat_info['title']}")

async def list_chats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать список чатов"""
    if not user_chats:
        await update.message.reply_text("📭 Список чатов пуст")
        return
    
    text = "📋 **Список чатов:**\n\n"
    for i, chat in enumerate(user_chats, 1):
        text += f"{i}. {chat['title']} ({chat['type']})\n"
    
    await update.message.reply_text(text, parse_mode='Markdown')

async def start_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начать процесс рассылки"""
    global broadcast_lock
    
    if not user_chats:
        await update.message.reply_text("❌ Нет чатов для рассылки. Добавьте чаты через /addchat")
        return
    
    if broadcast_lock:
        await update.message.reply_text("⏳ Рассылка уже выполняется. Подождите...")
        return
    
    await update.message.reply_text(
        "📤 **Отправьте сообщение для рассылки:**\n\n"
        "Можно отправить текст, фото, видео или документ.\n"
        "❌ Для отмены: /cancel",
        parse_mode='Markdown'
    )
    
    # Сохраняем ID чата пользователя для рассылки
    context.user_data['awaiting_broadcast'] = True

async def process_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка сообщения для рассылки"""
    global broadcast_lock
    
    if not context.user_data.get('awaiting_broadcast'):
        return
    
    context.user_data['awaiting_broadcast'] = False
    broadcast_lock = True
    
    message = update.message
    success = 0
    failed = 0
    
    # Отправляем статус
    status_msg = await update.message.reply_text(f"🔄 Начинаю рассылку... 0/{len(user_chats)}")
    
    for i, chat in enumerate(user_chats, 1):
        try:
            # Проверяем тип сообщения и отправляем соответствующим методом
            if message.text:
                await context.bot.send_message(
                    chat_id=chat['id'],
                    text=message.text,
                    parse_mode='Markdown' if '*' in message.text else None
                )
            elif message.photo:
                await context.bot.send_photo(
                    chat_id=chat['id'],
                    photo=message.photo[-1].file_id,
                    caption=message.caption
                )
            elif message.video:
                await context.bot.send_video(
                    chat_id=chat['id'],
                    video=message.video.file_id,
                    caption=message.caption
                )
            elif message.document:
                await context.bot.send_document(
                    chat_id=chat['id'],
                    document=message.document.file_id,
                    caption=message.caption
                )
            else:
                failed += 1
                continue
            
            success += 1
            
            # Обновляем статус каждые 5 сообщений
            if i % 5 == 0:
                await status_msg.edit_text(f"🔄 Отправлено: {i}/{len(user_chats)} (✓{success} ✗{failed})")
            
            # Задержка для избежания блокировки
            await asyncio.sleep(0.1)
            
        except Exception as e:
            failed += 1
            logger.error(f"Ошибка отправки в {chat['title']}: {e}")
    
    # Обновляем статистику
    bot_stats['total_messages'] += success
    bot_stats['last_broadcast'] = datetime.now().strftime("%Y-%m-%d %H:%M")
    save_json(bot_stats, STATS_FILE)
    
    # Отправляем финальный отчет
    await status_msg.edit_text(
        f"✅ **Рассылка завершена!**\n\n"
        f"✓ Успешно: {success}\n"
        f"✗ Ошибок: {failed}\n"
        f"📊 Всего отправлено: {bot_stats['total_messages']}",
        parse_mode='Markdown'
    )
    
    broadcast_lock = False

async def autoreply_management(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Управление автоответами"""
    keyboard = [
        [InlineKeyboardButton("➕ Добавить", callback_data='add_auto')],
        [InlineKeyboardButton("📋 Список", callback_data='list_auto')],
        [InlineKeyboardButton("❌ Удалить", callback_data='delete_auto')]
    ]
    
    await update.message.reply_text(
        "🤖 **Управление автоответами**\n\n"
        "Добавление: `ключ :: ответ`\n"
        "Пример: `привет :: Здравствуйте!`",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def show_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать статистику"""
    stats_text = (
        f"📊 **Статистика TG Sender LITE**\n\n"
        f"📨 Всего сообщений: {bot_stats['total_messages']}\n"
        f"💬 Чатов в базе: {len(user_chats)}\n"
        f"🤖 Автоответов: {len(auto_replies)}\n"
    )
    
    if bot_stats.get('last_broadcast'):
        stats_text += f"⏰ Последняя рассылка: {bot_stats['last_broadcast']}"
    
    await update.message.reply_text(stats_text, parse_mode='Markdown')

async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена текущей операции"""
    if context.user_data.get('awaiting_broadcast'):
        context.user_data['awaiting_broadcast'] = False
        await update.message.reply_text("❌ Рассылка отменена")
    else:
        await update.message.reply_text("❌ Нечего отменять")

async def handle_auto_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка автоответов"""
    if ' :: ' in update.message.text:
        parts = update.message.text.split(' :: ', 1)
        if len(parts) == 2:
            keyword, response = parts[0].strip(), parts[1].strip()
            auto_replies[keyword] = response
            save_json(auto_replies, AUTO_REPLIES_FILE)
            await update.message.reply_text(f"✅ Автоответ добавлен:\n`{keyword}` → {response}")
            return
    
    # Проверка на ключевые слова
    if update.message.text and auto_replies:
        user_text = update.message.text.lower()
        for keyword, response in auto_replies.items():
            if keyword.lower() in user_text:
                await update.message.reply_text(response)
                break

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка нажатий кнопок"""
    query = update.callback_query
    await query.answer()
    
    if query.data == 'add_auto':
        await query.edit_message_text("Отправьте в формате:\n`ключ :: ответ`")
    elif query.data == 'list_auto':
        if not auto_replies:
            await query.edit_message_text("🤖 Автоответов нет")
        else:
            text = "📋 **Автоответы:**\n\n"
            for i, (key, val) in enumerate(auto_replies.items(), 1):
                text += f"{i}. `{key}`: {val[:30]}...\n"
            await query.edit_message_text(text, parse_mode='Markdown')

def main():
    """Основная функция запуска"""
    if BOT_TOKEN == "ВАШ_ТОКЕН_БОТА_ЗДЕСЬ":
        print("❌ ЗАМЕНИТЕ BOT_TOKEN НА ВАШ ТОКЕН!")
        return
    
    # Создаем приложение
    app = Application.builder().token(BOT_TOKEN).build()
    
    # Регистрируем обработчики
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addchat", add_chat))
    app.add_handler(CommandHandler("listchats", list_chats))
    app.add_handler(CommandHandler("broadcast", start_broadcast))
    app.add_handler(CommandHandler("autoreply", autoreply_management))
    app.add_handler(CommandHandler("stats", show_stats))
    app.add_handler(CommandHandler("cancel", cancel_command))
    app.add_handler(CommandHandler("help", start))
    
    # Обработчики сообщений
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        handle_auto_reply
    ))
    app.add_handler(MessageHandler(
        filters.ALL & ~filters.COMMAND,
        process_broadcast
    ))
    
    # Обработчики кнопок
    app.add_handler(CallbackQueryHandler(button_handler))
    
    # Запуск
    print("="*50)
    print("🤖 TG Sender LITE запускается...")
    print("="*50)
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
