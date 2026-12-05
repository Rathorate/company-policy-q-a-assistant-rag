# Company Policy Q&A Assistant

A small local REST service that answers employee questions from the ten supplied company policy Markdown files. It returns policy evidence as citations and refuses questions when it cannot find sufficiently relevant policy text.

## Setup and run

Requires Python 3.10 or later. The embedding model downloads the first time the service starts; after that, it can run locally without an API key.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

The service listens on port 8000. To choose another port, set `PORT`, for example:

```bash
PORT=8080 python app.py
```

To use another policy directory, set `POLICY_DIR`. Restart the service after changing policy files so it rebuilds its in-memory retrieval index.

Check the service and ask a question from another terminal:

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"How much paternity leave do I get?"}'
```

The expected health response is `{"status": "ok"}`. `.env.example` documents the environment settings; the service reads environment variables directly and does not load a `.env` file.

## Model and retrieval design

- **Embedding model:** `sentence-transformers/all-MiniLM-L6-v2`. It embeds policy evidence and questions locally. The model is downloaded from Hugging Face on first use; no Hugging Face token or external LLM API key is required.
- **Generation model:** none. Answers are extractive or assembled from policy evidence, which keeps every policy claim tied to cited text.
- **Splitting:** each Markdown file is divided at its top-level `## N. ...` headings. Each section is then split into sentences for retrieval. The section metadata stays attached to every sentence so the response can cite the right document and section.
- **Vector store and retrieval:** sentence embeddings are held in memory. The service compares each question part with the policy sentence vectors using cosine similarity and selects the highest-scoring sentence when its score is at least `0.40`. Multi-part questions can return multiple supporting sentences and citations. A small deterministic answer-composition layer handles some compound policy questions and calculations using the cited policy rules.
- **Citations:** citation quotes come from the retrieved policy sentences. The evaluation check confirmed that all 17 returned citation quotes appear in their cited policy sections.
- **Refusal:** when no relevant sentence meets the similarity threshold, the service returns `answered: false`, the contract's refusal message, and an empty citation list.

## API

See [API_CONTRACT.md](API_CONTRACT.md). The service provides `GET /health` and `POST /ask`, JSON responses, and validation errors for missing, empty, whitespace-only, or overlong questions.

## Evaluation

Start the service, then run:

```bash
API_URL=http://127.0.0.1:8000/ask python evaluate.py
```

The script calls the API for the 15 supplied questions and writes the contract's columns to `results.csv`. Outcomes and notes must be reviewed against the policy text; the script does not determine correctness by itself.

## Evaluation summary

The service was run on all 15 questions in `test_questions.csv`. The answers, refusals, and citations were reviewed against the policy files. A separate check verified the 17 returned citation quotes against their cited sections.

- Correct answers: **12**
- Correct refusals: **3**
- Failures: **0**
