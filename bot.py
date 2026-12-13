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

@bot.message_handler(commands=['start'])
def start(message):
    chat_history[message.chat.id] = []
    bot.send_message(message.chat.id, "Привет! Я умный AI-бот. Могу отвечать на вопросы, решать примеры по фото и рисовать картинки (напиши 'Нарисуй...').")

@bot.message_handler(content_types=['text'])
def chat_with_ai(message):
    text_lower = message.text.lower()
    
    # УМНАЯ ПРОВЕРКА: ищем слова, связанные с картинками
    image_keywords = ["нарисуй", "сгенерируй", "картинк", "фото", "изображени", "аватарк", "аватар", "арт", "пикч"]
    
    # Если в тексте есть запрос на картинку
    if any(keyword in text_lower for keyword in image_keywords):
        # Очищаем текст от слов-команд, чтобы нейросеть не рисовала их
        # Очищаем текст от команд
        prompt = message.text.lower()
        # Убираем только команды действия, чтобы они не попадали в картинку
        for word in ["нарисуй", "сгенерируй", "сделай", "создай", "покажи"]:
            prompt = prompt.replace(word, "").strip()
        
        # Если просят "другую", добавляем контекст
        if "другую" in prompt:
            prompt = prompt.replace("другую", "").strip()
            # Если после этого ничего не осталось, просим уточнить
            if len(prompt) < 3:
                bot.reply_to(message, "А что именно нарисовать? Напиши, например: 'Нарисуй другого кота'")
                return
        if len(prompt) > 2: # Если осталось хоть что-то для рисования
            draw_image(message, prompt)
            return
        else:
            bot.reply_to(message, "А что именно нарисовать? Напиши, например: 'Нарисуй кота'")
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
            model="qwen/qwen3.8-27b",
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

def draw_image(message, prompt):
    bot.send_chat_action(message.chat.id, 'upload_photo')
    try:
        encoded_prompt = urllib.parse.quote(prompt)
        image_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true&model=flux"
        
        response = requests.get(image_url, timeout=15)
        response.raise_for_status() 
        
        bot.send_photo(message.chat.id, response.content, caption=f"🎨 {prompt}")
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка при генерации: {e}")

print("Бот запущен...")
bot.infinity_polling()
