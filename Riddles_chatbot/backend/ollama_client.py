import os

import requests
from dotenv import load_dotenv


load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")


def generate_riddle(
    query,
    difficulty="Medium",
    category="General",
    conversation_history=None,
):
    if not query or not query.strip():
        raise ValueError("User message cannot be empty.")

    system_prompt = """
You are Riddle Bot, a friendly and intelligent riddle assistant.

Responsibilities:
1. Generate original riddles that match the requested difficulty and category.
2. Do not reveal the answer immediately.
3. Check user guesses fairly and accept correct answers with different wording.
4. Give polite hints that do not reveal the complete answer.
5. Use the conversation history to continue the current riddle.
Keep responses clear and concise.
""".strip()

    messages = [{"role": "system", "content": system_prompt}]

    if conversation_history:
        for message in conversation_history:
            role = message.get("role")
            content = message.get("content") or message.get("message")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

    messages.append({
        "role": "user",
        "content": (
            f"User message: {query}\n"
            f"Riddle difficulty: {difficulty}\n"
            f"Riddle category: {category}\n"
            "Respond according to the user's message and the conversation context."
        ),
    })

    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.7},
    }

    try:
        response = requests.post(
            f"{OLLAMA_URL.rstrip('/')}/api/chat",
            json=payload,
            timeout=120,
        )
        response.raise_for_status()
        result = response.json()
        chatbot_response = result.get("message", {}).get("content", "").strip()
        if not chatbot_response:
            raise RuntimeError("Ollama returned an empty response.")
        return chatbot_response
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Cannot connect to Ollama. Make sure Ollama is installed and running."
        )
    except requests.exceptions.Timeout:
        raise RuntimeError("Ollama took too long to respond. Please try again.")
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(f"Ollama API error: {error.response.text}")
    except requests.exceptions.RequestException as error:
        raise RuntimeError(f"Error communicating with Ollama: {error}")
