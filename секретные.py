import logging
import json
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
from telegram.ext import (
    Application, 
    CommandHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from telegram.request import HTTPXRequest
from datetime import datetime, timedelta
import random
import string

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", 
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Константы
CURRENCY = "XTR"
PROVIDER_TOKEN = ""
BOT_TOKEN = "8268714312:AAHsuziTMtiUj7qurWNK0cER5ye2dHKEwy8"  # твой токен
ADMIN_ID = 8443023607  # твой ID

# Настройки подключения
CONNECTION_POOL_SIZE = 8
CONNECT_TIMEOUT = 30.0
READ_TIMEOUT = 30.0
WRITE_TIMEOUT = 30.0

# Файлы для хранения данных
DATA_FILE = "secret_gifts_data.json"
BANNED_FILE = "banned_users.json"
SPAM_LOG = "spam_log.json"

# 🌟 ТВОИ ПОДАРКИ (все по 50) 🌟
GIFTS = [
    (5801108895304779062, "❤️ РОМАНТИЧЕСКОЕ СЕРДЦЕ", 50),
    (5800655655995968830, "💝 РОМАНТИЧЕСКИЙ МИШКА", 50),
    (5922558454332916696, "🎄 НОВОГОДНЯЯ ЁЛКА", 50),
    (5956217000635139069, "🧸 НОВОГОДНИЙ МИШКА", 50),
]

# Создаем словарь для удобства
GIFTS_DICT = {}
for i, (gift_id, name, price) in enumerate(GIFTS):
    key = f"gift_{i}"
    GIFTS_DICT[key] = {
        "id": str(gift_id),
        "name": name,
        "price": price,
        "emoji": name.split()[0],
        "index": i
    }

class BotDatabase:
    """Класс для хранения статистики бота."""
    
    def __init__(self):
        self.users = {}
        self.banned_users = {}
        self.spam_log = {}
        self.total_sold = 0
        self.total_stars = 0
        self.total_users = 0
        
        # Статистика по подаркам
        self.gifts_sold = {f"gift_{i}": 0 for i in range(len(GIFTS))}
        
        self.load_data()
        self.load_banned()
        self.load_spam_log()
    
    def load_data(self):
        """Загружает данные пользователей."""
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, 'r') as f:
                    data = json.load(f)
                    self.total_sold = data.get('total_sold', 0)
                    self.total_stars = data.get('total_stars', 0)
                    self.total_users = data.get('total_users', 0)
                    self.gifts_sold = data.get('gifts_sold', self.gifts_sold)
                    self.users = data.get('users', {})
            except Exception as e:
                logger.error(f"Ошибка загрузки: {e}")
    
    def load_banned(self):
        """Загружает список забаненных."""
        if os.path.exists(BANNED_FILE):
            try:
                with open(BANNED_FILE, 'r') as f:
                    self.banned_users = json.load(f)
            except Exception as e:
                logger.error(f"Ошибка загрузки бана: {e}")
    
    def load_spam_log(self):
        """Загружает лог спама."""
        if os.path.exists(SPAM_LOG):
            try:
                with open(SPAM_LOG, 'r') as f:
                    self.spam_log = json.load(f)
            except Exception as e:
                logger.error(f"Ошибка загрузки спам-лога: {e}")
    
    def save_data(self):
        """Сохраняет данные пользователей."""
        try:
            with open(DATA_FILE, 'w') as f:
                json.dump({
                    'total_sold': self.total_sold,
                    'total_stars': self.total_stars,
                    'total_users': self.total_users,
                    'gifts_sold': self.gifts_sold,
                    'users': self.users,
                }, f)
        except Exception as e:
            logger.error(f"Ошибка сохранения: {e}")
    
    def save_banned(self):
        """Сохраняет список забаненных."""
        try:
            with open(BANNED_FILE, 'w') as f:
                json.dump(self.banned_users, f)
        except Exception as e:
            logger.error(f"Ошибка сохранения бана: {e}")
    
    def save_spam_log(self):
        """Сохраняет лог спама."""
        try:
            with open(SPAM_LOG, 'w') as f:
                json.dump(self.spam_log, f)
        except Exception as e:
            logger.error(f"Ошибка сохранения спам-лога: {e}")
    
    def is_banned(self, user_id):
        """Проверяет, забанен ли пользователь."""
        return str(user_id) in self.banned_users
    
    def ban_user(self, user_id, reason="Нарушение правил"):
        """Банит пользователя."""
        self.banned_users[str(user_id)] = {
            'banned_at': str(datetime.now()),
            'reason': reason
        }
        self.save_banned()
        return True
    
    def unban_user(self, user_id):
        """Разбанивает пользователя."""
        if str(user_id) in self.banned_users:
            del self.banned_users[str(user_id)]
            self.save_banned()
            return True
        return False
    
    def check_spam(self, user_id):
        """Проверяет на спам."""
        now = datetime.now()
        user_id_str = str(user_id)
        
        # Инициализируем запись если нет
        if user_id_str not in self.spam_log:
            self.spam_log[user_id_str] = {
                'messages': [],
                'warnings': 0,
                'last_warning': None
            }
        
        # Очищаем старые сообщения (старше 10 секунд)
        self.spam_log[user_id_str]['messages'] = [
            ts for ts in self.spam_log[user_id_str]['messages']
            if datetime.fromisoformat(ts) > now - timedelta(seconds=10)
        ]
        
        # Добавляем новое сообщение
        self.spam_log[user_id_str]['messages'].append(str(now))
        
        # Проверяем количество сообщений за 10 секунд
        msg_count = len(self.spam_log[user_id_str]['messages'])
        
        # Если больше 5 сообщений за 10 секунд - спам
        if msg_count > 5:
            self.spam_log[user_id_str]['warnings'] += 1
            self.spam_log[user_id_str]['last_warning'] = str(now)
            self.save_spam_log()
            return True, msg_count
        
        self.save_spam_log()
        return False, msg_count
    
    def register_user(self, user_id, username, first_name, referrer=None):
        """Регистрирует нового пользователя с рефералом."""
        if str(user_id) not in self.users:
            # Генерируем реферальный код
            ref_code = self.generate_ref_code(user_id)
            
            self.users[str(user_id)] = {
                'user_id': user_id,
                'username': username,
                'first_name': first_name,
                'registered_at': str(datetime.now()),
                'purchases': 0,
                'total_spent': 0,
                'purchased_gifts': [],
                'ref_code': ref_code,
                'referrer': referrer,
                'referrals': [],  # кто пришел по его ссылке
                'referral_earnings': 0,  # заработок с рефералов (5%)
            }
            
            # Если есть реферер, добавляем в его список
            if referrer and referrer in self.users:
                if 'referrals' not in self.users[referrer]:
                    self.users[referrer]['referrals'] = []
                self.users[referrer]['referrals'].append(str(user_id))
            
            self.total_users += 1
            self.save_data()
            return True
        return False
    
    def generate_ref_code(self, user_id):
        """Генерирует уникальный реферальный код."""
        return f"ref_{user_id}_{''.join(random.choices(string.ascii_letters + string.digits, k=6))}"
    
    def get_ref_link(self, user_id, bot_username):
        """Получает реферальную ссылку."""
        if str(user_id) in self.users:
            ref_code = self.users[str(user_id)]['ref_code']
            return f"https://t.me/{bot_username}?start={ref_code}"
        return None
    
    def record_purchase(self, user_id, gift_key, price, gift_name):
        """Записывает покупку с учетом рефералов."""
        # Общая статистика
        self.total_sold += 1
        self.total_stars += price
        self.gifts_sold[gift_key] = self.gifts_sold.get(gift_key, 0) + 1
        
        # Статистика пользователя
        if str(user_id) in self.users:
            self.users[str(user_id)]['purchases'] += 1
            self.users[str(user_id)]['total_spent'] += price
            self.users[str(user_id)]['purchased_gifts'].append({
                'gift': gift_name,
                'price': price,
                'date': str(datetime.now())
            })
            
            # Начисляем бонус рефереру (5%)
            referrer = self.users[str(user_id)].get('referrer')
            if referrer and referrer in self.users:
                bonus = int(price * 0.05)  # 5% от покупки
                self.users[referrer]['referral_earnings'] = self.users[referrer].get('referral_earnings', 0) + bonus
        
        self.save_data()
    
    def get_stats(self):
        """Возвращает общую статистику."""
        return {
            'total_sold': self.total_sold,
            'total_stars': self.total_stars,
            'total_users': self.total_users,
            'gifts_sold': self.gifts_sold,
            'banned_count': len(self.banned_users),
        }
    
    def get_user_profile(self, user_id):
        """Возвращает профиль пользователя."""
        return self.users.get(str(user_id), None)
    
    def get_all_users(self):
        """Возвращает всех пользователей."""
        return self.users
    
    def get_recent_users(self, hours=24):
        """Возвращает недавних пользователей."""
        now = datetime.now()
        recent = []
        for uid, data in self.users.items():
            reg_time = datetime.fromisoformat(data['registered_at'])
            if now - reg_time < timedelta(hours=hours):
                recent.append((uid, data))
        return recent

