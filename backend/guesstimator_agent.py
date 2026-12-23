"""
Y-Knot Guesstimator — LangGraph One-Shot Consulting Auditor + Mock PI Critic
============================================================================

Architecture (LangGraph StateGraph):
    START
      -> extract_structure       (LangChain ChatGoogleGenerativeAI structured extraction)
      -> verify_math_and_anchors (Deterministic AST safe-math evaluator + Y-Knot Anchor Vault lookup)
      -> consulting_partner_score (LangChain ChatGoogleGenerativeAI 4-pillar one-shot scorecard)
    END

Uses current Gemini models (`gemini-4-hydrogen` with automatic fast failover to
`gemini-3.5-flash-lite` and `gemini-3.1-flash-lite` on 503 UNAVAILABLE / 429 spikes).
"""

from __future__ import annotations

import ast
import json
import operator
import os
import time
from typing import Any, Dict, List, Literal, Optional, Tuple, Type, TypedDict, TypeVar

from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from guesstimate_data import ANCHOR_FACTS, find_problem_by_id_or_title

DEFAULT_GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
FALLBACK_GEMINI_MODELS = [
    m.strip()
    for m in os.environ.get(
        "GEMINI_FALLBACK_MODELS",
        "gemini-4-hydrogen,gemini-3.5-flash-lite,gemini-3.1-flash-lite",
    ).split(",")
    if m.strip()
]

TModel = TypeVar("TModel", bound=BaseModel)


def get_model_chain() -> List[str]:
    """Ordered, deduplicated list of current Gemini models for automatic failover."""
    return list(dict.fromkeys([DEFAULT_GEMINI_MODEL, *FALLBACK_GEMINI_MODELS]))


# ---------------------------------------------------------------------------
# Pydantic Schemas for Strict Structured Outputs
# ---------------------------------------------------------------------------

class ExtractedAssumption(BaseModel):
    label: str = Field(description="What the assumption represents, e.g. 'Mumbai population' or 'Peak occupancy'.")
    stated_value: str = Field(description="Value stated by the user, e.g. '20M' or '30%'.")
    realism_note: str = Field(description="Brief note on whether this number is standard or aggressive.")


class ExtractedMathStep(BaseModel):
    description: str = Field(description="Short label of the calculation step.")
    expression: str = Field(
        description=(
            "Pure numeric arithmetic expression using standard digits and + - * / () only "
            "(e.g. '1450000000 * 0.12 * 0.60' or '270 * 400'). Convert crore=1e7, lakh=1e5, "
            "million=1e6, billion=1e9, percent=value/100. Leave empty if non-numeric."
        )
    )
    user_stated_result: Optional[float] = Field(
        default=None,
        description="Numeric result the user claimed for this step (converted to raw base number), or null if unstated.",
    )


class ExtractedReasoning(BaseModel):
    detected_approach: Literal["Top-Down", "Bottom-Up", "Hybrid", "Unclear"] = Field(
        description="Primary estimation framework used by the candidate."
    )
    scoping_clarifications: List[str] = Field(
        default_factory=list,
        description="Boundary definitions or clarifications stated by the user.",
    )
    assumptions: List[ExtractedAssumption] = Field(
        default_factory=list,
        description="Key numerical assumptions stated by the user.",
    )
    math_steps: List[ExtractedMathStep] = Field(
        default_factory=list,
        description="Arithmetic calculations present in the candidate's reasoning.",
    )
    user_final_estimate_text: str = Field(
        description="Candidate's stated final estimate in human-readable form (or 'Not Explicitly Stated')."
    )
    user_final_estimate_numeric: Optional[float] = Field(
        default=None,
        description="Numeric value of the candidate's final estimate in base units, or null if not stated.",
    )


