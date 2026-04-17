# YouTube Q&A Chatbot - Presentation Diagrams
## Clean, Minimal Tree Diagrams for Slides

---

## 1. SYSTEM OVERVIEW (Title Slide)

```
╔═══════════════════════════════════════════╗
║                                           ║
║       YouTube Q&A Chatbot                 ║
║       System Architecture                 ║
║                                           ║
╚═══════════════════════════════════════════╝
```

---

## 2. HIGH-LEVEL ARCHITECTURE (1 Slide)

```
                        ┌───────────────┐
                        │     USER      │
                        └───────┬───────┘
                                │
                        ┌───────▼───────┐
                        │   FRONTEND    │
                        │    Astro      │
                        │   + React     │
                        └───────┬───────┘
                                │
                        ┌───────▼───────┐
                        │    BACKEND     │
                        │   FastAPI      │
                        │ LangChain      │
                        └───────┬───────┘
                                │
                        ┌───────▼───────┐
                        │    STORAGE     │
                        │  Redis/DB     │
                        └───────────────┘
```

---

## 3. DETAILED ARCHITECTURE (1 Slide)

```
                            ┌───────────┐
                            │   USER    │
                            └─────┬─────┘
                                  │
                    ┌─────────────▼─────────────┐
                    │       FRONTEND            │
                    │                           │
                    │  ┌─────────────────────┐  │
                    │  │  Chat Interface     │  │
                    │  │  (React Component)   │  │
                    │  └──────────┬──────────┘  │
                    └─────────────┼──────────────┘
                                  │
                    ┌─────────────▼─────────────┐
                    │       BACKEND              │
                    │                           │
                    │  ┌─────────────────────┐  │
                    │  │  Video Processor    │  │
                    │  │  ↓                   │  │
                    │  │  Semantic Search     │  │
                    │  │  ↓                   │  │
                    │  │  LLM Generator       │  │
                    │  └──────────┬──────────┘  │
                    └─────────────┼──────────────┘
                                  │
                    ┌─────────────▼─────────────┐
                    │       STORAGE              │
                    │                           │
                    │  ┌─────────────────────┐  │
                    │  │  Vector Database    │  │
                    │  │  (Redis / Memory)   │  │
                    │  └─────────────────────┘  │
                    └────────────────────────────┘
```

---

## 4. DATA FLOW (1 Slide)

```
    ┌─────────┐     ┌─────────┐     ┌─────────┐     ┌─────────┐
    │  INPUT  │ ──▶ │PROCESS  │ ──▶ │ STORAGE │ ──▶ │  OUTPUT │
    │  (URL)  │     │         │     │ (Embed) │     │(Answer) │
    └─────────┘     └─────────┘     └─────────┘     └─────────┘
       │                │                │                │
       ▼                ▼                ▼                ▼
    ┌──────┐        ┌──────┐        ┌──────┐        ┌──────┐
    │ YouTube│      │Audio │        │Vector │        │GPT-4o│
    │Video  │        │Trans│        │Store  │        │Answer│
    └──────┘        └──────┘        └──────┘        └──────┘
```

**Two Modes:**
```
MODE 1: PROCESS VIDEO                    MODE 2: ANSWER QUESTION
───────────────                          ─────────────────────────
User URL  ──▶  YouTube  ──▶  Audio  ──▶  Transcribe  ──▶  Embeddings  ──▶  Store

User Question  ──▶  Embed  ──▶  Search  ──▶  Context  ──▶  GPT-4o  ──▶  Answer
```

---

## 5. COMPONENT HIERARCHY (1 Slide)

```
ROOT: YouTube Q&A Chatbot
│
├── USER LAYER
│   └── Web Browser
│       └── Chat Interface (React)
│
├── FRONTEND LAYER
│   └── Astro Server (Port 4321)
│       ├── Static Pages
│       └── API Proxy
│
├── BACKEND LAYER
│   └── FastAPI Server (Port 8000)
│       │
│       ├── 📹 VIDEO PIPELINE
│       │   ├── YouTube Downloader
│       │   ├── Audio Extractor
│       │   └── Transcription (Whisper)
│       │
│       ├── 🔍 RETRIEVAL PIPELINE
│       │   ├── Text Embeddings (Ada-002)
│       │   ├── Vector Storage
│       │   └── Similarity Search
│       │
│       └── 🤖 GENERATION PIPELINE
│           ├── Context Assembly
│           ├── LLM Call (GPT-4o)
│           └── Response Streaming
│
└── DATA LAYER
    ├── Vector Database (Redis)
    ├── File Storage (Local)
    └── Session Memory
```

