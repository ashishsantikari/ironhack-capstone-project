# Quick Reference: Presentation Diagrams
## Just the essential, copy-paste ready

---

## 🖥️ 5-Layer Architecture (Recommended)

```
    ┌────────┐
    │  USER  │
    └────┬───┘
         │
    ┌────▼────┐
    │ FRONTEND │
    │ (Astro)  │
    └────┬────┘
         │
    ┌────▼────┐
    │ BACKEND │
    │(FastAPI)│
    └────┬────┘
         │
    ┌────▼────┐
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

## 📊 Component Tree

```
YouTube Q&A Bot
│
├── USER
│   └── Browser
│       └── Chat UI
│
├── FRONTEND (Astro)
│   └── React Chat
│
├── BACKEND (FastAPI)
│   ├── 📹 Video Pipeline
│   │   ├── Download
│   │   ├── Transcribe
│   │   └── Chunk
│   │
│   ├── 🔍 Search Pipeline
│   │   ├── Embed
│   │   ├── Vector Store
│   │   └── Similarity
│   │
│   └── 🤖 Generation
│       ├── Context
│       └── LLM
│
└── STORAGE
    ├── Vector DB
    ├── Files
    └── Memory
```

---

## 🔄 Data Flow

```
INPUT: YouTube URL
  │
  ▼
┌──────────┐
│ DOWNLOAD │
└────┬─────┘
     │
     ▼
┌──────────┐
│TRANSCRIBE│ ───▶ OpenAI Whisper
└────┬─────┘
     │
     ▼
┌──────────┐
│  CHUNK   │
└────┬─────┘
     │
     ▼
┌──────────┐
│  EMBED   │ ───▶ OpenAI Ada-002
└────┬─────┘
     │
     ▼
┌──────────┐
│  STORE   │ ───▶ Vector DB
└─────────┘


QUESTION
  │
  ▼
┌──────────┐
│  EMBED   │ ───▶ OpenAI Ada-002
└────┬─────┘
     │
     ▼
┌──────────┐
│  SEARCH  │ ◀──▶ Vector DB
└────┬─────┘
     │
     ▼
┌──────────┐
│ CONTEXT  │
└────┬─────┘
     │
     ▼
┌──────────┐
│   LLM    │ ───▶ OpenAI GPT-4o
└────┬─────┘
     │
     ▼
 ANSWER
```

---

## 🛠️ Tech Stack

```
┌──────────────┬──────────────┬──────────────┐
│   FRONTEND   │   BACKEND    │      AI      │
├──────────────┼──────────────┼──────────────┤
│   Astro      │   Python     │   GPT-4o     │
│   React      │   FastAPI    │   Ada-002    │
│   TypeScript │   LangChain   │   Whisper    │
│   Tailwind   │   Uvicorn     │   FAISS      │
└──────────────┴──────────────┴──────────────┘

┌──────────────┬──────────────┐
│    STORAGE   │     DATA     │
├──────────────┼──────────────┤
│   Redis      │   yt-dlp     │
│   In-Memory  │   Docker     │
└──────────────┴──────────────┘
```

---

## 🎯 Slide Content Ideas

### Slide 1: Title
```
YouTube Q&A Chatbot
Built with RAG + LangChain
```

### Slide 2: Problem
```
Users want to ask questions about video content
but can't easily search through hours of video

Solution: RAG-based Q&A System
```

### Slide 3: Architecture
```
See 5-layer diagram above
```

### Slide 4: How It Works
```
1. Process Video → Transcribe → Embed → Store
2. Ask Question  → Embed → Search → LLM → Answer
```

### Slide 5: Tech Stack
```
Frontend: Astro + React + TypeScript
Backend:  Python + FastAPI + LangChain
AI:       GPT-4o + Ada-002 + Whisper
Storage:  Redis + Local Files
```

### Slide 6: Demo/Results
```
[Screenshot of working application]
```

### Slide 7: Future Improvements
```
• Multiple video support
• User authentication
• Better UI/UX
• Production deployment
```

---

## 📐 ASCII Art Templates

### Vertical Box
```
┌──────────────┐
│              │
│    TITLE     │
│              │
└──────────────┘
```

### Horizontal Box
```
┌──────┐┌──────┐┌──────┐
│  A   ││  B   ││  C   │
└──────┘└──────┘└──────┘
```

### Tree Node
```
    ┌──────┐
    │ NODE │
    └──┬───┘
       │
       ▼
```

### Arrow
```
─────▶
◀────
──▶
──▶
```

---

## 🎨 Color Palette

```
Primary Colors:
  Blue:    #2196F3  (User, Primary Actions)
  Green:   #4CAF50  (Frontend, Success)
  Orange:  #FF9800  (Backend, Processing)
  Purple:  #9C27B0  (AI/ML, Special)
  Teal:    #009688  (Storage, Data)

Neutral Colors:
  Dark:    #333333  (Text)
  Gray:    #757575  (Secondary Text)
  Light:   #F5F5F5  (Background)
  White:   #FFFFFF  (Cards)

Semantic Colors:
  Success: #4CAF50
  Warning: #FF9800
  Error:   #F44336
  Info:    #2196F3
```

---

## 🔗 URL Reference

```
Development:     http://localhost:4321
API (BFF):       http://localhost:8000
Redis (optional): http://localhost:6379
Redis Insight:   http://localhost:5540
```

---

## 👥 Team/Contact

```
[Your team info here]
```

---

**Last Updated:** 2026-04-16
**Version:** 1.0