# Создаем базу данных
db = BotDatabase()

# Middleware для проверки бана
async def check_banned(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Проверяет, не забанен ли пользователь."""
    if update.effective_user:
        user_id = update.effective_user.id
        if db.is_banned(user_id):
            await update.message.reply_text(
                "⛔ ВЫ ЗАБЛОКИРОВАНЫ!\n\n"
                "Причина: Нарушение правил бота.\n"
                "Для разблокировки свяжитесь с администратором."
            )
            return True
    return False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Приветствие с красивым меню."""
    # Проверяем на бан
    if await check_banned(update, context):
        return
    
    user = update.effective_user
    user_id = user.id
    username = user.username or "нет_юзернейма"
    first_name = user.first_name
    
    # Проверяем реферальный код
    referrer = None
    if context.args and context.args[0].startswith('ref_'):
        # Ищем пользователя по реферальному коду
        ref_code = context.args[0]
        for uid, data in db.users.items():
            if data.get('ref_code') == ref_code:
                referrer = uid
                break
    
    # Регистрируем пользователя
    db.register_user(user_id, username, first_name, referrer)
    
    # Проверяем на спам
    is_spam, count = db.check_spam(user_id)
    if is_spam and user_id != ADMIN_ID:
        await update.message.reply_text(
            f"⚠️ ПРЕДУПРЕЖДЕНИЕ О СПАМЕ!\n\n"
            f"Ты отправил {count} сообщений за 10 секунд.\n"
            f"При повторном нарушении можешь получить бан!"
        )
        
        # Уведомление админу
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=f"⚠️ СПАМ-АКТИВНОСТЬ!\n\n"
                 f"Пользователь: {first_name} (@{username})\n"
                 f"ID: {user_id}\n"
                 f"Сообщений за 10 сек: {count}\n"
                 f"Предупреждений: {db.spam_log[str(user_id)]['warnings']}"
        )
    
    # Получаем статистику
    stats = db.get_stats()
    
    text = (
        "╔══════════════════════════╗\n"
        "║    🎁 СЕКРЕТНЫЕ ПОДАРКИ   ║\n"
        "╚══════════════════════════╝\n\n"
        f"🌟 Привет, {first_name}! 🌟\n\n"
        "📊 СТАТИСТИКА БОТА:\n"
        f"• 👥 Пользователей: {stats['total_users']}\n"
        f"• 💝 Продано подарков: {stats['total_sold']}\n"
        f"• ⭐ Собрано звёзд: {stats['total_stars']}\n\n"
        "🎁 НАШИ ПОДАРКИ (все по 50 ⭐):\n"
        "❤️ Романтическое сердце\n"
        "💝 Романтический мишка\n"
        "🎄 Новогодняя ёлка\n"
        "🧸 Новогодний мишка\n\n"
        "✨ Каждый подарок - уникальный! ✨\n\n"
        "👇 Выбери действие:"
    )
    
    keyboard = [
        [InlineKeyboardButton("🎁 СМОТРЕТЬ ПОДАРКИ", callback_data="show_gifts")],
        [InlineKeyboardButton("📊 СТАТИСТИКА", callback_data="stats")],
        [InlineKeyboardButton("👤 МОЙ ПРОФИЛЬ", callback_data="profile")],
        [InlineKeyboardButton("🔗 РЕФЕРАЛЬНАЯ ССЫЛКА", callback_data="referral")],
        [InlineKeyboardButton("💎 О БОТЕ", callback_data="about")],
    ]
    
    # Админ панель (только для админа и сразу выдается)
    if user_id == ADMIN_ID:
        # Отправляем админ-панель отдельным сообщением
        await show_admin_panel_direct(update, context)
    
    await update.message.reply_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def show_admin_panel_direct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает админ панель сразу при старте."""
    stats = db.get_stats()
    users = db.get_all_users()
    banned = db.banned_users
    
    # Последние активности (за 24 часа)
    recent = db.get_recent_users(24)
    
    # Топ спамеров
    spammers = []
    for uid, data in db.spam_log.items():
        if data['warnings'] > 0:
            user_data = db.users.get(uid, {})
            spammers.append({
                'id': uid,
                'name': user_data.get('first_name', 'Unknown'),
                'warnings': data['warnings']
            })
    spammers.sort(key=lambda x: x['warnings'], reverse=True)
    
    text = (
        "╔══════════════════════════╗\n"
        "║    ⚡ АДМИН ПАНЕЛЬ       ║\n"
        "╚══════════════════════════╝\n\n"
        "📊 ОБЩАЯ СТАТИСТИКА:\n"
        f"• 👥 Всего юзеров: {stats['total_users']}\n"
        f"• ⛔ Забанено: {len(banned)}\n"
        f"• 🕐 За 24 часа: {len(recent)}\n"
        f"• 💝 Продаж: {stats['total_sold']}\n"
        f"• ⭐ Звёзд: {stats['total_stars']}\n\n"
        "📦 ПОСЛЕДНИЕ ПОЛЬЗОВАТЕЛИ:\n"
    )
    
    # Последние 5 пользователей
    for uid, udata in list(users.items())[-5:]:
        status = "⛔" if uid in banned else "✅"
        text += f"{status} {udata['first_name']} (@{udata['username']}) - {udata['purchases']} покупок\n"
    
    text += "\n⚠️ ТОП СПАМЕРОВ:\n"
    for spammer in spammers[:3]:
        text += f"• {spammer['name']} - {spammer['warnings']} предупреждений\n"
    
    if not spammers:
        text += "• Пока нет спамеров\n"
    
    keyboard = [
        [InlineKeyboardButton("⛔ ЗАБАНИТЬ", callback_data="admin_ban_menu")],
        [InlineKeyboardButton("✅ РАЗБАНИТЬ", callback_data="admin_unban_menu")],
        [InlineKeyboardButton("📋 СПИСОК ВСЕХ", callback_data="admin_list_users")],
        [InlineKeyboardButton("⚠️ ЛОГ СПАМА", callback_data="admin_spam_log")],
    ]
    
    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def admin_ban_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Меню бана пользователя."""
    query = update.callback_query
    await query.answer()
    
    if query.from_user.id != ADMIN_ID:
        await query.edit_message_text("⛔ ДОСТУП ЗАПРЕЩЕН!")
        return
    
    text = (
        "╔══════════════════════════╗\n"
        "║    ⛔ ЗАБАНИТЬ           ║\n"
        "╚══════════════════════════╝\n\n"
        "Введи ID пользователя для бана:\n\n"
        "Формат: /ban 123456789 причина\n"
        "Пример: /ban 123456789 Спам"
    )
    
    keyboard = [[InlineKeyboardButton("🔙 НАЗАД", callback_data="admin_back")]]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def admin_unban_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Меню разбана пользователя."""
    query = update.callback_query
    await query.answer()
    
    if query.from_user.id != ADMIN_ID:
        await query.edit_message_text("⛔ ДОСТУП ЗАПРЕЩЕН!")
        return
    
    text = "╔══════════════════════════╗\n║    ✅ РАЗБАНИТЬ         ║\n╚══════════════════════════╝\n\n"
    
    if not db.banned_users:
        text += "Нет забаненных пользователей."
    else:
        text += "ЗАБАНЕННЫЕ ПОЛЬЗОВАТЕЛИ:\n\n"
        for uid, data in db.banned_users.items():
            user_data = db.users.get(uid, {})
            name = user_data.get('first_name', 'Unknown')
            text += f"• {name} (ID: {uid})\n  Причина: {data['reason']}\n"
        
        text += "\nВведи ID для разбана:\nФормат: /unban 123456789"
    
    keyboard = [[InlineKeyboardButton("🔙 НАЗАД", callback_data="admin_back")]]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def admin_list_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Список всех пользователей."""
    query = update.callback_query
    await query.answer()
    
    if query.from_user.id != ADMIN_ID:
        await query.edit_message_text("⛔ ДОСТУП ЗАПРЕЩЕН!")
        return
    
    users = db.get_all_users()
    banned = db.banned_users
    
    text = "╔══════════════════════════╗\n║    📋 ВСЕ ПОЛЬЗОВАТЕЛИ  ║\n╚══════════════════════════╝\n\n"
    
    for uid, data in list(users.items())[-10:]:  # последние 10
        status = "⛔ ЗАБАНЕН" if uid in banned else "✅ АКТИВЕН"
        text += (
            f"👤 {data['first_name']}\n"
            f"📱 @{data['username']}\n"
            f"🆔 {uid}\n"
            f"📅 {data['registered_at'][:10]}\n"
            f"💝 Покупок: {data['purchases']}\n"
            f"📊 Статус: {status}\n"
            f"────────────────\n"
        )
    
    keyboard = [[InlineKeyboardButton("🔙 НАЗАД", callback_data="admin_back")]]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def admin_spam_log(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Лог спамеров."""
    query = update.callback_query
    await query.answer()
    
    if query.from_user.id != ADMIN_ID:
        await query.edit_message_text("⛔ ДОСТУП ЗАПРЕЩЕН!")
        return
    
    text = "╔══════════════════════════╗\n║    ⚠️ ЛОГ СПАМА         ║\n╚══════════════════════════╝\n\n"
    
    spammers = []
    for uid, data in db.spam_log.items():
        if data['warnings'] > 0:
            user_data = db.users.get(uid, {})
            spammers.append({
                'id': uid,
                'name': user_data.get('first_name', 'Unknown'),
                'username': user_data.get('username', ''),
                'warnings': data['warnings'],
                'last': data['last_warning']
            })
    
    if not spammers:
        text += "Пока нет нарушителей."
    else:
        spammers.sort(key=lambda x: x['warnings'], reverse=True)
        for spammer in spammers:
            text += (
                f"👤 {spammer['name']} @{spammer['username']}\n"
                f"🆔 {spammer['id']}\n"
                f"⚠️ Предупреждений: {spammer['warnings']}\n"
                f"🕐 Последнее: {spammer['last'][:19]}\n"
                f"────────────────\n"
            )
    
    keyboard = [[InlineKeyboardButton("🔙 НАЗАД", callback_data="admin_back")]]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def admin_back(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Возврат в админ панель."""
    query = update.callback_query
    await query.answer()
    await show_admin_panel_direct(update, context)

async def ban_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для бана."""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ ДОСТУП ЗАПРЕЩЕН!")
        return
    
    try:
        args = context.args
        if len(args) < 1:
            await update.message.reply_text("Использование: /ban ID [причина]")
            return
        
        user_id = int(args[0])
        reason = ' '.join(args[1:]) if len(args) > 1 else "Нарушение правил"
        
        db.ban_user(user_id, reason)
        
        await update.message.reply_text(f"✅ Пользователь {user_id} забанен!\nПричина: {reason}")
        
        # Уведомляем пользователя
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=f"⛔ ВЫ ЗАБЛОКИРОВАНЫ!\n\nПричина: {reason}"
            )
        except:
            pass
        
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка: {e}")

async def unban_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для разбана."""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ ДОСТУП ЗАПРЕЩЕН!")
        return
    
    try:
        args = context.args
        if len(args) < 1:
            await update.message.reply_text("Использование: /unban ID")
            return
        
        user_id = int(args[0])
        
        if db.unban_user(user_id):
            await update.message.reply_text(f"✅ Пользователь {user_id} разбанен!")
            
            # Уведомляем пользователя
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text="✅ ВАС РАЗБЛОКИРОВАЛИ!\n\nМожете снова пользоваться ботом."
                )
            except:
                pass
        else:
            await update.message.reply_text(f"❌ Пользователь {user_id} не найден в списке забаненных.")
        
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка: {e}")

