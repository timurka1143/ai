import telebot
from openai import OpenAI
import base64
import os
import requests
import io
import time

TOKEN = os.environ.get('TELEGRAM_TOKEN')
GROQ_KEY = os.environ.get('GROQ_API_KEY')
HF_TOKEN = os.environ.get('HF_TOKEN') 

bot = telebot.TeleBot(TOKEN)
client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=GROQ_KEY)

chat_history = {}
def get_history(chat_id):
    if chat_id not in chat_history: chat_history[chat_id] = []
    return chat_history[chat_id]
def update_history(chat_id, role, text):
    history = get_history(chat_id)
    history.append({"role": role, "content": text})
    if len(history) > 10: chat_history[chat_id] = history[-10:]

@bot.message_handler(commands=['start'])
def start(message):
    chat_history[message.chat.id] = []
    bot.send_message(message.chat.id, "Привет! Я AI-бот. Могу общаться, решать фото и рисовать. Напиши 'Нарисуй машину'.")

@bot.message_handler(content_types=['text'])
def chat_with_ai(message):
    text_lower = message.text.lower()
    image_triggers = ["нарисуй", "сгенерируй", "сделай", "создай", "покажи", "фото", "картинк", "изображени", "аватарк", "арт", "пикч"]
    
    if any(trigger in text_lower for trigger in image_triggers):
        clean_words = ["нарисуй", "сгенерируй", "сделай", "создай", "покажи", "фото", "картинку", "изображение", "аватарку", "арт", "пикчу"]
        prompt = message.text.lower()
        for word in clean_words: prompt = prompt.replace(word, "")
        prompt = prompt.strip()
        
        if len(prompt) < 3:
            bot.reply_to(message, "А что именно нарисовать? Напиши: 'Нарисуй машину'")
            return
        draw_image(message, prompt)
        return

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
            messages=[{"role": "user", "content": [{"type": "text", "text": "Реши этот пример с картинки. Напиши подробное решение."}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}]}],
            max_tokens=1500
        )
        bot.reply_to(message, response.choices[0].message.content)
    except Exception as e:
        bot.reply_to(message, f"Ошибка фото: {e}")

def draw_image(message, prompt):
    bot.send_chat_action(message.chat.id, 'upload_photo')
    try:
        trans = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": f"Translate to English for image generation. Output ONLY English text: {prompt}"}],
            max_tokens=50
        )
        english_prompt = trans.choices[0].message.content.strip()

        api_url = "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"
        headers = {"Authorization": f"Bearer {HF_TOKEN}"}
        payload = {"inputs": english_prompt, "parameters": {"width": 1024, "height": 1024}}

        response = requests.post(api_url, headers=headers, json=payload, timeout=60)
        
        if response.status_code == 503:
            bot.reply_to(message, "Модель просыпается, подожди 20 секунд...")
            time.sleep(20)
            response = requests.post(api_url, headers=headers, json=payload, timeout=60)

        response.raise_for_status()
        
        photo = io.BytesIO(response.content)
        photo.name = 'image.png'
        bot.send_photo(message.chat.id, photo, caption=f"🎨 {prompt}")

    except Exception as e:
        bot.reply_to(message, f"Ошибка генерации: {e}")

print("Бот с FLUX запущен...")
bot.infinity_polling()
