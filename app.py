import os
import json
import logging
import requests
from flask import Flask, request, send_file

app = Flask(__name__)

# Your specific token is used here as a fallback, but environment variables are safer!
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "8683567412:AAGPRddQht8SulMbHL3VdwkV0KA9Q281cl4")
HOST_URL = os.environ.get("HOST_URL", "https://your-app-name.onrender.com") # You will update this later
LOG_FILE = "run.jsonl"

def log_to_jsonl(log_data):
    """Saves the bot's actions to a file, one JSON object per line."""
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(log_data) + '\n')

def process_with_llm(question):
    """
    This is where your LLM figures out the answer.
    """
    # TODO: Connect your actual LLM (Gemini/OpenAI) here.
    # For now, it returns a dummy valid JSON object so the bot doesn't break.
    mock_llm_output = '{"state": "Assam"}' 
    return json.loads(mock_llm_output)

# 1. This makes your run.jsonl file public for grading
@app.route('/run.jsonl', methods=['GET'])
def get_logs():
    if not os.path.exists(LOG_FILE):
        open(LOG_FILE, 'w').close()
    return send_file(LOG_FILE, mimetype='application/jsonlines+json')

# 2. This listens for messages from Telegram
@app.route(f'/{TELEGRAM_TOKEN}', methods=['POST'])
def telegram_webhook():
    update = request.json
    
    if "message" in update and "text" in update["message"]:
        chat_id = update["message"]["chat"]["id"]
        user_question = update["message"]["text"]
        
        # Get answer and format exactly as requested by the grading instructions
        answer_json = process_with_llm(user_question)
        final_response = {
            "answer": answer_json,
            "log_url": f"{HOST_URL}/run.jsonl"
        }
        
        # Log it
        log_to_jsonl({"question": user_question, "final_response": final_response})
        
        # Reply to Telegram
        send_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(send_url, json={"chat_id": chat_id, "text": json.dumps(final_response)})
        
    return "OK", 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)