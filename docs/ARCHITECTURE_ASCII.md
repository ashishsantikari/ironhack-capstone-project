================================================================================
                    YOUTUBE Q&A CHATBOT - HIGH LEVEL ARCHITECTURE
================================================================================

                              ┌─────────────────────┐
                              │      USER           │
                              │   (Web Browser)    │
                              └──────────┬──────────┘
                                         │
                                         │ HTTP/SSE
                                         ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                           USER INTERFACE LAYER                              │
│  ┌─────────────────────────────────────────────────────────────────────────┐ │
│  │                        Astro Frontend (Port 4321)                      │ │
│  │  ┌─────────────────────────────────────────────────────────────────┐   │ │
│  │  │                      React Components                            │   │ │
│  │  │  • NeonChatbot (Chat Interface)                                 │   │ │
│  │  │  • SSE Event Handling                                           │   │ │
│  │  │  • Message State Management                                     │   │ │
│  │  │  • Loading/Error States                                         │   │ │
│  │  └─────────────────────────────────────────────────────────────────┘   │ │
│  └─────────────────────────────────────────────────────────────────────────┘ │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     │
                              Proxy /stream
                                     │
                                     ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                         BACKEND-FOR-FRONTEND (BFF)                          │
│  ┌─────────────────────────────────────────────────────────────────────────┐ │
│  │                    FastAPI Server (Port 8000)                           │ │
│  │                                                                          │ │
│  │  ┌────────────────┐  ┌────────────────┐  ┌────────────────────────┐    │ │
│  │  │  /chat         │  │  /stream       │  │  /health, /reset      │    │ │
│  │  │  (POST)        │  │  (POST-SSE)    │  │  (GET/POST)           │    │ │
│  │  └───────┬────────┘  └───────┬────────┘  └──────────┬───────────┘    │ │
│  │          │                   │                      │                │ │
│  │          └───────────────────┼──────────────────────┘                │ │
│  │                              │                                       │ │
│  │  ┌───────────────────────────┴────────────────────────────────────┐  │ │
│  │  │                   SSE Stream Handler                             │  │ │
│  │  │  • Event buffering & parsing                                    │  │ │
│  │  │  • Exception handling                                            │  │ │
│  │  │  • Stream termination                                            │  │ │
│  │  └────────────────────────────────┬───────────────────────────────┘  │ │
│  └───────────────────────────────────┼──────────────────────────────────┘ │
└──────────────────────────────────────┼────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                            CORE APPLICATION LAYER                           │
│  ┌─────────────────────────────────────────────────────────────────────────┐ │
│  │                    LangChain Tool Chatbot                              │ │
│  │                                                                          │ │
│  │  ┌───────────────────────┐    ┌────────────────────────────────────┐   │ │
│  │  │   ChatSessionState    │    │       Request Processor            │   │ │
│  │  │  • Conversation history│    │                                     │   │ │
│  │  │  • Video context       │    │  ┌────────────────────────────┐    │   │ │
│  │  │  • Session management  │    │  │   Video Processing         │    │   │ │
│  │  └───────────────────────┘    │  │  • YouTube download        │    │   │ │
│  │                               │  │  • Audio extraction        │    │   │ │
│  │                               │  │  • Transcription           │    │   │ │
│  │                               │  └────────────────────────────┘    │   │ │
│  │                               │                                     │   │ │
│  │                               │  ┌────────────────────────────┐    │   │ │
│  │                               │  │   Question Answering       │    │   │ │
│  │                               │  │  • Semantic retrieval     │    │   │ │
│  │                               │  │  • Context assembly       │    │   │ │
│  │                               │  │  • LLM generation         │    │   │ │
│  │                               │  └────────────────────────────┘    │   │ │
│  │                               └────────────────────────────────────┘   │ │
│  └─────────────────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────┬────────────────────────────────────┘
                                       │
                    ┌──────────────────┼──────────────────┐
                    │                  │                  │
                    ▼                  ▼                  ▼
┌───────────────────────┐  ┌───────────────────────┐  ┌───────────────────────┐
│   VIDEO PROCESSOR    │  │  TEXT EMBEDDINGS      │  │  VECTOR RETRIEVAL     │
│                       │  │                       │  │                       │
│  ┌─────────────────┐  │  │  ┌─────────────────┐  │  │  ┌─────────────────┐  │
│  │ AudioDownloader │  │  │  │ OpenAI Ada-002  │  │  │  │ Similarity     │  │
│  │ • yt-dlp        │  │  │  │ (1536 dimensions)│  │  │  │ Search         │  │
│  └────────┬────────┘  │  │  └────────┬────────┘  │  │  └────────┬────────┘  │
│           │           │  │           │            │  │           │           │
│           ▼           │  │           ▼            │  │           ▼           │
│  ┌─────────────────┐  │  │  ┌─────────────────┐     │  │  ┌─────────────────┐  │
│  │ AudioProcessor │  │  │  │ Vector          │     │  │  │ Top-K Chunks    │  │
│  │ • Whisper API   │  │  │  │ Generation       │     │  │  │ (Context for    │  │
│  │ • Chunking      │  │  │  └─────────────────┘     │  │  │  LLM)            │  │
│  └─────────────────┘  │  │                         │  │  └─────────────────┘  │
└───────────────────────┘  └─────────────────────────┘  └───────────────────────┘
          │                         │                              │
          ▼                         ▼                              │
