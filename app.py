import os
import json
import traceback
import sys
import requests
from flask import Flask, request, send_file

app = Flask(__name__)

# Pulls strictly from Render Environment Variables
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
AIPIPE_TOKEN = os.environ.get("AIPIPE_TOKEN") 
HOST_URL = os.environ.get("HOST_URL") 
LOG_FILE = "run.jsonl"

def log_to_jsonl(log_data):
    """Saves the bot's actions to a file, one JSON object per line."""
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_data) + '\n')
    except Exception as e:
        print(f"Error writing to log: {e}", file=sys.stderr)

def process_with_llm(question):
    """Calls AI Pipe using the strict Gemini documentation structure."""
    
    api_base = "https://" + "aipipe.org"
    url = f"{api_base}/geminiv1beta/models/gemini-2.5-flash:generateContent"
    
    headers = {
        "Authorization": f"Bearer {AIPIPE_TOKEN}", 
        "Content-Type": "application/json"
    }
    
    prompt_text = f"""You are an expert data analyst. The user will give you a data problem.
You must calculate the answer and reply with ONLY a single JSON object representing the answer. 
Do not use markdown formatting like ```json. Output raw JSON only.

User Question: {question}"""
    
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt_text}
                ]
            }
        ]
    }
    
    try:
        print(f"Sending request to AI Pipe API...", file=sys.stderr)
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status() 
        
        response_data = response.json()
        llm_output = response_data['candidates'][0]['content']['parts'][0]['text'].strip()
        print(f"Received successful response from AI Pipe.", file=sys.stderr)
        
        # Clean up markdown if the LLM stubbornly adds it
        if llm_output.startswith("```json"):
            llm_output = llm_output.replace("```json", "", 1)
        if llm_output.endswith("```"):
            llm_output = llm_output.rsplit("```", 1)[0]
        if llm_output.startswith("```"):
            llm_output = llm_output.replace("```", "", 1)
            
        return json.loads(llm_output.strip())
        
    except Exception as e:
        print(f"AI Pipe Request Failed: {str(e)}", file=sys.stderr)
        if 'response' in locals():
            print(f"AI Pipe Error Body: {response.text}", file=sys.stderr)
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
            print("ERROR: TELEGRAM_TOKEN is missing.", file=sys.stderr)
            return "Token Error", 200

        update = request.json
        print(f"Received message from Telegram.", file=sys.stderr)
        
        if update and "message" in update and "text" in update["message"]:
            chat_id = update["message"]["chat"]["id"]
            user_question = update["message"]["text"]
            
            # Step 1: Get raw parsed JSON from AI Pipe
            raw_llm_json = process_with_llm(user_question)
            
            # Step 1.5: Fix the double-nesting bug
            # If the LLM tried to wrap the answer itself, we extract just the payload
            if isinstance(raw_llm_json, dict) and "answer" in raw_llm_json:
                actual_answer = raw_llm_json["answer"]
            else:
                actual_answer = raw_llm_json
            
            # Step 2: Format final response securely without double slashes
            safe_host = HOST_URL.rstrip('/') if HOST_URL else ""
            final_response = {
                "answer": actual_answer,
                "log_url": f"{safe_host}/run.jsonl"
            }
            
            # Step 3: Log it
            log_to_jsonl({"question": user_question, "final_response": final_response})
            
            # Step 4: Reply to Telegram
            tg_base = "https://" + "api.telegram.org/bot"
            send_url = f"{tg_base}{TELEGRAM_TOKEN}/sendMessage"
            
            req = requests.post(send_url, json={"chat_id": chat_id, "text": json.dumps(final_response)})
            print(f"Sent reply to Telegram. Status Code: {req.status_code}", file=sys.stderr)
            
        return "OK", 200
        
    except Exception as e:
        print(f"CRASH IN WEBHOOK: {e}", file=sys.stderr)
        traceback.print_exc()
        return "OK", 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