---

## 6. TECHNOLOGY STACK (1 Slide)

```
┌─────────────────────────────────────────────────────────┐
│                     STACK OVERVIEW                      │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  ┌─────────────┐     ┌─────────────┐     ┌──────────┐   │
│  │  FRONTEND   │     │   BACKEND   │     │    AI    │   │
│  ├─────────────┤     ├─────────────┤     ├──────────┤   │
│  │ Astro 6.x   │     │ Python 3.11 │     │ GPT-4o   │   │
│  │ React 19    │     │ FastAPI     │     │ Whisper  │   │
│  │ TypeScript  │     │ LangChain   │     │ FAISS    │   │
│  │ Tailwind    │     │ LangSmith   │     │ Redis    │   │
│  │ Node.js 22  │     │ Uvicorn     │     │          │   │
│  │             │     │ Pydantic    │     │          │   │
│  └─────────────┘     └─────────────┘     └──────────┘   │
│                                                         │
│  ┌─────────────────────────────────────────────────┐    │
│  │                   INFRASTRUCTURE                │    │
│  │  Docker  •  Docker Compose  •  Redis 7          │    │
│  └─────────────────────────────────────────────────┘    │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

---

## 7. REQUEST FLOW (1 Slide)

```
    User                    Frontend                  Backend                  AI/Storage
      │                         │                         │                         │
      │──── POST /stream ──────▶│                         │                         │
      │                         │──── SSE Stream ───────▶│                         │
      │                         │                         │                         │
      │                         │                         │──── Download Video ────▶│
      │                         │                         │◀──── Video Data ────────│
      │                         │                         │                         │
      │                         │                         │──── Transcribe ────────▶│ OpenAI
      │                         │                         │◀──── Transcript ───────│
      │                         │                         │                         │
      │                         │    ◀──── SSE Events ────│                         │
      │◀── SSE: processing ─────│                         │                         │
      │                         │                         │                         │
      │                         │                         │──── Generate Embed ────▶│
      │                         │                         │◀──── Store Vector ──────│
      │                         │                         │                         │
      │                         │    ◀──── SSE Events ────│                         │
      │◀── SSE: video_ready ────│                         │                         │
      │                         │                         │                         │
      │──── Ask Question ───────▶│                         │                         │
      │                         │──── POST /stream ──────▶│                         │
      │                         │                         │──── Search Vectors ────▶│
      │                         │                         │◀──── Relevant Chunks ───│
      │                         │                         │                         │
      │                         │                         │──── LLM Answer ────────▶│ OpenAI
      │                         │                         │◀──── Streamed Answer ──│
      │                         │    ◀──── SSE Events ────│                         │
      │◀── SSE: streaming ──────│                         │                         │
      │◀── SSE: final ──────────│                         │                         │
      │                         │                         │                         │
```

---

## 8. KEY FEATURES (1 Slide)

```
┌─────────────────────────────────────────────────────────┐
│                  KEY CAPABILITIES                       │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  ✓  RAG-Based Q&A                                       │
│     Retrieval Augmented Generation for accurate answers │
│                                                         │
│  ✓  Real-Time Streaming                                 │
│     Server-Sent Events for instant responses            │
│                                                         │
│  ✓  Multi-Modal Processing                              │
│     Video → Audio → Text → Embeddings                  │
│                                                         │
│  ✓  Semantic Search                                     │
│     Understands meaning, not just keywords             │
│                                                         │
│  ✓  Flexible Storage                                    │
│     Redis for persistence, in-memory for simplicity    │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

---

## 9. ARCHITECTURE DECISIONS (1 Slide)

