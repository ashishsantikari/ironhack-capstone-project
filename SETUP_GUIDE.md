# Development Setup Summary

## Updated: Redis is Now Optional

The application has been updated to make Redis **optional**. If Docker/Redis is not available, the application will automatically fall back to using an **in-memory database**.

### Key Changes

#### 1. **start-dev.sh** - Smart Redis Detection
- Checks if Docker is available
- Attempts to start Redis, but continues if it fails
- Displays clear message about which storage backend is being used
- Shows different URLs based on whether Redis started successfully

#### 2. **stop-dev.sh** - Graceful Redis Handling
- Only attempts to stop Redis if it's actually running
- Won't fail if Docker is not available

#### 3. **README.md** - Clarified Prerequisites
- Docker listed as **optional** (not required)
- Clear explanation of Redis vs in-memory storage
- Updated architecture section to reflect both storage options

#### 4. **TROUBLESHOOTING.md** - Updated Guidance
- Redis marked as optional in all troubleshooting steps
- Added notes that Redis-related errors can be safely ignored
- Clarified that app works fine with in-memory storage

## Storage Comparison

| Feature | Redis (Optional) | In-Memory (Fallback) |
|---------|------------------|----------------------|
| **Requires Docker** | Yes | No |
| **Data Persistence** | Yes (survives restarts) | No (lost on restart) |
| **Setup Complexity** | Medium | None |
| **Performance** | Excellent | Excellent |
| **Best For** | Production, development | Quick testing, no Docker |

## Quick Start

### Minimum Requirements (No Docker)
```bash
# Install dependencies
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd web-frontend && npm install && cd ..

# Start app (uses in-memory storage)
./start-dev.sh
```

### With Redis (Optional)
```bash
# Same as above, but ensure Docker is running
# The start script will automatically detect and use Redis
./start-dev.sh
```

## When to Use Each Option

### Use In-Memory (No Redis) When:
- ✅ Quick development/testing
- ✅ Docker not available
- ✅ Don't need data persistence
- ✅ Experimenting with the app

### Use Redis When:
- ✅ Production deployment
- ✅ Need data persistence across restarts
- ✅ Working on long-term development
- ✅ Testing with large datasets

## What You'll See

### With Redis:
```
🚀 Starting YouTube Q&A Chatbot Development Environment...
📦 Starting Redis (Docker - optional)...
   ✅ Redis started successfully
🔧 Starting BFF service on port 8000...
🌐 Starting Astro frontend on port 4321...

📋 Service URLs:
   Frontend:  http://localhost:4321
   BFF API:   http://localhost:8000
   Redis UI:  http://localhost:5540

💾 Vector Storage: Redis (persistent)
```

### Without Redis:
```
🚀 Starting YouTube Q&A Chatbot Development Environment...
⚠️  Docker not found - will use in-memory database instead of Redis
🔧 Starting BFF service on port 8000...
🌐 Starting Astro frontend on port 4321...

📋 Service URLs:
   Frontend:  http://localhost:4321
   BFF API:   http://localhost:8000

💾 Vector Storage: In-memory (non-persistent)
```

Both configurations work perfectly - the only difference is data persistence!
