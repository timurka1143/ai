import telebot
from openai import OpenAI
import base64
import os

TOKEN = os.environ.get('TELEGRAM_TOKEN')
GROQ_KEY = os.environ.get('GROQ_API_KEY')

bot = telebot.TeleBot(TOKEN)
client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=GROQ_KEY)

# --- БЛОК ПАМЯТИ ---
# Здесь мы храним историю для каждого пользователя (ключ - ID чата)
# Формат: {12345: [{'role': 'user', 'content': 'Привет'}, {'role': 'assistant', 'content': 'Здравствуй'}]}
chat_history = {}

def get_history(chat_id):
    if chat_id not in chat_history:
        chat_history[chat_id] = []
    return chat_history[chat_id]

def update_history(chat_id, role, text):
    history = get_history(chat_id)
    history.append({"role": role, "content": text})
    # Ограничиваем память последними 10 сообщениями (5 вопросов и 5 ответов), 
    # чтобы не превышать лимиты Groq и не тратить токены впустую
    if len(history) > 10:
        chat_history[chat_id] = history[-10:]
# -------------------

@bot.message_handler(commands=['start'])
def start(message):
    # При команде /start очищаем память, чтобы начать с чистого листа
    chat_history[message.chat.id] = []
    bot.send_message(message.chat.id, "Привет! Я умный AI-бот. Теперь я запоминаю контекст нашего разговора. О чем поговорим?")

@bot.message_handler(content_types=['text'])
def chat_with_ai(message):
    bot.send_chat_action(message.chat.id, 'typing')
    
    # 1. Сохраняем сообщение пользователя в историю
    update_history(message.chat.id, "user", message.text)
    
    try:
        # 2. Отправляем нейросети ВСЮ историю диалога
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=get_history(message.chat.id),
            max_tokens=1024
        )
        
        answer = response.choices[0].message.content
        
        # 3. Сохраняем ответ бота в историю, чтобы он помнил, что сам сказал
        update_history(message.chat.id, "assistant", answer)
        
        bot.reply_to(message, answer)
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    bot.send_chat_action(message.chat.id, 'typing')
    try:
        file_info = bot.get_file(message.photo[-1].file_id)
        downloaded_file = bot.download_file(file_info.file_path)
        base64_image = base64.b64encode(downloaded_file).decode('utf-8')
        
        # Для фото мы не отправляем историю, чтобы не перегружать запрос, 
        # а просто добавляем картинку к текущему вопросу
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b", # Или можешь использовать модель, которая точно видит фото
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Реши пример или опиши картинку."},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
                    ]
                }
            ],
            max_tokens=1024
        )
        bot.reply_to(message, response.choices[0].message.content)
    except Exception as e:
        bot.reply_to(message, f"Ошибка фото: {e}")

print("Бот с памятью запущен...")
bot.infinity_polling()