┌─────────────────────────────────────────────────────────────────────────────┐
│                              DATA LAYER                                     │
│                                                                             │
│  ┌─────────────────────────────┐    ┌─────────────────────────────────┐    │
│  │   VECTOR DATABASE           │    │     LOCAL FILE STORAGE         │    │
│  │                             │    │                                 │    │
│  │   PRIMARY: Redis Vector DB  │    │   data/                         │    │
│  │   • Persistent vectors      │    │   ├── videos/                   │    │
│  │   • Fast similarity search  │    │   ├── transcripts/              │    │
│  │   • Docker container        │    │   ├── embeddings/                │    │
│  │                             │    │   └── chunks/                    │    │
│  │   FALLBACK: In-Memory       │    │                                 │    │
│  │   • Non-persistent          │    │   Session state in memory        │    │
│  │   • No Docker required      │    │                                 │    │
│  └─────────────────────────────┘    └─────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────────────┘

================================================================================
                            EXTERNAL SERVICES
================================================================================

        ┌───────────────────────────────────────┐
        │           OPENAI API                  │
        │                                       │
        │  ┌─────────────────────────────────┐  │
        │  │  GPT-4o (Chat Completion)      │  │
        │  │  • Question answering           │  │
        │  │  • Response generation          │  │
        │  │  • Conversation history         │  │
        │  └─────────────────────────────────┘  │
        │                                       │
        │  ┌─────────────────────────────────┐  │
        │  │  text-embedding-ada-002        │  │
        │  │  • Text vectorization           │  │
        │  │  • 1536 dimensions              │  │
        │  │  • Semantic similarity          │  │
        │  └─────────────────────────────────┘  │
        └───────────────────────────────────────┘

        ┌───────────────────────────────────────┐
        │           YOUTUBE API                 │
        │                                       │
        │  ┌─────────────────────────────────┐  │
        │  │  Video Download (yt-dlp)       │  │
        │  │  • URL validation               │  │
        │  │  • Audio extraction             │  │
        │  │  • Format conversion            │  │
        │  └─────────────────────────────────┘  │
        └───────────────────────────────────────┘

================================================================================
                            DATA FLOW DIAGRAMS
================================================================================

VIDEO PROCESSING FLOW:
─────────────────────
User        Frontend       BFF          Processor      External       VectorDB
  │            │            │               │              │              │
  │──URL──────>│            │               │              │              │
  │            │──POST─────>│               │              │              │
  │            │            │──────────────>│              │              │
  │            │            │               │──Download───>│              │
  │            │            │               │<──Video──────│              │
  │            │            │               │              │              │
  │            │            │               │──Transcribe─>│              │
  │            │            │               │<──Text───────│              │
  │            │            │               │              │              │
  │            │            │               │──Embed──────>│              │
  │            │            │               │<──Vectors────│              │
  │            │            │               │              │              │
  │            │            │<───────────────│              │              │
  │            │──SSE──────>│               │              │              │
  │<──Processed│            │               │              │              │


QUESTION ANSWERING FLOW:
────────────────────────
User        Frontend       BFF          Processor      LLM           VectorDB
  │            │            │               │              │              │
  │──Question─>│            │               │              │              │
  │            │──POST─────>│               │              │              │
  │            │            │──────────────>│              │              │
  │            │            │               │──Search─────>│              │
  │            │            │               │<──Chunks────│              │
  │            │            │               │────────────>│              │
  │            │            │               │<─────────────│              │
  │            │            │<───────────────│              │              │
  │            │──SSE──────>│               │              │              │
  │            │            │               │              │              │
  │            │──SSE──────>│               │              │              │
  │<──Answer───│            │               │              │              │


================================================================================
                            TECHNOLOGY STACK
================================================================================

Frontend:
─────────
  • Astro 6.x         - Static site framework
  • React 19.x        - UI component library
  • TypeScript 5.x    - Type-safe JavaScript
  • Tailwind CSS 4.x  - Utility-first CSS
  • Node.js 22.x      - JavaScript runtime

Backend:
────────
  • Python 3.11       - Core language
  • FastAPI           - REST API framework
  • LangChain         - LLM orchestration
  • Pydantic 2.x      - Data validation
  • Uvicorn           - ASGI server

AI/ML:
──────
  • OpenAI GPT-4o     - Large language model
  • OpenAI Ada-002   - Text embeddings
  • Whisper API       - Speech-to-text (optional)

Data:
─────
  • Redis 7.x         - Vector database (optional)
  • FAISS             - In-memory vectors (fallback)
  • Local filesystem  - Persistent storage

Infrastructure:
──────────────
  • Docker            - Containerization
  • Docker Compose    - Multi-container orchestration

================================================================================
                            PORT CONFIGURATION
================================================================================

  Service          Port     Protocol    Purpose
  ────────────────────────────────────────────────────────
  Frontend         4321     HTTP        User interface
  BFF API          8000     HTTP/REST   Backend API
  Redis            6379     TCP         Vector storage (optional)
  Redis Insight    5540     HTTP        Redis GUI (optional)

================================================================================
                            SECURITY CONSIDERATIONS
================================================================================

  • API keys stored in .env file (not in code)
  • CORS enabled for development
  • Input validation via Pydantic
  • Rate limiting recommended for production
  • HTTPS recommended for production

================================================================================
                            SCALING CONSIDERATIONS
================================================================================

  Horizontal Scaling:
  • BFF can be replicated behind load balancer
  • Redis cluster for distributed vector storage
  • Stateless design enables easy scaling

  Vertical Scaling:
  • Larger GPU instances for LLM inference
  • More CPU cores for video processing
  • Increased RAM for larger models

  Optimization:
  • Cache frequent queries
  • Batch embedding generation
  • Async video processing
  • Connection pooling

================================================================================
