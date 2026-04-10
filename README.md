# YouTube Grounded QA

## LangSmith RAG Evaluation

Use `rag_eval.py` to evaluate retrieval and augmentation quality.

### Required environment variables

```bash
export OPENAI_API_KEY=...
export LANGSMITH_API_KEY=...
```

Optional:

```bash
export LANGSMITH_ENDPOINT=https://api.smith.langchain.com
export RAG_EVAL_MODEL=gpt-4o-mini
```

### Run evaluation

```bash
.venv/bin/python rag_eval.py --dataset "your_dataset_name"
```

### Dataset schema

Each dataset example should include:

- `inputs.youtube_url`: The YouTube URL to load
- `inputs.question`: Question to ask
- `outputs.should_answer` (optional, default `true`): Whether augmentation is expected

### Evaluators included

- `retrieval_detected`: any retrieval result found
- `augmentation_expected_match`: augmentation behavior vs `should_answer`
- `nearest_fallback_used`: whether top-1 fallback was used
- `retrieval_top_score`: top similarity score
- `answer_grounded_in_context` (LLM judge)
- `answer_relevance` (LLM judge)