class SubScores(BaseModel):
    scoping_and_clarification: int = Field(ge=0, le=25, description="Score out of 25 for problem scoping & boundaries.")
    mece_structure: int = Field(ge=0, le=35, description="Score out of 35 for MECE segmentation & logical flow.")
    assumptions_realism: int = Field(ge=0, le=20, description="Score out of 20 for realistic assumptions grounded in India/city data.")
    math_and_closeness: int = Field(ge=0, le=20, description="Score out of 20 for arithmetic accuracy, sanity check, and closeness to benchmark range.")


class GuesstimateAuditResult(BaseModel):
    overall_score: int = Field(ge=0, le=100, description="Total consulting score out of 100 (sum of sub_scores).")
    logic_score: float = Field(ge=0, le=10, description="Equivalent score out of 10 (overall_score / 10, 1 decimal).")
    detected_approach: str = Field(description="Top-Down, Bottom-Up, Hybrid, or Unclear.")
    sub_scores: SubScores
    closeness_verdict: Literal[
        "Spot On (Within Benchmark)",
        "Close (Reasonable Order of Magnitude)",
        "Moderately Off (2x-5x Deviation)",
        "Significantly Off (>5x Deviation)",
        "No Final Number Provided",
    ]
    user_estimated_value: str = Field(description="Clean display of user's final answer (or implied calculation).")
    estimated_range: str = Field(description="Reasonable consulting estimate range for this problem.")
    real_world_value: str = Field(description="Approximate real-world benchmark value/range.")
    critique: str = Field(description="Sharp, constructive 3-4 sentence McKinsey/BCG Partner executive critique.")
    strengths: List[str] = Field(description="2-4 concrete things the candidate did well.")
    gaps_and_blindspots: List[str] = Field(description="2-4 missed factors, MECE overlaps, or faulty assumptions.")
    math_audit_notes: List[str] = Field(description="Summary of verified arithmetic steps and any calculation errors caught.")
    model_solution_steps: List[str] = Field(description="4-6 concise benchmark MECE steps showing an ideal Partner-level solution.")


class MockPIFeedbackResult(BaseModel):
    score: float = Field(ge=0, le=10, description="Panelist score out of 10.")
    strengths: str = Field(description="What worked well in the candidate's answer.")
    gaps: str = Field(description="Vague claims, red flags, or missing structure/data.")
    likely_followup: str = Field(description="The sharpest follow-up cross-question a B-school panel would ask next.")
    improved_answer: str = Field(description="A crisp, structured 3-5 sentence upgraded version of the answer.")


# ---------------------------------------------------------------------------
# Safe Deterministic AST Math Evaluator (No unsafe `eval`)
# ---------------------------------------------------------------------------

_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_ALLOWED_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def safe_eval_arithmetic(expr: str) -> Optional[float]:
    """Safely evaluates pure arithmetic expressions using Python's AST."""
    if not expr or not expr.strip():
        return None
    cleaned = expr.replace(",", "").replace("×", "*").replace("÷", "/").strip()
    if len(cleaned) > 120:
        return None
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError:
        return None

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 12:
                raise ValueError("Exponent too large")
            if isinstance(node.op, ast.Div) and right == 0:
                raise ZeroDivisionError()
            return _ALLOWED_BINOPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARYOPS:
            return _ALLOWED_UNARYOPS[type(node.op)](_eval(node.operand))
        raise ValueError(f"Unsupported AST node: {type(node).__name__}")

    try:
        return _eval(tree)
    except Exception:
        return None


def _fmt_num(val: float) -> str:
    if abs(val) >= 1e9:
        return f"{val / 1e9:.2f}B"
    if abs(val) >= 1e7:
        return f"{val / 1e7:.2f} Cr ({val:,.0f})"
    if abs(val) >= 1e5:
        return f"{val / 1e5:.2f} Lakh ({val:,.0f})"
    return f"{val:,.2f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------
# Resilient Gemini Structured Invocation (Retry + Fast Model Failover)
# ---------------------------------------------------------------------------

