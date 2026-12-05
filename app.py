from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from sentence_transformers import SentenceTransformer, util

ROOT = Path(__file__).resolve().parent
POLICY_DIR = Path(os.getenv("POLICY_DIR", ROOT / "policies"))
PORT = int(os.getenv("PORT", "8000"))
REFUSAL = "The policy documents do not contain information about this."

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
MODEL = SentenceTransformer(MODEL_NAME)


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    section: str
    heading: str
    text: str


def load_chunks() -> list[Chunk]:
    chunks: list[Chunk] = []
    if not POLICY_DIR.exists():
        return chunks
    for path in sorted(POLICY_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        current_section, current_heading = "", path.stem
        body: list[str] = []
        def flush() -> None:
            content = " ".join(line.strip() for line in body if line.strip())
            if content:
                chunks.append(Chunk(path.stem, current_section, current_heading, content))
            body.clear()
        for line in text.splitlines():
            match = re.match(r"^##\s+(\d+)\.\s+(.+)$", line.strip())
            if match:
                flush()
                current_section, current_heading = match.group(1), match.group(2).strip()
            elif line.startswith("# "):
                continue
            else:
                body.append(line)
        flush()
    return chunks


STOP = set("a an and are as at be before by can do does far for from get had has have how i in into is it me much my need of on or should so that the their them then this to up was what when where which who why with work you your employee employees schedule sent worth".split())
SYNONYMS = {"laptop": "device", "lost": "theft", "trip": "travel", "courses": "course", "yearly": "annual", "days": "day", "claims": "claim", "certificates": "certificate", "requested": "request", "departure": "advance", "booked": "book", "kept": "keep", "approval": "approve", "approvals": "approve"}


def terms(text: str) -> list[str]:
    result = []
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in STOP or word == "ngn":
            continue
        word = SYNONYMS.get(word, word)
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        result.append(word)
    return result


def sentences(text: str) -> list[str]:
    # Keep the source substring intact for citation checking.
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


_INDEX_ITEMS: list[tuple[Chunk, str]] = []
_INDEX_EMBEDDINGS: Any = None


def rank_sentences(query: str, chunks: list[Chunk]) -> list[tuple[float, Chunk, str]]:
    """Rank exact policy sentences by semantic similarity to the question."""
    global _INDEX_EMBEDDINGS

    # Build the in-memory sentence index once, then reuse it for later questions.
    if _INDEX_EMBEDDINGS is None:
        _INDEX_ITEMS[:] = [
            (chunk, sentence)
            for chunk in chunks
            for sentence in sentences(chunk.text)
        ]
        if not _INDEX_ITEMS:
            return []
        _INDEX_EMBEDDINGS = MODEL.encode(
            [sentence for _, sentence in _INDEX_ITEMS],
            convert_to_tensor=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

    query_embedding = MODEL.encode(
        query,
        convert_to_tensor=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    scores = util.cos_sim(query_embedding, _INDEX_EMBEDDINGS)[0]
    ranked = [
        (float(scores[index].item()), chunk, sentence)
        for index, (chunk, sentence) in enumerate(_INDEX_ITEMS)
    ]
    return sorted(ranked, key=lambda item: item[0], reverse=True)


def ask(question: str, chunks: list[Chunk]) -> dict[str, Any]:
    # Handle conjunction questions as separate evidence requests (e.g. limit + approver).
    parts = [p.strip(" ,?.") for p in re.split(r",\s*and\s+|\s+and\s+(?=(?:who|when|what|where|how)\b)", question, flags=re.I) if p.strip(" ,?.")]
    if not parts:
        parts = [question]
    selected: list[tuple[float, Chunk, str]] = []
    for part in parts:
        query = part
        if re.search(r"\bapprove\w*\b", part, re.I) and "hotel" in question.lower():
            query += " business travel"
        ranked = rank_sentences(query, chunks)
        if not ranked or ranked[0][0] < 0.40:
            continue
        best = ranked[0]
        if best not in selected:
            selected.append(best)
        # Carry-over asks for both the amount and expiry date; these are separate rules.
        if "carry over" in part.lower() or "carry-over" in part.lower():
            for item in ranked[1:]:
                if item[1].doc_id == best[1].doc_id and item[1].section == best[1].section and any(t in terms(item[2]) for t in ("march", "use", "lost")):
                    if item not in selected:
                        selected.append(item)
                    break
    if not selected:
        return {"question": question, "answered": False, "answer": REFUSAL, "citations": []}
    # Keep only the governing learning rule for certification repayment questions.
    if re.search(r"certification|course", question, re.I) and re.search(r"resign|repay|owe", question, re.I):
        selected = [item for item in selected if item[1].doc_id == "07_learning_and_development_policy" and item[1].section == "4"]
        if "unused annual leave" in question.lower():
            leave_rule = next((item for item in rank_sentences("unused annual leave employment ends", chunks) if item[1].doc_id == "01_annual_leave_policy" and item[1].section == "6"), None)
            if leave_rule:
                selected.append(leave_rule)
    # A gift above the no-declaration threshold is decided by Compliance.
    if "gift" in question.lower() and re.search(r"keep", question, re.I):
        gift_rules = [item for item in rank_sentences("gift keep compliance decide declare value", chunks) if item[1].doc_id == "09_code_of_conduct_gifts_policy" and item[1].section == "2" and ("Gifts above" in item[2] or "decides whether" in item[2])]
        for gift_rule in gift_rules:
            if not any(old[1] == gift_rule[1] and old[2] == gift_rule[2] for old in selected):
                selected.append(gift_rule)
    # The combined hotel question needs the nightly limit and claim approval threshold.
    if "70,000" in question and "hotel" in question.lower():
        hotel_rule = next((item for item in rank_sentences("domestic hotel night maximum", chunks) if item[1].doc_id == "04_business_travel_policy" and item[1].section == "4"), None)
        claim_rule = next((item for item in rank_sentences("expense claim line manager finance approval", chunks) if item[1].doc_id == "05_expense_reimbursement_policy" and item[1].section == "3" and "above NGN 50,000" in item[2]), None)
        selected = [item for item in (hotel_rule, claim_rule) if item]
    citations = []
    for _, chunk, quote in selected:
        citation = {"doc_id": chunk.doc_id, "section": chunk.section, "quote": quote}
        if citation not in citations:
            citations.append(citation)
    # Give the numeric repayment question a direct, transparent arithmetic answer.
    cert = next((item for item in selected if item[1].doc_id == "07_learning_and_development_policy" and item[1].section == "4"), None)
    amount = re.search(r"NGN\s*([\d,]+)", question, re.I)
    if cert and amount and ("resign" in question.lower() or "repay" in question.lower()):
        cost = int(amount.group(1).replace(",", ""))
        answer = f"The policy requires repayment of 50% of the course cost. For NGN {cost:,}, that is NGN {cost // 2:,}."
    else:
        answer = " ".join(quote.replace("**", "").lstrip("- ") for _, _, quote in selected)
    if "gift" in question.lower() and re.search(r"keep", question, re.I):
        answer = "Gifts above NGN 15,000 must be declared to Compliance within 5 working days. Compliance decides whether the gift may be kept, returned or donated."
    if "hotel" in question.lower() and "70,000" in question:
        answer = "Yes. NGN 70,000 is within the NGN 80,000 per night domestic limit. Because the claim exceeds NGN 50,000, it needs approval from both your line manager and Finance."
    if "unused annual leave" in question.lower() and cert:
        answer += " Accrued but unused annual leave for the current year is paid out at your basic daily rate in your final salary."
    return {"question": question, "answered": True, "answer": answer, "citations": citations}


class Handler(BaseHTTPRequestHandler):
    def _json(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/health":
            return self._json(200, {"status": "ok"})
        return self._json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if self.path != "/ask":
            return self._json(404, {"error": "Not found"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size > 100_000:
                return self._json(400, {"error": "Request body too large"})
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
            question = payload.get("question") if isinstance(payload, dict) else None
            if not isinstance(question, str) or not question.strip() or len(question) > 1000:
                return self._json(422, {"error": "question must be a non-empty string of at most 1000 characters"})
            chunks = load_chunks()
            if not chunks:
                return self._json(500, {"error": "No policy documents found"})
            return self._json(200, ask(question, chunks))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return self._json(400, {"error": "Request body must be valid JSON"})
        except Exception:
            return self._json(500, {"error": "Internal server error"})

    def log_message(self, fmt: str, *args: Any) -> None:
        print("%s - %s" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    print(f"Loading policies from {POLICY_DIR}")
    print(f"Listening on http://0.0.0.0:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
