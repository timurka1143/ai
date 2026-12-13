import telebot
from openai import OpenAI
import base64
import os
import requests
import urllib.parse

TOKEN = os.environ.get('TELEGRAM_TOKEN')
GROQ_KEY = os.environ.get('GROQ_API_KEY')

bot = telebot.TeleBot(TOKEN)
client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=GROQ_KEY)

# --- БЛОК ПАМЯТИ ---
chat_history = {}

def get_history(chat_id):
    if chat_id not in chat_history:
        chat_history[chat_id] = []
    return chat_history[chat_id]

def update_history(chat_id, role, text):
    history = get_history(chat_id)
    history.append({"role": role, "content": text})
    if len(history) > 10:
        chat_history[chat_id] = history[-10:]
# -------------------

@bot.message_handler(commands=['start'])
def start(message):
    chat_history[message.chat.id] = []
    bot.send_message(message.chat.id, "Привет! Я умный AI-бот. Просто напиши 'Нарисуй кота' или задай любой вопрос.")

@bot.message_handler(commands=['imagine'])
def generate_image_command(message):
    # Берем текст после команды /imagine
    prompt = message.text.replace('/imagine', '').strip()
    if not prompt:
        bot.reply_to(message, "Напиши, что нарисовать. Например: /imagine кот в космосе")
        return
    draw_image(message, prompt)

@bot.message_handler(content_types=['text'])
def chat_with_ai(message):
    text_lower = message.text.lower()
    
    # Проверяем, не просит ли пользователь нарисовать картинку
    if any(word in text_lower for word in ["нарисуй", "сгенерируй", "сделай фото", "создай картинку"]):
        # Отрезаем первое слово (например, "нарисуй") и оставляем только описание
        # Это нужно, чтобы нейросеть не рисовала слово "нарисуй" на картинке
        prompt = message.text
        for word in ["нарисуй", "сгенерируй", "сделай фото", "создай картинку"]:
            prompt = prompt.lower().replace(word, "").strip()
        
        if prompt:
            draw_image(message, prompt)
            return
        else:
            bot.reply_to(message, "А что именно нарисовать? Напиши: 'Нарисуй закат'")
            return

    # Если это обычный текст, идем в нейросеть (с памятью)
    bot.send_chat_action(message.chat.id, 'typing')
    update_history(message.chat.id, "user", message.text)
    
    try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=get_history(message.chat.id),
            max_tokens=1024
        )
        answer = response.choices[0].message.content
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
        
        response = client.chat.completions.create(
            model="qwen/qwen3.8-27b", # Модель для распознавания фото
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Реши этот пример с картинки. Напиши подробное пошаговое решение и ответ."},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
                    ]
                }
            ],
            max_tokens=1500
        )
        bot.reply_to(message, response.choices[0].message.content)
    except Exception as e:
        bot.reply_to(message, f"Ошибка фото: {e}")

# Функция для генерации картинок (вынесена отдельно, чтобы не дублировать код)
def draw_image(message, prompt):
    bot.send_chat_action(message.chat.id, 'upload_photo')
    try:
        encoded_prompt = urllib.parse.quote(prompt)
        image_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true"
        
        # Бот сам скачивает картинку (ждет, пока она сгенерируется)
        response = requests.get(image_url, timeout=10)
        response.raise_for_status() 
        
        # И отправляет её как файл, а не как ссылку
        bot.send_photo(message.chat.id, response.content, caption=f"🎨 {prompt}")
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка при генерации: {e}")
