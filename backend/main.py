"""
Y-Knot AI Backend (FastAPI + LangGraph + Gemini)
------------------------------------------------
Powers:
  - GET  /health                    -> Warm-up & uptime check (avoids Render cold-start surprises)
  - GET  /problems                  -> Curated Guesstimate Problem Bank + India Anchor Data Vault
  - POST /analyze                   -> 3-Node LangGraph One-Shot Guesstimator Agent
  - POST /mock-interview-feedback   -> LangChain B-School Panelist Feedback for Interview Vault Mock PI
"""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from guesstimate_data import ANCHOR_FACTS, GUESSTIMATE_PROBLEMS
from guesstimator_agent import (
    DEFAULT_GEMINI_MODEL,
    evaluate_mock_pi_answer,
    get_model_chain,
    run_guesstimate_audit,
)

app = FastAPI(title="Y-Knot AI Backend", version="5.0.0")

# ---------------------------------------------------------------------------
# 1. CORS Configuration (Fixed: NO trailing slash on https://yknot.app!)
# ---------------------------------------------------------------------------
DEFAULT_ORIGINS = [
    "https://yknot.app",
    "https://www.yknot.app",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
extra_origins = [
    o.strip().rstrip("/")
    for o in os.environ.get("ALLOWED_ORIGINS", "").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(DEFAULT_ORIGINS + extra_origins)),
    allow_origin_regex=r"^https://([a-z0-9-]+\.)?netlify\.app$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# 2. Simple Sliding-Window IP Rate Limiter (Protects Gemini API Quota)
# ---------------------------------------------------------------------------
RATE_LIMIT_MAX_REQUESTS = int(os.environ.get("RATE_LIMIT_PER_HOUR", "30"))
RATE_LIMIT_WINDOW_SEC = 3600
_ip_hits: Dict[str, Deque[float]] = defaultdict(deque)


def check_rate_limit(request: Request) -> None:
    forwarded = request.headers.get("x-forwarded-for", "")
    client_ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    now = time.time()
    bucket = _ip_hits[client_ip]
    while bucket and (now - bucket[0]) > RATE_LIMIT_WINDOW_SEC:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_MAX_REQUESTS:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded ({RATE_LIMIT_MAX_REQUESTS} AI audits/hour). Please try again shortly.",
        )
    bucket.append(now)


# ---------------------------------------------------------------------------
# 3. Request Schemas
# ---------------------------------------------------------------------------
class AnalyzeRequest(BaseModel):
    problem: str = Field(..., min_length=5, max_length=500)
    logic_text: str = Field(..., min_length=5, max_length=8000)
    problem_id: Optional[str] = Field(default=None, max_length=100)


class MockPIRequest(BaseModel):
    school: str = Field(..., min_length=2, max_length=100)
    question: str = Field(..., min_length=5, max_length=1000)
    user_answer: str = Field(..., min_length=1, max_length=5000)
    candidate_profile: Optional[str] = Field(default="", max_length=500)


# ---------------------------------------------------------------------------
# 4. Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": "yknot-ai-backend",
        "engine": "langgraph",
        "model": DEFAULT_GEMINI_MODEL,
        "fallback_models": get_model_chain(),
        "api_key_configured": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
    }


@app.get("/problems")
async def get_problems():
    # Return public fields (hide internal benchmark bounds so users can't peek before submitting!)
    public_problems = [
        {
            "id": p["id"],
            "title": p["title"],
            "category": p["category"],
            "difficulty": p["difficulty"],
            "approach_hint": p["approach_hint"],
        }
        for p in GUESSTIMATE_PROBLEMS
    ]
    return {"problems": public_problems, "anchor_facts": ANCHOR_FACTS}


@app.post("/analyze")
async def analyze_logic(payload: AnalyzeRequest, request: Request):
    check_rate_limit(request)
    try:
        return run_guesstimate_audit(
            problem=payload.problem,
            logic_text=payload.logic_text,
            problem_id=payload.problem_id,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"AI evaluation failed: {exc}")


@app.post("/mock-interview-feedback")
async def mock_interview_feedback(payload: MockPIRequest, request: Request):
    check_rate_limit(request)
    try:
        return evaluate_mock_pi_answer(
            school=payload.school,
            question=payload.question,
            user_answer=payload.user_answer,
            candidate_profile=payload.candidate_profile or "",
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Mock PI feedback failed: {exc}")
