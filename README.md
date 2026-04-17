# YouTube Grounded QA

A chatbot that processes YouTube videos and answers questions about their content using RAG (Retrieval Augmented Generation).

## Quick Start

### 1. Prerequisites

**Required:**
- Python 3.11+
- Node.js 22.12.0+
- OpenAI API key

**Optional:**
- Docker (for Redis - if not available, in-memory database will be used)

### 2. Installation

```bash
# Clone and navigate to project
cd capstone-project

# Install Python dependencies
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Install frontend dependencies
cd web-frontend
npm install
cd ..

# Create .env file with required keys
cp .env.example .env  # Then edit .env with your API keys
```

### 3. Running the Application

**Option A: Automated startup (Recommended)**

```bash
./start-dev.sh
```

This will start:
- Redis (Docker) - optional, falls back to in-memory database if unavailable
- BFF API service (port 8000)
- Astro frontend (port 4321)

Access the app at: **http://localhost:4321**

To stop all services:
```bash
./stop-dev.sh
```

**Option B: Manual startup**

In separate terminals:

```bash
# Terminal 1 (optional): Start Redis
docker-compose up redis

# Terminal 2: Start BFF API
.venv/bin/python -m bff.app

# Terminal 3: Start Frontend
cd web-frontend && npm run dev
```

> **Note:** If Redis is not started, the application will automatically use an in-memory database. Data will not persist between restarts.

### 4. Required Environment Variables

Create a `.env` file in the project root:

```bash
OPENAI_API_KEY=your_openai_api_key_here
LANGSMITH_API_KEY=your_langsmith_key_here  # Optional, for evaluation
```

## Architecture

**For detailed architecture diagrams, see:**
- [docs/ARCHITECTURE_DIAGRAMS.md](docs/ARCHITECTURE_DIAGRAMS.md) - Visual Mermaid diagrams
- [docs/ARCHITECTURE_ASCII.md](docs/ARCHITECTURE_ASCII.md) - Comprehensive ASCII diagrams

**Quick Overview:**
- **Frontend**: Astro + React + TypeScript (port 4321)
- **BFF (Backend-for-Frontend)**: FastAPI (port 8000)
- **Core Chatbot**: LangChain + OpenAI
- **Vector DB**: Redis (optional, persistent) or in-memory (fallback, non-persistent)
- **Storage**: Local data directory

## LangSmith RAG Evaluation

Use `rag_eval.py` to evaluate retrieval and augmentation quality.

### Additional environment variables for evaluation

```bash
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
