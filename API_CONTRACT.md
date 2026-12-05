# API Contract — Project 1: Company Policy Q&A Assistant

The service listens on port 8000 by default (`PORT` overrides it). All endpoints return `application/json`.

- `GET /health` returns `200 {"status":"ok"}`.
- `POST /ask` accepts `{"question":"..."}` where question is a string of 1–1000 characters.
- Answered responses contain the unchanged question, `answered: true`, a plain-language answer, and one or more citations. Each citation has `doc_id` (Markdown filename stem), `section` (top-level section number), and a source-exact `quote`.
- Refused responses use `answered: false`, state that documents do not contain the information, and have `citations: []`.
- Invalid requests return 400 or 422 with `{"error":"..."}`. Internal errors return 500.

Evaluation CSV fields: `id,question,answered,answer,citations,outcome,notes`. Citation values use `doc_id#section`, separated by semicolons. Outcomes must be judged against the policy sources.