async def show_gifts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает все подарки."""
    query = update.callback_query
    await query.answer()
    
    # Проверяем на бан
    if query.from_user.id != ADMIN_ID and db.is_banned(query.from_user.id):
        await query.edit_message_text("⛔ ВЫ ЗАБЛОКИРОВАНЫ!")
        return
    
    text = (
        "╔══════════════════════════╗\n"
        "║    🎁 ВСЕ ПОДАРКИ        ║\n"
        "╚══════════════════════════╝\n\n"
        "💝 РОМАНТИЧЕСКАЯ КОЛЛЕКЦИЯ:\n"
        "❤️ Романтическое сердце – 50 ⭐\n"
        "💝 Романтический мишка – 50 ⭐\n\n"
        "🎄 НОВОГОДНЯЯ КОЛЛЕКЦИЯ:\n"
        "🎄 Новогодняя ёлка – 50 ⭐\n"
        "🧸 Новогодний мишка – 50 ⭐\n\n"
        "✨ Все подарки по 50 звезд! ✨\n"
        "🎁 Подарок приходит моментально!\n\n"
        "👇 Выбери подарок:"
    )
    
    keyboard = [
        [InlineKeyboardButton("❤️ Романтическое сердце (50⭐)", callback_data="buy_gift_0")],
        [InlineKeyboardButton("💝 Романтический мишка (50⭐)", callback_data="buy_gift_1")],
        [InlineKeyboardButton("🎄 Новогодняя ёлка (50⭐)", callback_data="buy_gift_2")],
        [InlineKeyboardButton("🧸 Новогодний мишка (50⭐)", callback_data="buy_gift_3")],
        [InlineKeyboardButton("🔙 НАЗАД В МЕНЮ", callback_data="back_to_menu")]
    ]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает реферальную ссылку."""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    bot_username = (await context.bot.get_me()).username
    
    ref_link = db.get_ref_link(user_id, bot_username)
    user_data = db.get_user_profile(user_id)
    
    if not ref_link:
        await query.edit_message_text("❌ Ошибка получения ссылки!")
        return
    
    # Считаем рефералов
    referrals = user_data.get('referrals', [])
    earnings = user_data.get('referral_earnings', 0)
    
    text = (
        "╔══════════════════════════╗\n"
        "║    🔗 РЕФЕРАЛЬНАЯ СИСТЕМА ║\n"
        "╚══════════════════════════╝\n\n"
        "🌟 ТВОЯ РЕФЕРАЛЬНАЯ ССЫЛКА:\n"
        f"`{ref_link}`\n\n"
        "📊 ТВОЯ СТАТИСТИКА:\n"
        f"• 👥 Приглашено: {len(referrals)} чел.\n"
        f"• 💰 Заработано: {earnings} ⭐\n\n"
        "💡 КАК ЭТО РАБОТАЕТ:\n"
        "1. Отправь ссылку друзьям\n"
        "2. Они переходят и регистрируются\n"
        "3. Ты получаешь 5% от их покупок\n\n"
        "👇 Нажми чтобы скопировать ссылку"
    )
    
    keyboard = [
        [InlineKeyboardButton("📋 КОПИРОВАТЬ", callback_data=f"copy_{ref_link}")],
        [InlineKeyboardButton("🔙 НАЗАД", callback_data="back_to_menu")]
    ]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def buy_gift(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Покупка подарка."""
    query = update.callback_query
    await query.answer()
    
    # Проверяем на бан
    if query.from_user.id != ADMIN_ID and db.is_banned(query.from_user.id):
        await query.edit_message_text("⛔ ВЫ ЗАБЛОКИРОВАНЫ!")
        return
    
    gift_key = query.data.replace("buy_", "")
    
    if gift_key not in GIFTS_DICT:
        await query.edit_message_text("❌ Подарок не найден!")
        return
    
    gift = GIFTS_DICT[gift_key]
    
    # Сохраняем в контексте
    context.user_data['gift_key'] = gift_key
    
    text = (
        "╔══════════════════════════╗\n"
        "║    💝 ПОКУПКА ПОДАРКА    ║\n"
        "╚══════════════════════════╝\n\n"
        f"{gift['name']}\n\n"
        f"💰 Цена: {gift['price']} ⭐\n"
        f"🎁 Тип: Секретный подарок\n"
        f"✨ Категория: Эксклюзив\n\n"
        f"⚠️ После оплаты подарок МГНОВЕННО\n"
        f"   придет в твой профиль Telegram!\n\n"
        f"✅ Подтверди покупку:"
    )
    
    keyboard = [
        [
            InlineKeyboardButton(f"✅ КУПИТЬ за {gift['price']} ⭐", callback_data="confirm_payment"),
            InlineKeyboardButton("❌ ОТМЕНА", callback_data="show_gifts")
        ]
    ]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def confirm_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение и отправка инвойса."""
    query = update.callback_query
    await query.answer()
    
    gift_key = context.user_data.get('gift_key', 'gift_0')
    
    if gift_key not in GIFTS_DICT:
        await query.edit_message_text("❌ Ошибка! Подарок не найден.")
        return
    
    gift = GIFTS_DICT[gift_key]
    
    # Отправляем инвойс
    prices = [LabeledPrice(label=gift['name'], amount=gift['price'])]
    
    await context.bot.send_invoice(
        chat_id=query.message.chat_id,
        title=gift['name'],
        description=f"Покупка секретного подарка",
        payload=f"gift_{gift_key}_{query.from_user.id}",
        provider_token=PROVIDER_TOKEN,
        currency=CURRENCY,
        prices=prices,
        max_tip_amount=0,
        suggested_tip_amounts=[]
    )

async def pre_checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Проверка платежа."""
    query = update.pre_checkout_query
    await query.answer(ok=True)

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Успешная оплата и отправка подарка."""
    message = update.message
    user_id = message.from_user.id
    user_name = message.from_user.full_name
    
    # Проверяем на бан
    if user_id != ADMIN_ID and db.is_banned(user_id):
        return
    
    # Получаем информацию о покупке
    payload = message.successful_payment.invoice_payload
    parts = payload.split('_')
    gift_key = parts[1]
    
    if gift_key not in GIFTS_DICT:
        await message.reply_text("❌ Ошибка! Подарок не найден.")
        return
    
    gift = GIFTS_DICT[gift_key]
    price = gift['price']
    
    try:
        # Отправляем подарок
        await context.bot.send_gift(
            user_id=user_id,
            gift_id=gift['id'],
            text=f"🎁 Секретный подарок для тебя! ✨"
        )
        
        # Записываем покупку в статистику
        db.record_purchase(user_id, gift_key, price, gift['name'])
        
        # Получаем статистику
        stats = db.get_stats()
        
        text = (
            "╔══════════════════════════╗\n"
            "║    ✅ ПОКУПКА УСПЕШНА!   ║\n"
            "╚══════════════════════════╝\n\n"
            f"🎁 Подарок: {gift['name']}\n"
            f"💰 Потрачено: {price} ⭐\n\n"
            f"✨ Подарок уже в твоем профиле Telegram!\n\n"
            f"📊 Статистика бота:\n"
            f"• Всего продаж: {stats['total_sold']}\n"
            f"• Собрано звёзд: {stats['total_stars']} ⭐"
        )
        
        await message.reply_text(text)
        
        # Уведомление админу
        if user_id != ADMIN_ID:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"💰 НОВАЯ ПРОДАЖА!\n\n"
                     f"👤 {user_name}\n"
                     f"🎁 {gift['name']}\n"
                     f"⭐ {price}"
            )
        
    except Exception as e:
        logger.error(f"Ошибка отправки подарка: {e}")
        await message.reply_text("❌ Ошибка при отправке подарка. Попробуй позже.")