```
┌─────────────────────────────────────────────────────────┐
│              ARCHITECTURE HIGHLIGHTS                   │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  WHY ASTRO + REACT?                                     │
│  • Astro for static pages + API proxy                   │
│  • React for interactive chat component                 │
│                                                         │
│  WHY FASTAPI + LANGCHAIN?                               │
│  • FastAPI for async HTTP + SSE streaming              │
│  • LangChain for LLM orchestration                     │
│                                                         │
│  WHY BFF LAYER?                                         │
│  • Decouple frontend from core logic                   │
│  • Handle SSE complexity separately                     │
│  • Easy to swap frontend/backend technologies          │
│                                                         │
│  WHY VECTOR DB?                                         │
│  • Enable semantic similarity search                   │
│  • Efficient retrieval from large video transcripts    │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

---

## 10. SCALING CONSIDERATIONS (1 Slide)

```
┌─────────────────────────────────────────────────────────┐
│                   SCALING PATH                          │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  CURRENT (Development)           FUTURE (Production)   │
│  ─────────────────────           ────────────────────   │
│                                                         │
│  Single Instance:                                      │
│  ┌─────────┐ ┌─────────┐         ┌─────────────────┐   │
│  │Frontend │ │Backend  │         │ Load Balancer   │   │
│  │  (1)    │ │  (1)    │         └────────┬────────┘   │
│  └─────────┘ └─────────┘                  │            │
│                                           │            │
│                                           ▼            │
│                               ┌─────────┴─────────┐     │
│                               │      Backend      │     │
│                               │     (Multiple)    │     │
│                               └─────────┬─────────┘     │
│                                           │            │
│                                           ▼            │
│                               ┌─────────────────┐       │
│                               │ Redis Cluster   │       │
│                               │ (Vector Store)  │       │
│                               └─────────────────┘       │
│                                                         │
│  Storage:                       Storage:                 │
│  • Redis (1)                   • Redis Cluster         │
│  • In-memory fallback          • CDN for static assets  │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

---

## Simple Icons for Diagrams

```
👤  User/Browser
🌐  Frontend/Web
⚡  Backend/API
📹  Video Processing
🔍  Search/Retrieval
🤖  AI/LLM
💾  Storage/Database
📊  Data/Metrics
🔄  Process/Transform
⬇️  Download
⬆️  Upload
✓  Success
✗  Error
→  Flow direction
│  Vertical connection
┐└┬┴─  Branch points
```

---

## Copy-Paste Diagrams

### Minimal Tree (3 boxes)
```
    ┌────────┐
    │ USER   │
    └───┬────┘
        │
    ┌───▼───┐
    │FRONTEND│
    └───┬───┘
        │
    ┌───▼───┐
    │BACKEND │
    └───┬───┘
        │
    ┌───▼───┐
    │STORAGE │
    └────────┘
```

### Full Stack (5 layers)
```
    ┌────────┐
    │  USER  │
    └────┬───┘
         │
    ┌────▼────┐
    │ FRONTEND │
    └────┬────┘
         │
    ┌────▼────┐
    │ BACKEND │
    │(FastAPI)│
    └────┬────┘
    ┌────┴────┐
    │   AI    │
    │(GPT-4o) │
    └────┬────┘
         │
    ┌────▼────┐
    │ STORAGE │
    │(Redis)  │
    └─────────┘
```

---

## Color Scheme Suggestions

```
For PowerPoint/Presentation:

Light Background:
─────────────────
User:       Blue (#2196F3)
Frontend:   Green (#4CAF50)
Backend:    Orange (#FF9800)
AI/ML:      Purple (#9C27B0)
Storage:    Teal (#009688)
Background: White (#FFFFFF)
Text:       Dark Gray (#333333)

Dark Background:
─────────────────
User:       Light Blue (#64B5F6)
Frontend:   Light Green (#81C784)
Backend:    Light Orange (#FFB74D)
AI/ML:      Light Purple (#BA68C8)
Storage:    Light Teal (#4DB6AC)
Background: Dark (#1E1E1E)
Text:       White (#FFFFFF)

Accent:     Yellow (#FFD54F)
Error:      Red (#EF5350)
Success:    Green (#66BB6A)
```