def _is_transient_model_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "503",
            "UNAVAILABLE",
            "HIGH DEMAND",
            "429",
            "RESOURCE_EXHAUSTED",
            "RATE_LIMIT",
            "DEADLINE_EXCEEDED",
            "TIMEOUT",
            "INTERNAL",
            "500",
        )
    )


def _invoke_structured_with_fallback(
    schema: Type[TModel],
    messages: List[Tuple[str, str]],
    model_chain: Optional[List[str]] = None,
) -> Tuple[TModel, str]:
    """
    Calls ChatGoogleGenerativeAI.with_structured_output across current Gemini models,
    automatically retrying & failing over on 503/429 spikes so the app stays responsive.
    """
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable.")

    errors: List[str] = []
    for model_name in (model_chain or get_model_chain()):
        for attempt in range(2):
            try:
                llm = ChatGoogleGenerativeAI(
                    model=model_name,
                    google_api_key=api_key,
                    max_retries=0,
                    timeout=45,
                ).with_structured_output(schema)
                result = llm.invoke(messages)
                if result is None:
                    raise ValueError(f"Model {model_name} returned empty structured payload.")
                return result, model_name
            except Exception as exc:
                errors.append(f"{model_name} (try {attempt + 1}): {exc}")
                if _is_transient_model_error(exc):
                    if attempt == 0:
                        time.sleep(1.0)
                        continue
                    # Move quickly to the next model in the fallback chain
                    break
                # Non-transient error (e.g., invalid key): fail immediately
                raise

    raise RuntimeError(
        "All configured Gemini models are temporarily busy or unavailable. "
        f"Details: {' | '.join(errors[-3:])}"
    )


# ---------------------------------------------------------------------------
# LangGraph State & Nodes
# ---------------------------------------------------------------------------

class GuesstimatorState(TypedDict):
    problem: str
    problem_id: Optional[str]
    logic_text: str
    problem_meta: Optional[Dict[str, Any]]
    extracted: Optional[ExtractedReasoning]
    math_verification_report: List[str]
    closeness_summary: str
    audit_result: Optional[GuesstimateAuditResult]
    model_used: str


def extract_structure_node(state: GuesstimatorState) -> Dict[str, Any]:
    """Node 1: Parse candidate's free-form written/spoken logic into structured assumptions & math steps."""
    system_prompt = (
        "You are a precise consulting case analyst. Extract the candidate's guesstimate approach, "
        "scoping clarifications, numerical assumptions, every arithmetic step (as a pure numeric expression "
        "using digits and +-*/() only), and their stated final estimate. "
        "Do NOT invent math steps the user did not imply. Be forgiving of voice-dictation phrasing "
        "(e.g. '140 crore' -> 1400000000, '20 percent' -> 0.20, '2 lakh' -> 200000)."
    )
    human_prompt = f"PROBLEM:\n{state['problem']}\n\nCANDIDATE REASONING:\n{state['logic_text']}"
    # Fast lite model first for structured extraction (~2s), failing over to full chain
    fast_chain = list(dict.fromkeys(["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", *get_model_chain()]))
    extracted, used_model = _invoke_structured_with_fallback(
        ExtractedReasoning,
        [("system", system_prompt), ("human", human_prompt)],
        model_chain=fast_chain,
    )
    return {"extracted": extracted, "model_used": used_model}


