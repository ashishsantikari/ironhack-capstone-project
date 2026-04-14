# YouTube Q&A Chatbot - Modern Neon UI

A modern chatbot interface built with Astro's island architecture, featuring a neon-styled design with YouTube video inline playback support.

## Architecture

```
capstone-project/
├── web-frontend/            # Astro frontend (React islands)
│   ├── src/
│   │   ├── components/      # React components
│   │   │   └── NeonChatbot.tsx  # Main chatbot UI
│   │   ├── pages/
│   │   │   └── index.astro
│   │   └── styles/
│   │       └── global.css
│   └── astro.config.mjs
│
├── bff/
│   └── app.py            # FastAPI BFF layer
│
└── app/                  # Existing Python codebase (not modified)
    ├── langchain_chatbot.py
    ├── request_processor.py
    └── ...
```

## Setup

### 1. Start the BFF Server

```bash
cd /Users/ashishsantikari/Documents/git/work/experiments/ironhack-aie/capstone-project
source .venv/bin/activate
python -m bff.app
```

BFF runs on `http://localhost:8000`

### 2. Start the Astro Frontend

```bash
cd web-frontend
npm run dev
```

Frontend runs on `http://localhost:3000`

## Features

- **Modern Neon Design**: Dark theme with cyan/purple/pink neon accents
- **YouTube Inline Playback**: Videos play directly in the chat interface
- **Chat History**: Maintains conversation context
- **Source Citations**: Shows transcript chunks with timestamps
- **Streaming Support**: Real-time response streaming via SSE
- **Astro Islands**: React components hydrate on client-side

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/status` | Current video status |
| POST | `/chat` | Send message |
| POST | `/chat/stream` | Stream responses |
| POST | `/reset` | Reset session |

## Tech Stack

- **Frontend**: Astro + React + TailwindCSS
- **BFF**: FastAPI
- **Backend**: LangChain + existing Python codebase
- **UI**: Modern neon aesthetic with glassmorphism effects