"""
LangGraph Editorial Agent for "The B-School Daily" (Y-Knot)
===========================================================

Matches the exact 5-card structure of `mm.html`:
  Card 1: The Lead Story (Hero Number + What + 3 Data-Backed Business Implications)
  Card 2: Market & Corporate Pulse (5 Live Market Tiles + 5 India Economy/Corporate Items)
  Card 3: Global & Tech Watch (8 Numbered Global Business / AI / Tech Stories)
  Card 4: Geopolitical Outlook (5 Numbered Geopolitics / Trade Stories)
  Card 5: The Data Point (1 Unforgettable Macro/Business Hero Number + Context)

Architecture (LangGraph StateGraph):
  START
    -> curate_stories        (Fast `gemini-3.5-flash-lite` picks top MBA GDPI stories by ID)
    -> write_edition         (`gemini-4-hydrogen` with automatic failover writes strict JSON)
    -> ground_and_verify     (Deterministic Python node binds verified URLs & real market indices)
  END
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple, Type, TypedDict, TypeVar

from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

DEFAULT_EDITORIAL_MODEL = os.environ.get("NEWSLETTER_GEMINI_MODEL", "gemini-4-hydrogen")
FALLBACK_MODELS = [
    m.strip()
    for m in os.environ.get(
        "GEMINI_FALLBACK_MODELS",
        "gemini-4-hydrogen,gemini-3.5-flash-lite,gemini-3.1-flash-lite",
    ).split(",")
    if m.strip()
]

TModel = TypeVar("TModel", bound=BaseModel)


# ---------------------------------------------------------------------------
# Strict Pydantic Schemas matching `mm.html`
# ---------------------------------------------------------------------------

class CuratedSelection(BaseModel):
    lead_story_ids: List[int] = Field(
        description="1-3 article_ids that together form the single strongest India/Global macro Lead Story."
    )
    market_pulse_ids: List[int] = Field(
        description="Exactly 5 distinct article_ids for India Economy, Corporate, Fintech, and Startups."
    )
    global_tech_ids: List[int] = Field(
        description="6 to 8 distinct article_ids for Global Business, AI, Tech, Pharma, and Deals."
    )
    geopolitics_ids: List[int] = Field(
        description="5 distinct article_ids for Geopolitics, Trade Wars, Diplomacy, and Security."
    )


class LeadImplication(BaseModel):
    metric: str = Field(
        description="Short right-aligned standout metric (max 8 chars, e.g. '6.5%', '$27.4B', '25 bps', '₹1.8L Cr')."
    )
    headline: str = Field(description="Punchy 4-8 word bold sub-headline.")
    detail: str = Field(description="2-3 crisp sentences explaining business/industry implications.")
    source_id: Optional[int] = Field(default=None, description="Matching article_id from the curated list.")


class LeadStory(BaseModel):
    subtitle: str = Field(description="Sharp editorial headline for Card 1.")
    hero_number: str = Field(description="Single bold centerpiece stat (max 9 chars, e.g. '6.8%', '$4.1T', '–0.58%').")
    development_what: str = Field(
        description="One crisp 4-5 sentence analytical paragraph explaining what happened and the macro context."
    )
    implications: List[LeadImplication] = Field(
        description="Exactly 3 data-backed business implication bullets (Why it Matters)."
    )


class CorporatePulseItem(BaseModel):
    headline: str = Field(description="Concise news headline (e.g. 'UPI Crosses 16 Bn Monthly Transactions').")
    body: str = Field(description="2 concise factual sentences with key data points.")
    highlight_metric: str = Field(
        description="Exact number/phrase inside `body` to style in bold blue highlight (e.g. '$27.35 billion' or '46%')."
    )
    bigger_picture: str = Field(
        description="1-2 sentence MBA GDPI takeaway explaining strategic/economic significance."
    )
    source_id: int = Field(description="Exact article_id from the fetched articles.")


class NumberedStoryItem(BaseModel):
    headline: str = Field(description="Crisp editorial headline.")
    summary: str = Field(description="1-2 tight factual sentences.")
    bigger_picture: str = Field(
        description="1-2 sentence GDPI strategic implication ('The Bigger Picture')."
    )
    source_id: int = Field(description="Exact article_id from the fetched articles.")


class DataPointCard(BaseModel):
    hero_number: str = Field(description="One unforgettable standalone stat from today's news (max 9 chars, e.g. '1.55%', '$500M', '8.9B').")
    context: str = Field(description="1-2 crisp sentences explaining why this stat matters for B-school interviews.")


class NewsletterEdition(BaseModel):
    lead_story: LeadStory
    market_corporate_pulse: List[CorporatePulseItem] = Field(description="Exactly 5 India Economy & Corporate items.")
    global_tech_watch: List[NumberedStoryItem] = Field(description="6 to 8 Global Business & Tech items.")
    geopolitical_outlook: List[NumberedStoryItem] = Field(description="Exactly 5 Geopolitical Outlook items.")
    data_point: DataPointCard


# ---------------------------------------------------------------------------
# Resilient Gemini Structured Output Invocation (503/429 Auto-Failover)
# ---------------------------------------------------------------------------

def _is_transient(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(
        tok in msg
        for tok in ("503", "UNAVAILABLE", "HIGH DEMAND", "429", "RESOURCE_EXHAUSTED", "TIMEOUT", "DEADLINE", "500")
    )


def _invoke_structured(
    schema: Type[TModel],
    messages: List[Tuple[str, str]],
    model_chain: List[str],
) -> Tuple[TModel, str]:
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY environment variable.")

    errors: List[str] = []
    for model_name in list(dict.fromkeys(model_chain)):
        for attempt in range(2):
            try:
                llm = ChatGoogleGenerativeAI(
                    model=model_name,
                    google_api_key=api_key,
                    max_retries=0,
                    timeout=55,
                ).with_structured_output(schema)
                res = llm.invoke(messages)
                if res is None:
                    raise ValueError(f"{model_name} returned empty output")
                return res, model_name
            except Exception as exc:
                errors.append(f"{model_name}#{attempt + 1}: {exc}")
                if _is_transient(exc):
                    if attempt == 0:
                        time.sleep(1.5)
                        continue
                    break
                raise

    raise RuntimeError(f"All Gemini models failed: {' | '.join(errors[-3:])}")


# ---------------------------------------------------------------------------
# LangGraph State & Nodes
# ---------------------------------------------------------------------------

class NewsletterState(TypedDict):
    edition_date: str
    market_indices: List[Dict[str, Any]]
    raw_articles: List[Dict[str, Any]]
    curated: Optional[CuratedSelection]
    edition: Optional[NewsletterEdition]
    final_payload: Optional[Dict[str, Any]]
    model_used: str


def curate_stories_node(state: NewsletterState) -> Dict[str, Any]:
    """Node 1: Select the highest-signal MBA GDPI stories without overlap."""
    compact_feed = [
        {
            "id": a["article_id"],
            "bucket": a["bucket"],
            "source": a["source"],
            "title": a["title"],
            "snippet": a["summary"][:200],
        }
        for a in state["raw_articles"]
    ]

    system_prompt = (
        "You are the Managing Editor of 'The B-School Daily' (Y-Knot), a briefing read by "
        "MBA aspirants preparing for IIM, XLRI, SPJIMR, and consulting GDPIs.\n"
        "From the fetched news feed, pick the highest-impact, non-overlapping stories by integer `id`:\n"
        "- Prioritize macro indicators (RBI, inflation, GDP, trade, rupee, tariffs), major M&A/funding, "
        "UPI/fintech, semiconductors/AI, energy, and strategic geopolitics.\n"
        "- Skip celebrity gossip, local crime, stock-tip clickbait, and sports scores.\n"
        "- Do NOT repeat the same story across sections."
    )
    human_prompt = f"DATE: {state['edition_date']}\n\nARTICLES:\n{json.dumps(compact_feed, ensure_ascii=False)}"

    fast_chain = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", DEFAULT_EDITORIAL_MODEL, *FALLBACK_MODELS]
    curated, used = _invoke_structured(
        CuratedSelection,
        [("system", system_prompt), ("human", human_prompt)],
        model_chain=fast_chain,
    )
    return {"curated": curated, "model_used": used}


def write_edition_node(state: NewsletterState) -> Dict[str, Any]:
    """Node 2: Write the full 5-card B-School Daily edition strictly grounded in curated articles."""
    curated = state["curated"]
    by_id = {a["article_id"]: a for a in state["raw_articles"]}

    selected_ids = []
    if curated:
        selected_ids.extend(curated.lead_story_ids)
        selected_ids.extend(curated.market_pulse_ids)
        selected_ids.extend(curated.global_tech_ids)
        selected_ids.extend(curated.geopolitics_ids)

    selected_articles = [by_id[i] for i in dict.fromkeys(selected_ids) if i in by_id]
    # Fallback if curation returned too few valid IDs
    if len(selected_articles) < 14:
        selected_articles = state["raw_articles"][:30]

    system_prompt = (
        "You are the Chief Editor of 'The B-School Daily' by Y-Knot.\n"
        "Write today's edition strictly in the crisp, data-centric, fact-driven style of top MBA GDPI briefings:\n"
        "1. Lead Story: Pick the single most consequential macro/business development. Provide a bold `hero_number`, "
        "a sharp 4-5 sentence 'What' paragraph, and 3 data-backed 'Why it Matters' implications.\n"
        "2. Market & Corporate Pulse: Exactly 5 India economy/corporate/startup items. Include concrete numbers and "
        "set `highlight_metric` to an exact substring appearing in `body`. End each with a sharp 'The Bigger Picture' GDPI takeaway.\n"
        "3. Global & Tech Watch: 7-8 global business, AI, tech, VC, energy, or pharma stories with 'The Bigger Picture'.\n"
        "4. Geopolitical Outlook: 5 geopolitics, trade, defense, or diplomacy stories with 'The Bigger Picture'.\n"
        "5. The Data Point: 1 unforgettable standalone macro/business figure from today's stories.\n\n"
        "CRITICAL GROUNDING RULES:\n"
        "- Use ONLY facts and numbers present in the supplied articles or market snapshot — NEVER invent statistics.\n"
        "- Every `source_id` MUST be an exact integer `article_id` from the supplied articles.\n"
        "- Keep hero numbers & implication metrics ultra-short (e.g. '6.5%', '$2.1B', '–0.4%', '₹12k Cr') so they fit cleanly in visual cards."
    )

    human_prompt = (
        f"EDITION DATE: {state['edition_date']}\n\n"
        f"LIVE MARKET INDICES:\n{json.dumps(state['market_indices'], ensure_ascii=False)}\n\n"
        f"CURATED SOURCE ARTICLES:\n{json.dumps(selected_articles, ensure_ascii=False)}"
    )

    writer_chain = [DEFAULT_EDITORIAL_MODEL, *FALLBACK_MODELS]
    edition, used = _invoke_structured(
        NewsletterEdition,
        [("system", system_prompt), ("human", human_prompt)],
        model_chain=writer_chain,
    )
    return {"edition": edition, "model_used": used}


def ground_and_verify_node(state: NewsletterState) -> Dict[str, Any]:
    """Node 3: Deterministically bind verified source URLs and real market tiles."""
    edition = state["edition"]
    if not edition:
        raise RuntimeError("Editorial writer produced no edition.")

    url_by_id = {a["article_id"]: a["url"] for a in state["raw_articles"]}
    payload = edition.model_dump()

    for imp in payload["lead_story"]["implications"]:
        imp["url"] = url_by_id.get(imp.get("source_id"), "")

    for item in payload["market_corporate_pulse"]:
        item["url"] = url_by_id.get(item.get("source_id"), "")

    for item in payload["global_tech_watch"]:
        item["url"] = url_by_id.get(item.get("source_id"), "")

    for item in payload["geopolitical_outlook"]:
        item["url"] = url_by_id.get(item.get("source_id"), "")

    payload["edition_date"] = state["edition_date"]
    payload["market_indices"] = state["market_indices"]
    payload["model_used"] = state.get("model_used", DEFAULT_EDITORIAL_MODEL)
    return {"final_payload": payload}


def build_newsletter_graph():
    wf = StateGraph(NewsletterState)
    wf.add_node("curate_stories", curate_stories_node)
    wf.add_node("write_edition", write_edition_node)
    wf.add_node("ground_and_verify", ground_and_verify_node)

    wf.add_edge(START, "curate_stories")
    wf.add_edge("curate_stories", "write_edition")
    wf.add_edge("write_edition", "ground_and_verify")
    wf.add_edge("ground_and_verify", END)
    return wf.compile()


NEWSLETTER_GRAPH = build_newsletter_graph()


def generate_daily_newsletter_payload(
    market_indices: List[Dict[str, Any]],
    raw_articles: List[Dict[str, Any]],
    edition_date: Optional[str] = None,
) -> Dict[str, Any]:
    if not edition_date:
        ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
        edition_date = ist_now.strftime("%A, %B %d, %Y")

    final_state = NEWSLETTER_GRAPH.invoke(
        {
            "edition_date": edition_date,
            "market_indices": market_indices,
            "raw_articles": raw_articles,
            "curated": None,
            "edition": None,
            "final_payload": None,
            "model_used": DEFAULT_EDITORIAL_MODEL,
        }
    )
    return final_state["final_payload"]
