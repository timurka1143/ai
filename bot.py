import telebot
from openai import OpenAI
import base64
import os
import requests
import io
import urllib.parse
import json
from duckduckgo_search import DDGS

TOKEN = os.environ.get('TELEGRAM_TOKEN')
GROQ_KEY = os.environ.get('GROQ_API_KEY')

bot = telebot.TeleBot(TOKEN)
client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=GROQ_KEY)

# --- ПАМЯТЬ ---
chat_history = {}
def get_history(chat_id):
    if chat_id not in chat_history: chat_history[chat_id] = []
    return chat_history[chat_id]
def update_history(chat_id, role, text, tool_calls=None):
    history = get_history(chat_id)
    msg = {"role": role, "content": text}
    if tool_calls:
        msg["tool_calls"] = tool_calls
    history.append(msg)
    if len(history) > 10: chat_history[chat_id] = history[-10:]

# --- ИНСТРУМЕНТ: ПОИСК В ИНТЕРНЕТЕ ---
def search_web(query: str) -> str:
    try:
        with DDGS() as ddgs:
            results = [r['body'] for r in ddgs.text(query, max_results=3)]
        if not results:
            return "Ничего не найдено."
        return "\n".join(results)
    except Exception as e:
        return f"Ошибка поиска: {e}"

# --- ОПИСАНИЕ ИНСТРУМЕНТОВ ---
tools = [
    {
        "type": "function",
        "function": {
            "name": "search_web",
            "description": "Ищет актуальную информацию в интернете. Используй, если нужны свежие данные: погода, курсы, новости, цены, события.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Поисковый запрос на русском или английском языке",
                    }
                },
                "required": ["query"],
            },
        },
    }
]

@bot.message_handler(commands=['start'])
def start(message):
    chat_history[message.chat.id] = []
    bot.send_message(message.chat.id, "Привет! Я AI-бот. Могу общаться, решать фото, рисовать и искать в интернете. Просто спроси меня о чем угодно!")

@bot.message_handler(content_types=['text'])
def chat_with_ai(message):
    text_lower = message.text.lower()
    
    # 1. Проверка на картинки
    image_triggers = ["нарисуй", "сгенерируй", "сделай", "создай", "покажи", "фото", "картинк", "изображени", "аватарк", "арт", "пикч"]
    if any(trigger in text_lower for trigger in image_triggers):
        clean_words = ["нарисуй", "сгенерируй", "сделай", "создай", "покажи", "фото", "картинку", "изображение", "аватарку", "арт", "пикчу"]
        prompt = message.text.lower()
        for word in clean_words: prompt = prompt.replace(word, "")
        prompt = prompt.strip()
        if len(prompt) < 3:
            bot.reply_to(message, "А что именно нарисовать?")
            return
        draw_image(message, prompt)
        return

    # 2. УМНЫЙ ЧАТ С ИСПОЛЬЗОВАНИЕМ ИНСТРУМЕНТОВ
    bot.send_chat_action(message.chat.id, 'typing')
    update_history(message.chat.id, "user", message.text)
    
    try:
        # Первый запрос: даем свободу выбора (auto), но добавляем подсказку в системный промпт
        messages = get_history(message.chat.id)
        messages.insert(0, {
            "role": "system", 
            "content": "Ты — умный ассистент. Если пользователь спрашивает о погоде, курсах, новостях или других свежих данных, ОБЯЗАТЕЛЬНО используй инструмент search_web. Если вопрос простой (приветствие, стихи, факты из истории), отвечай сам, без инструментов."
        })
        
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=messages,
            tools=tools,
            tool_choice="auto",  # <--- Отдаем выбор модели
            max_tokens=1024
        )
        
        response_message = response.choices[0].message
        
        # Если нейросеть решила вызвать поиск
        if response_message.tool_calls:
            update_history(message.chat.id, "assistant", response_message.content, response_message.tool_calls)
            
            for tool_call in response_message.tool_calls:
                if tool_call.function.name == "search_web":
                    args = json.loads(tool_call.function.arguments)
                    query = args.get("query", "")
                    search_result = search_web(query)
                    
                    get_history(message.chat.id).append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": "search_web",
                        "content": search_result
                    })
            
            # Второй запрос: формулируем ответ на основе поиска (без инструментов!)
            second_response = client.chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=get_history(message.chat.id),
                max_tokens=1024
            )
            final_answer = second_response.choices[0].message.content
            update_history(message.chat.id, "assistant", final_answer)
            bot.reply_to(message, final_answer)
            
        else:
            # Если поиск не нужен, просто отвечаем
            answer = response_message.content
            update_history(message.chat.id, "assistant", answer)
            bot.reply_to(message, answer)
            
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")
            
            # Второй запрос к нейросети, чтобы она осмыслила результаты поиска
            # ВАЖНО: убираем tools, чтобы модель не пыталась снова вызвать поиск
            second_response = client.chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=get_history(message.chat.id),
                max_tokens=1024
            )
            final_answer = second_response.choices[0].message.content
            update_history(message.chat.id, "assistant", final_answer)
            bot.reply_to(message, final_answer)
            
        else:
            # Если инструменты не нужны, просто отвечаем
            answer = response_message.content
            update_history(message.chat.id, "assistant", answer)
            bot.reply_to(message, answer)
            
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")
        
        if response_message.tool_calls:
            update_history(message.chat.id, "assistant", response_message.content, response_message.tool_calls)
            
            for tool_call in response_message.tool_calls:
                if tool_call.function.name == "search_web":
                    args = json.loads(tool_call.function.arguments)
                    query = args.get("query", "")
                    search_result = search_web(query)
                    
                    get_history(message.chat.id).append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": "search_web",
                    "content": search_result
                    })
            
            second_response = client.chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=get_history(message.chat.id),
                max_tokens=1024
            )
            final_answer = second_response.choices[0].message.content
            update_history(message.chat.id, "assistant", final_answer)
            bot.reply_to(message, final_answer)
            
        else:
            answer = response_message.content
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
        encoded_prompt = urllib.parse.quote(prompt)
        image_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true"
        response = requests.get(image_url, timeout=15)
        if response.status_code == 200:
            bot.send_photo(message.chat.id, response.content, caption=f"🎨 {prompt}")
        else:
            bot.reply_to(message, "Сервер картинок перегружен.")
    except Exception as e:
        bot.reply_to(message, f"Ошибка генерации: {e}")

print("Умный бот с Tool Calling запущен...")
bot.infinity_polling()
