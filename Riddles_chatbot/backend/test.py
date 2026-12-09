import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.ollama_client import generate_riddle

print("AI RIDDLES CHATBOT")
print("------------------")

riddle = generate_riddle(
    query="Give me an easy riddle",
    difficulty="Easy",
    category="General",
)

print("\n Generated Riddle: ")
print(riddle)