def verify_math_and_anchors_node(state: GuesstimatorState) -> Dict[str, Any]:
    """Node 2: Deterministic Python arithmetic verifier & Y-Knot benchmark/anchor checker."""
    extracted = state.get("extracted")
    problem_meta = find_problem_by_id_or_title(state.get("problem_id"), state["problem"])
    report: List[str] = []

    if extracted and extracted.math_steps:
        for idx, step in enumerate(extracted.math_steps, start=1):
            computed = safe_eval_arithmetic(step.expression)
            if computed is None:
                continue
            if step.user_stated_result is not None and step.user_stated_result != 0:
                rel_err = abs(computed - step.user_stated_result) / max(abs(computed), 1e-9)
                if rel_err <= 0.08:
                    report.append(
                        f"Step {idx} ({step.description}): Verified OK — {step.expression} = {_fmt_num(computed)}."
                    )
                else:
                    report.append(
                        f"Step {idx} ({step.description}): MATH MISMATCH — {step.expression} evaluates to "
                        f"{_fmt_num(computed)}, but candidate wrote {_fmt_num(step.user_stated_result)}."
                    )
            else:
                report.append(
                    f"Step {idx} ({step.description}): Computed {step.expression} = {_fmt_num(computed)}."
                )
    else:
        report.append("No explicit arithmetic equations were detected in the candidate's response.")

    closeness_summary = "No fixed benchmark bounds in local bank; estimate real-world range using India macro data."
    if problem_meta:
        low = problem_meta.get("benchmark_low")
        high = problem_meta.get("benchmark_high")
        user_val = extracted.user_final_estimate_numeric if extracted else None
        if user_val is not None and low and high:
            if low <= user_val <= high:
                closeness_summary = (
                    f"Candidate final estimate ({_fmt_num(user_val)}) falls INSIDE benchmark range "
                    f"({problem_meta['benchmark_range']})."
                )
            else:
                mid = (low + high) / 2.0
                ratio = max(user_val / mid, mid / max(user_val, 1e-9))
                closeness_summary = (
                    f"Candidate final estimate ({_fmt_num(user_val)}) is ~{ratio:.1f}x away from benchmark midpoint "
                    f"(Benchmark: {problem_meta['benchmark_range']})."
                )
        else:
            closeness_summary = (
                f"Benchmark range: {problem_meta['benchmark_range']}. Candidate did not state an unambiguous numeric total."
            )

    return {
        "problem_meta": problem_meta,
        "math_verification_report": report,
        "closeness_summary": closeness_summary,
    }


def consulting_partner_score_node(state: GuesstimatorState) -> Dict[str, Any]:
    """Node 3: McKinsey/BCG Partner one-shot rubric evaluation grounded in verified math & Y-Knot Data Vault."""
    extracted_dump = state["extracted"].model_dump_json(indent=2) if state.get("extracted") else "{}"
    problem_meta_dump = json.dumps(state.get("problem_meta") or {}, indent=2, ensure_ascii=False)
    anchors_dump = json.dumps(ANCHOR_FACTS, indent=2, ensure_ascii=False)
    math_notes = "\n".join(f"- {line}" for line in state.get("math_verification_report", []))

    system_prompt = (
        "You are a Senior McKinsey / BCG Consulting Partner auditing an MBA candidate's guesstimate.\n"
        "Grade fairly, rigorously, and constructively using this 100-point rubric:\n"
        "1. Scoping & Clarification (0-25): Did they define boundaries, timeframe, units, and key exclusions?\n"
        "2. MECE Structure & Logic (0-35): Is the breakdown Mutually Exclusive & Collectively Exhaustive, top-down or bottom-up, without double counting?\n"
        "3. Realism of Assumptions (0-20): Are demographic/economic assumptions aligned with the Y-Knot India Anchor Data Vault below?\n"
        "4. Math Accuracy & Closeness (0-20): Use the Deterministic Python Math Audit below! Penalize calculation slips, unit confusion (Lakh/Crore/Million), or missing sanity checks.\n\n"
        "Ensure `overall_score` equals the exact sum of the 4 `sub_scores`, and `logic_score` equals `round(overall_score / 10, 1)`.\n"
        "If the candidate's input is nonsense, off-topic, or <15 words with no reasoning, give a low score (<20/100) and explain how to structure it.\n"
        "Note: Candidate may have dictated their logic using speech-to-text, so ignore minor punctuation/grammar issues and focus on consulting logic."
    )

    human_prompt = f"""PROBLEM:
{state['problem']}

CANDIDATE RAW RESPONSE:
{state['logic_text']}

EXTRACTED STRUCTURE (Node 1):
{extracted_dump}

DETERMINISTIC PYTHON MATH VERIFICATION (Node 2):
{math_notes}

BENCHMARK CLOSENESS CHECK (Node 2):
{state.get('closeness_summary', '')}

PROBLEM BANK METADATA (If matched):
{problem_meta_dump}

Y-KNOT INDIA ANCHOR DATA VAULT (Ground Truth):
{anchors_dump}
"""
    audit, used_model = _invoke_structured_with_fallback(
        GuesstimateAuditResult,
        [("system", system_prompt), ("human", human_prompt)],
    )

    computed_total = (
        audit.sub_scores.scoping_and_clarification
        + audit.sub_scores.mece_structure
        + audit.sub_scores.assumptions_realism
        + audit.sub_scores.math_and_closeness
    )
    audit.overall_score = max(0, min(100, computed_total))
    audit.logic_score = round(audit.overall_score / 10.0, 1)

    return {"audit_result": audit, "model_used": used_model}


