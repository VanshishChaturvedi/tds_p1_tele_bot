import os
import json
import requests
from flask import Flask, request, send_file

app = Flask(__name__)

# Environment Variables
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "8683567412:AAGPRddQht8SulMbHL3VdwkV0KA9Q281cl4")
AIPIPE_TOKEN = os.environ.get("AIPIPE_TOKEN", "YOUR_AIPIPE_TOKEN") 
HOST_URL = os.environ.get("HOST_URL", "https://your-app-name.onrender.com") 
LOG_FILE = "run.jsonl"

def log_to_jsonl(log_data):
    """Saves the bot's actions to a file, one JSON object per line."""
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(log_data) + '\n')

def process_with_llm(question):
    """
    Calls the AI Pipe proxy using standard API formatting to solve the problem.
    """
    # Using the AI Pipe OpenRouter endpoint
    url = "https://aipipe.org/openrouter/v1/chat/completions" 
    
    headers = {
        "Authorization": f"Bearer {AIPIPE_TOKEN}", #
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
        
        # Extract the text content from the proxy's response
        response_data = response.json()
        llm_output = response_data['choices'][0]['message']['content'].strip()
        
        # Remove any stray markdown code blocks the LLM might stubbornly include
        if llm_output.startswith("```json"):
            llm_output = llm_output.replace("```json", "", 1)
        if llm_output.endswith("```"):
            llm_output = llm_output.rsplit("```", 1)[0]
            
        # Parse it into a dictionary to ensure it is valid JSON
        return json.loads(llm_output.strip())
        
    except requests.exceptions.RequestException as e:
        return {"error": f"API Request failed: {str(e)}"}
    except json.JSONDecodeError:
        return {"error": "LLM did not return valid JSON. Output was: " + llm_output}
    except KeyError:
        return {"error": "Unexpected API response structure."}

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
        send_url = f"[https://api.telegram.org/bot](https://api.telegram.org/bot){TELEGRAM_TOKEN}/sendMessage"
        requests.post(send_url, json={"chat_id": chat_id, "text": json.dumps(final_response)})
        
    return "OK", 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
