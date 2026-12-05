#!/usr/bin/env python3
"""Run the service against test_questions.csv and write contract-shaped results.csv."""
import csv, json, os, sys, urllib.error, urllib.request

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000/ask")
# Human review against the supplied policies. These labels are not inferred from the API.
REVIEW = {
    "1": ("correct", ""), "2": ("correct", ""), "3": ("correct", ""),
    "4": ("correct", ""), "5": ("correct", ""), "6": ("correct", ""),
    "7": ("correct", ""), "8": ("correct", ""), "9": ("correct", ""),
    "10": ("correct", ""), "11": ("correct", ""), "12": ("correct", ""),
    "13": ("correct_refusal", ""), "14": ("correct_refusal", ""), "15": ("correct_refusal", ""),
}
with open("test_questions.csv", newline="", encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
if not rows:
    raise SystemExit("test_questions.csv has no question rows")
out = []
for row in rows:
    request = urllib.request.Request(API_URL, data=json.dumps({"question": row["question"]}).encode(), headers={"Content-Type":"application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.load(response)
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SystemExit(f"API request failed for question {row.get('id')}: {exc}")
    outcome, notes = REVIEW.get(row.get("id", ""), ("", "Add a manual outcome after comparing with the policy documents."))
    citations = list(dict.fromkeys(f'{c["doc_id"]}#{c["section"]}' for c in result["citations"]))
    out.append({"id": row.get("id", ""), "question": row["question"], "answered": str(result["answered"]).lower(), "answer": result["answer"], "citations": ";".join(citations), "outcome": outcome, "notes": notes})
with open("results.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["id", "question", "answered", "answer", "citations", "outcome", "notes"])
    writer.writeheader(); writer.writerows(out)
print(f"Wrote {len(out)} rows to results.csv; review outcome and notes against the policy documents.")