def build_guesstimator_graph():
    """Compiles the 3-node LangGraph StateGraph for one-shot guesstimate evaluation."""
    workflow = StateGraph(GuesstimatorState)
    workflow.add_node("extract_structure", extract_structure_node)
    workflow.add_node("verify_math_and_anchors", verify_math_and_anchors_node)
    workflow.add_node("consulting_partner_score", consulting_partner_score_node)

    workflow.add_edge(START, "extract_structure")
    workflow.add_edge("extract_structure", "verify_math_and_anchors")
    workflow.add_edge("verify_math_and_anchors", "consulting_partner_score")
    workflow.add_edge("consulting_partner_score", END)
    return workflow.compile()


GUESSTIMATOR_GRAPH = build_guesstimator_graph()


def run_guesstimate_audit(
    problem: str,
    logic_text: str,
    problem_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Executes the LangGraph one-shot auditor and returns a JSON-serializable dict."""
    initial_state: GuesstimatorState = {
        "problem": problem.strip(),
        "problem_id": problem_id,
        "logic_text": logic_text.strip(),
        "problem_meta": None,
        "extracted": None,
        "math_verification_report": [],
        "closeness_summary": "",
        "audit_result": None,
        "model_used": DEFAULT_GEMINI_MODEL,
    }
    final_state = GUESSTIMATOR_GRAPH.invoke(initial_state)
    audit: Optional[GuesstimateAuditResult] = final_state.get("audit_result")
    if not audit:
        raise RuntimeError("Guesstimator graph returned no audit result.")
    payload = audit.model_dump()
    payload["model_used"] = final_state.get("model_used", DEFAULT_GEMINI_MODEL)
    return payload


def evaluate_mock_pi_answer(
    school: str,
    question: str,
    user_answer: str,
    candidate_profile: str = "",
) -> Dict[str, Any]:
    """LangChain structured evaluator for Y-Knot Interview Vault Mock PI Practice Mode."""
    system_prompt = (
        f"You are an experienced MBA admission interview panelist at {school}. "
        "Evaluate the candidate's spoken/written response concisely and realistically. "
        "Identify clarity, structure (STAR / headline-first), red flags, and give the sharpest "
        "follow-up question a real B-school panel would ask next. "
        "If the candidate gives a one-line refusal or extremely brief answer (e.g. 'I cannot'), "
        "score it realistically low (1-3/10) and coach them on how to pivot gracefully."
    )
    human_prompt = (
        f"B-School: {school}\n"
        f"Reference Profile Context: {candidate_profile or 'General MBA Candidate'}\n"
        f"Interview Question: {question}\n\n"
        f"Candidate Answer:\n{user_answer}"
    )
    result, used_model = _invoke_structured_with_fallback(
        MockPIFeedbackResult,
        [("system", system_prompt), ("human", human_prompt)],
    )
    payload = result.model_dump()
    payload["model_used"] = used_model
    return payload
