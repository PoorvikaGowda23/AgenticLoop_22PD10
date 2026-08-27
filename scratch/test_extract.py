import os
import json
from dotenv import load_dotenv
load_dotenv()
from groq import Groq

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
text = "Superconducting qubits experience decoherence due to environmental thermal noise, requiring fault-tolerant quantum error correction codes to maintain quantum state fidelity."
try:
    res = client.chat.completions.create(
        model="qwen/qwen3.6-27b",
        messages=[
            {"role": "system", "content": "You are a technical jargon extractor. Identify all specialized technical terms in user text. Return JSON: {\"terms\": [\"term1\", \"term2\"]}"},
            {"role": "user", "content": text}
        ],
        temperature=0.1,
        response_format={"type": "json_object"}
    )
    print("RESPONSE:", res.choices[0].message.content)
except Exception as e:
    print("ERROR:", type(e), e)
