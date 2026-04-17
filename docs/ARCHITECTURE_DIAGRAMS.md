# System Architecture Diagram

This document contains high-level architecture diagrams for the YouTube Q&A Chatbot system.

## Mermaid Diagram (Recommended)

```mermaid
graph TB
    subgraph "User Interface Layer"
        UI["🌐 Astro Frontend<br/>(Port 4321)"]
        Chatbot["💬 NeonChatbot<br/>(React Component)"]
    end

    subgraph "Backend-for-Frontend (BFF)"
        BFF["⚡ FastAPI BFF<br/>(Port 8000)"]
        StreamHandler["📡 SSE Stream<br/>Handler"]
    end

    subgraph "Core Application Layer"
        ChatbotCore["🤖 LangChain Chatbot<br/>(ChatSessionState)"]
        RequestProcessor["🔄 Request Processor"]
    end

    subgraph "Processing Pipeline"
        VideoProcessor["📹 Video Processor<br/>(Audio + Text)"]
        Embeddings["🔢 Text Embeddings<br/>(OpenAI Ada)"]
        Retrieval["🔍 Vector Retrieval<br/>(Similarity Search)"]
    end

    subgraph "Data Layer"
        VectorDB["🗄️ Vector Database<br/>(Redis or In-Memory)"]
        FileStorage["💾 Local File Storage<br/>(data/)"]
    end

    subgraph "External Services"
        OpenAI["🤖 OpenAI API<br/>(GPT-4o, Ada)"]
        YouTube["📺 YouTube API<br/>(Video Download)"]
    end

    %% User Flow
    User([👤 User]) --> UI
    UI --> Chatbot
    Chatbot -->|"HTTP POST /stream"| BFF
    Chatbot -->|"Server-Sent Events"| SSEStream["📨 SSE Stream<br/>to Frontend"]

    %% BFF Processing
    BFF --> StreamHandler
    StreamHandler --> ChatbotCore

    %% Chatbot Processing
    ChatbotCore --> RequestProcessor

    %% Video Processing Path
    RequestProcessor -->|YouTube URL| VideoProcessor
    VideoProcessor -->|Audio| FileStorage
    VideoProcessor -->|Transcription| Embeddings
    Embeddings --> VectorDB

    %% Question Answering Path
    RequestProcessor --> Retrieval
    Retrieval --> VectorDB
    Retrieval -->|Context Chunks| ChatbotCore
    ChatbotCore -->|LLM Response| StreamHandler

    %% External APIs
    VideoProcessor --> YouTube
    Embeddings --> OpenAI
    ChatbotCore --> OpenAI

    style User fill:#e1f5fe
    style UI fill:#b3e5fc
    style BFF fill:#c8e6c9
    style ChatbotCore fill:#dcedc8
    style OpenAI fill:#fff9c4
    style YouTube fill:#ffecb3
    style VectorDB fill:#f3e5f5
```

## Component Diagram

```mermaid
graph LR
    subgraph "Frontend"
        A[Astro App] --> B[React Components]
        B --> C[NeonChatbot]
    end

    subgraph "Backend"
        D[FastAPI BFF] --> E[Request Processor]
        E --> F[LangChain Chatbot]
        F --> G[RAG Chain]
        G --> H[Retrieval QA]
    end

    subgraph "Services"
        I[OpenAI API] 
        J[YouTube API]
        K[Vector DB]
    end

    C -->|POST /stream| D
    D -->|JSON/SSE| C
    F --> I
    E --> J
    H --> K
    G --> I

    style A fill:#b3e5fc
    style D fill:#c8e6c9
    style I fill:#fff9c4
```

