import os
import json
import traceback
import sys
import requests
from flask import Flask, request, send_file

app = Flask(__name__)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
AIPIPE_TOKEN = os.environ.get("AIPIPE_TOKEN") 
HOST_URL = os.environ.get("HOST_URL") 
LOG_FILE = "run.jsonl"

def log_to_jsonl(log_data):
    """Saves the bot's actions to a file, one JSON object per line."""
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(log_data) + '\n')

def process_with_llm(question):
    """Calls AI Pipe proxy using standard API formatting."""
    url = "https://aipipe.org/api/v1/chat/completions" # Updated to standard API proxy route
    
    headers = {
        "Authorization": f"Bearer {AIPIPE_TOKEN}", 
        "Content-Type": "application/json"
    }
    
    system_prompt = """
    You are an expert data analyst. The user will give you a data problem.
    You must calculate the answer and reply with ONLY a single JSON object representing the answer. 
    Do not use markdown formatting like ```json. Output raw JSON only.
    """
    
    payload = {
        "model": "google/gemini-2.5-flash",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question}
        ]
    }
    
    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status() 
        
        response_data = response.json()
        llm_output = response_data['choices'][0]['message']['content'].strip()
        
        if llm_output.startswith("```json"):
            llm_output = llm_output.replace("```json", "", 1)
        if llm_output.endswith("```"):
            llm_output = llm_output.rsplit("```", 1)[0]
            
        return json.loads(llm_output.strip())
        
    except Exception as e:
        # Broad catch to ensure the LLM function never crashes the whole server
        return {"error": f"LLM Processing failed: {str(e)}"}

@app.route('/', methods=['GET'])
def home():
    return "Bot is live and running.", 200

@app.route('/run.jsonl', methods=['GET'])
def get_logs():
    if not os.path.exists(LOG_FILE):
        open(LOG_FILE, 'w').close()
    return send_file(LOG_FILE, mimetype='application/jsonlines+json')

@app.route(f'/{TELEGRAM_TOKEN}', methods=['POST'])
def telegram_webhook():
    try:
        if not TELEGRAM_TOKEN:
            print("ERROR: TELEGRAM_TOKEN is not set in Render Environment Variables.", file=sys.stderr)
            return "Token Error", 200

        update = request.json
        
        if update and "message" in update and "text" in update["message"]:
            chat_id = update["message"]["chat"]["id"]
            user_question = update["message"]["text"]
            
            answer_json = process_with_llm(user_question)
            
            final_response = {
                "answer": answer_json,
                "log_url": f"{HOST_URL}/run.jsonl"
            }
            
            log_to_jsonl({"question": user_question, "final_response": final_response})
            
            send_url = f"[https://api.telegram.org/bot](https://api.telegram.org/bot){TELEGRAM_TOKEN}/sendMessage"
            requests.post(send_url, json={"chat_id": chat_id, "text": json.dumps(final_response)})
            
        return "OK", 200
        
    except Exception as e:
        # If ANYTHING crashes, print the exact trace to Render logs and return 200 to clear Telegram queue
        print(f"CRASH IN WEBHOOK: {e}", file=sys.stderr)
        traceback.print_exc()
        return "OK", 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
