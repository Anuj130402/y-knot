import os
import json
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import google.generativeai as genai

app = FastAPI()

# 1. ALLOW NETLIFY TO TALK TO THIS BACKEND
# Replace with your actual Netlify URL once deployed
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://yknot.app/", "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. CONFIGURE GEMINI (Using Environment Variable for Security)
genai.configure(api_key=os.environ.get("AIzaSyAt-Elu9j7JqS29orlMc-ZD5UKNaX8dxCE"))
model = genai.GenerativeModel('gemini-1.5-flash')

@app.post("/analyze")
async def analyze_logic(request: Request):
    data = await request.json()
    user_input = data.get("logic_text")
    problem = data.get("problem")

    prompt = f"""
    Analyze this guesstimate as a McKinsey Partner:
    Problem: {problem}
    User Logic: {user_input}

    Return ONLY a raw JSON object:
    {{
        "logic_score": 0-10,
        "critique": "Feedback on MECE and assumptions",
        "estimated_range": "e.g. 2.1M - 2.5M",
        "real_world_value": "true_value"
    }}
    """
    response = model.generate_content(prompt)
    clean_json = response.text.replace("```json", "").replace("```", "").strip()
    return json.loads(clean_json)