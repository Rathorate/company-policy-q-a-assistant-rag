# Company Policy Q&A Assistant

A small local REST service that retrieves exact sentences from company policy Markdown files and returns them as both the answer evidence and citations. It does not call an external model or need an API key.

## Setup and run

Requires Python 3.10+ and no third-party packages.

1. The ten supplied policy `.md` files are in `policies/`.
2. `test_questions.csv` is beside `app.py` and contains the supplied questions.
3. Start the service:

   ```bash
   python3 app.py
   ```

   It listens on port 8000. To select another port: `PORT=8080 python3 app.py`.
4. In another terminal, check health and ask a question:

   ```bash
   curl http://localhost:8000/health
   curl -X POST http://localhost:8000/ask -H 'Content-Type: application/json' -d '{"question":"How much paternity leave do I get?"}'
   ```

`POLICY_DIR` can point to a different folder. `.env.example` documents the environment settings; the service reads environment variables directly and does not require a dotenv package.

## Models and retrieval design

- **Generation model:** none. This keeps the service reproducible offline and prevents unsupported generated facts.
- **Embeddings/vector store:** none. For this ten-document corpus, a small lexical ranker is easy to run with Python alone and returns exact source text. It compares normalized question terms to policy sentences and includes a few term mappings (such as “laptop” to “device”).
- **Splitting:** each Markdown top-level `## N. ...` section is a retrieval chunk. This keeps nearby policy rules together while retaining the required section number for citations.
- **Answer construction:** the service returns the best matching source sentence (up to two when the evidence spans sections). Each returned sentence is copied into a citation quote from the policy file. Thus the answer is extractive rather than a free-form model paraphrase.
- **Refusal:** when no sentence passes the lexical evidence threshold, it returns the contract's refusal message and an empty citation list. Out-of-scope test questions on pension contributions, pets in the office, and stock-option vesting are refused.

## API

See [API_CONTRACT.md](API_CONTRACT.md). The implementation provides `GET /health` and `POST /ask`, JSON responses, and 422 validation errors for missing, empty, or overlong questions.

## Evaluation

After starting the service, run:

```bash
python3 evaluate.py
```

The script calls the local API once per question with a 60-second timeout and writes the contract's columns to `results.csv`. Review and fill `outcome` and `notes` against the actual policy text; the script deliberately does not claim correctness automatically.

## Evaluation summary

The service was run on all 15 questions listed in `test_questions.csv`; outcomes were reviewed against the policy files.

- Correct answers: **12**
- Correct refusals: **3**
- Failures: **0**

Evaluation used the question wording supplied for all 15 rows. The counts reflect the manually reviewed outputs recorded in `results.csv`.