async def show_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает статистику."""
    query = update.callback_query
    await query.answer()
    
    # Проверяем на бан
    if query.from_user.id != ADMIN_ID and db.is_banned(query.from_user.id):
        await query.edit_message_text("⛔ ВЫ ЗАБЛОКИРОВАНЫ!")
        return
    
    stats = db.get_stats()
    
    text = (
        "╔══════════════════════════╗\n"
        "║    📊 СТАТИСТИКА БОТА    ║\n"
        "╚══════════════════════════╝\n\n"
        "👥 ПОЛЬЗОВАТЕЛИ:\n"
        f"• Всего: {stats['total_users']}\n"
        f"• Активных: {len([u for u in db.users.values() if u.get('purchases', 0) > 0])}\n\n"
        "💝 ПРОДАЖИ:\n"
        f"• Всего подарков: {stats['total_sold']}\n"
        f"• Собрано звёзд: {stats['total_stars']} ⭐\n\n"
        "📦 ПО КАТЕГОРИЯМ:\n"
        f"❤️ Сердце: {stats['gifts_sold'].get('gift_0', 0)}\n"
        f"💝 Мишка (ром): {stats['gifts_sold'].get('gift_1', 0)}\n"
        f"🎄 Ёлка: {stats['gifts_sold'].get('gift_2', 0)}\n"
        f"🧸 Мишка (нг): {stats['gifts_sold'].get('gift_3', 0)}"
    )
    
    keyboard = [[InlineKeyboardButton("🔙 НАЗАД В МЕНЮ", callback_data="back_to_menu")]]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает профиль пользователя."""
    query = update.callback_query
    await query.answer()
    
    # Проверяем на бан
    if query.from_user.id != ADMIN_ID and db.is_banned(query.from_user.id):
        await query.edit_message_text("⛔ ВЫ ЗАБЛОКИРОВАНЫ!")
        return
    
    user_id = query.from_user.id
    user_data = db.get_user_profile(user_id)
    
    if not user_data:
        await query.edit_message_text("❌ Профиль не найден!")
        return
    
    # Статистика рефералов
    referrals = user_data.get('referrals', [])
    earnings = user_data.get('referral_earnings', 0)
    
    text = (
        "╔══════════════════════════╗\n"
        "║    👤 МОЙ ПРОФИЛЬ       ║\n"
        "╚══════════════════════════╝\n\n"
        f"🆔 ID: {user_id}\n"
        f"👤 Имя: {user_data['first_name']}\n"
        f"📱 Username: @{user_data['username']}\n"
        f"📅 Регистрация: {user_data['registered_at'][:10]}\n\n"
        "📊 МОЯ СТАТИСТИКА:\n"
        f"• Куплено подарков: {user_data['purchases']}\n"
        f"• Потрачено звёзд: {user_data['total_spent']} ⭐\n"
        f"• 👥 Рефералов: {len(referrals)}\n"
        f"• 💰 Заработано: {earnings} ⭐\n\n"
        "🎁 ПОСЛЕДНИЕ ПОКУПКИ:\n"
    )
    
    # Последние покупки
    for purchase in user_data['purchased_gifts'][-3:]:
        text += f"• {purchase['gift']} — {purchase['price']}⭐\n"
    
    if not user_data['purchased_gifts']:
        text += "• Пока нет покупок\n"
    
    keyboard = [[InlineKeyboardButton("🔙 НАЗАД В МЕНЮ", callback_data="back_to_menu")]]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def about(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Информация о боте."""
    query = update.callback_query
    await query.answer()
    
    # Проверяем на бан
    if query.from_user.id != ADMIN_ID and db.is_banned(query.from_user.id):
        await query.edit_message_text("⛔ ВЫ ЗАБЛОКИРОВАНЫ!")
        return
    
    text = (
        "╔══════════════════════════╗\n"
        "║    💎 О БОТЕ            ║\n"
        "╚══════════════════════════╝\n\n"
        "🎁 СЕКРЕТНЫЕ ПОДАРКИ\n\n"
        "✨ ОСОБЕННОСТИ:\n"
        "• 4 эксклюзивных подарка\n"
        "• Все подарки по 50 ⭐\n"
        "• Мгновенная доставка\n"
        "• Реферальная система (5%)\n"
        "• Личный профиль\n\n"
        "🎯 КОЛЛЕКЦИИ:\n"
        "💝 Романтическая (2 подарка)\n"
        "🎄 Новогодняя (2 подарка)\n\n"
        "📦 КАК КУПИТЬ:\n"
        "1. Выбери подарок\n"
        "2. Оплати звездами\n"
        "3. Получи моментально\n\n"
        "👑 АДМИН: @Revet_y\n\n"
        "❄️ Спасибо что с нами! ❄️"
    )
    
    keyboard = [[InlineKeyboardButton("🔙 НАЗАД В МЕНЮ", callback_data="back_to_menu")]]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def back_to_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Возврат в главное меню."""
    query = update.callback_query
    await query.answer()
    
    # Проверяем на бан
    if query.from_user.id != ADMIN_ID and db.is_banned(query.from_user.id):
        await query.edit_message_text("⛔ ВЫ ЗАБЛОКИРОВАНЫ!")
        return
    
    user_id = query.from_user.id
    first_name = query.from_user.first_name
    stats = db.get_stats()
    
    text = (
        "╔══════════════════════════╗\n"
        "║    🎁 СЕКРЕТНЫЕ ПОДАРКИ   ║\n"
        "╚══════════════════════════╝\n\n"
        f"🌟 {first_name}, добро пожаловать! 🌟\n\n"
        "📊 СТАТИСТИКА БОТА:\n"
        f"• 👥 Пользователей: {stats['total_users']}\n"
        f"• 💝 Продано подарков: {stats['total_sold']}\n"
        f"• ⭐ Собрано звёзд: {stats['total_stars']}\n\n"
        "👇 Выбери действие:"
    )
    
    keyboard = [
        [InlineKeyboardButton("🎁 СМОТРЕТЬ ПОДАРКИ", callback_data="show_gifts")],
        [InlineKeyboardButton("📊 СТАТИСТИКА", callback_data="stats")],
        [InlineKeyboardButton("👤 МОЙ ПРОФИЛЬ", callback_data="profile")],
        [InlineKeyboardButton("🔗 РЕФЕРАЛЬНАЯ ССЫЛКА", callback_data="referral")],
        [InlineKeyboardButton("💎 О БОТЕ", callback_data="about")],
    ]
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

def main():
    """Запуск бота."""
    try:
        # Создаем request с таймаутами
        request = HTTPXRequest(
            connection_pool_size=CONNECTION_POOL_SIZE,
            connect_timeout=CONNECT_TIMEOUT,
            read_timeout=READ_TIMEOUT,
            write_timeout=WRITE_TIMEOUT,
        )
        
        # Создаем приложение
        application = Application.builder().token(BOT_TOKEN).request(request).build()

        # Обработчики команд
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("ban", ban_command))
        application.add_handler(CommandHandler("unban", unban_command))
        
        # Обработчики callback
        application.add_handler(CallbackQueryHandler(show_gifts, pattern="^show_gifts$"))
        application.add_handler(CallbackQueryHandler(show_stats, pattern="^stats$"))
        application.add_handler(CallbackQueryHandler(profile, pattern="^profile$"))
        application.add_handler(CallbackQueryHandler(referral, pattern="^referral$"))
        application.add_handler(CallbackQueryHandler(about, pattern="^about$"))
        application.add_handler(CallbackQueryHandler(back_to_menu, pattern="^back_to_menu$"))
        
        # Админ обработчики
        application.add_handler(CallbackQueryHandler(admin_ban_menu, pattern="^admin_ban_menu$"))
        application.add_handler(CallbackQueryHandler(admin_unban_menu, pattern="^admin_unban_menu$"))
        application.add_handler(CallbackQueryHandler(admin_list_users, pattern="^admin_list_users$"))
        application.add_handler(CallbackQueryHandler(admin_spam_log, pattern="^admin_spam_log$"))
        application.add_handler(CallbackQueryHandler(admin_back, pattern="^admin_back$"))
        
        # Обработчики покупок
        for i in range(len(GIFTS)):
            application.add_handler(CallbackQueryHandler(buy_gift, pattern=f"^buy_gift_{i}$"))
        
        application.add_handler(CallbackQueryHandler(confirm_payment, pattern="^confirm_payment$"))
        application.add_handler(PreCheckoutQueryHandler(pre_checkout))
        application.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))

        print("╔══════════════════════════╗")
        print("║   🎁 БОТ ЗАПУЩЕН!       ║")
        print("╚══════════════════════════╝")
        print(f"👑 Админ ID: {ADMIN_ID}")
        print(f"🎁 Подарков: {len(GIFTS)}")
        print("✅ Админ панель активна")
        print("✅ Реферальная система активна")
        print("✅ Анти-спам система активна")
        
        application.run_polling(
            drop_pending_updates=True,
            allowed_updates=['message', 'callback_query', 'pre_checkout_query']
        )
        
    except Exception as e:
        logger.error(f"Ошибка запуска: {e}")
        print(f"❌ Ошибка: {e}")

if __name__ == "__main__":
    main()