## Data Flow Diagram

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant B as BFF
    participant P as Processor
    participant V as VectorDB
    participant O as OpenAI
    participant Y as YouTube

    %% Video Processing Flow
    rect rgb(200, 230, 200)
        Note over U,V: VIDEO PROCESSING FLOW
        U->>F: Submit YouTube URL
        F->>B: POST /stream {"url": "..."}
        B->>P: process_video(url)
        P->>Y: Download video
        Y-->>P: Video file
        P->>P: Extract audio
        P->>P: Transcribe audio
        P->>P: Generate chunks
        P->>P: Create embeddings
        P->>V: Store vectors
        V-->>P: Success
        P-->>B: Streaming progress
        B-->>F: SSE: video_processed
    end

    %% Question Answering Flow
    rect rgb(220, 220, 255)
        Note over U,O: QUESTION ANSWERING FLOW
        U->>F: Ask question
        F->>B: POST /stream {"question": "..."}
        B->>P: answer_question(question)
        P->>V: Semantic search
        V-->>P: Relevant chunks
        P->>O: LLM answer(chunks + question)
        O-->>P: Generated answer
        P-->>B: Streaming response
        B-->>F: SSE: final {"answer": "..."}
        F-->>U: Display answer
    end
```

## System Components

```mermaid
mindmap
  root((YouTube Q&A<br/>Chatbot))
    Frontend
      Astro Framework
      React Components
      NeonChatbot UI
      Tailwind CSS
      Server-Sent Events
    BFF Layer
      FastAPI Server
      Stream Handler
      Error Handling
      CORS Middleware
    Core Logic
      LangChain
      ChatSessionState
      Request Processor
      RAG Chain
    Processing
      Audio Downloader
      Audio Processor
      Text Embeddings
      Vector Retrieval
    Data Storage
      Redis Vector DB
      In-Memory Fallback
      Local File Storage
      Session State
    External APIs
      OpenAI GPT-4o
      OpenAI Ada-002
      YouTube API
```

## Infrastructure

```mermaid
graph TB
    subgraph "Development Environment"
        DEV["🖥️ Developer Machine"]
        DEV --> |HTTP| FRONTEND
        
        subgraph "Services (Ports)"
            FRONTEND["🎨 Frontend<br/>4321"]
            BFF["⚡ BFF API<br/>8000"]
            REDIS["🗄️ Redis<br/>6379"]
        end

        FRONTEND --> |Proxy| BFF
        BFF --> |Optional| REDIS
    end

    subgraph "Cloud Services"
        OPENAI["🤖 OpenAI API"]
        YOUTUBE["📺 YouTube"]
    end

    BFF --> |LLM Calls| OPENAI
    BFF --> |Video Download| YOUTUBE

    style DEV fill:#e3f2fd
    style OPENAI fill:#fff9c4
    style YOUTUBE fill:#ffecb3
    style REDIS fill:#f3e5f5
```

## Tech Stack Summary

```mermaid
graph LR
    subgraph "Frontend"
        F1[Astro]
        F2[React 19]
        F3[TypeScript]
        F4[TailwindCSS]
    end

    subgraph "Backend"
        B1[Python 3.11]
        B2[FastAPI]
        B3[LangChain]
        B4[Pydantic]
    end

    subgraph "AI/ML"
        A1[OpenAI GPT-4o]
        A2[OpenAI Ada-002]
        A3[FAISS/Redis]
    end

    subgraph "Infrastructure"
        I1[Uvicorn]
        I2[Docker]
        I3[Redis]
    end

    F1 --> F2
    F2 --> F3
    F3 --> F4
    B1 --> B2
    B2 --> B3
    B3 --> A1
    B3 --> A2
    B3 --> A3
    B2 --> I1
    I1 --> I2
    A3 --> I3
```

## Deployment View

```mermaid
graph TB
    subgraph "Container Orchestration"
        Docker["🐳 Docker Compose"]
    end

    subgraph "Application Containers"
        Frontend["🎨 Astro Frontend<br/>Node.js 22"]
        BFF["⚡ FastAPI BFF<br/>Python 3.11"]
        Redis["🗄️ Redis Vector DB<br/>Redis 7"]
    end

    subgraph "Data"
        Data["💾 Local Data<br/>(data/)"]
    end

    subgraph "External"
        OpenAI["🤖 OpenAI API"]
        YouTube["📺 YouTube API"]
    end

    Docker --> Frontend
    Docker --> BFF
    Docker --> Redis
    BFF --> Data
    BFF --> Redis
    BFF --> OpenAI
    BFF --> YouTube

    style Docker fill:#e3f2fd
    style OpenAI fill:#fff9c4
    style YouTube fill:#ffecb3
```
