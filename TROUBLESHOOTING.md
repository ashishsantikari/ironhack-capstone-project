# Troubleshooting Guide

## Common Issues and Solutions

### 1. `/stream` endpoint returns 500 ECONNREFUSED error

**Symptom:**
```
[ERROR] [vite] http proxy error: /stream
AggregateError [ECONNREFUSED]:
```

**Cause:** BFF service is not running

**Solution:**
```bash
# Start the BFF service
.venv/bin/python -m bff.app

# Or use the automated startup script
./start-dev.sh
```

**Verification:**
```bash
# Check if BFF is running on port 8000
lsof -i :8000

# Should show python process listening on port 8000
```

---

### 2. Chat interface stuck in "Thinking..." state

**Symptom:** User sends message, UI shows "Thinking..." but never displays response

**Causes & Solutions:**

#### A. BFF not running (most common)
See issue #1 above

#### B. Backend chatbot not initialized
**Check logs:** Look for initialization errors in BFF logs

**Solution:**
```bash
# Ensure .env file exists with OPENAI_API_KEY
cat .env | grep OPENAI_API_KEY

# Restart BFF service
pkill -f "python -m bff.app"
.venv/bin/python -m bff.app
```

#### C. Redis not running (OPTIONAL - can be ignored)
**Note:** Redis is optional. If not available, the app uses in-memory storage.

**Check:**
```bash
docker ps | grep redis
```

**Solution (optional):**
```bash
# Only needed if you want persistent storage
docker-compose up -d redis

# Otherwise, app will work fine with in-memory database
```

---

### 3. Port already in use errors

**Symptom:**
```
Error: Address already in use
```

**Solution:**
```bash
# Find and kill processes on port 8000 (BFF)
lsof -ti:8000 | xargs kill -9

# Find and kill processes on port 4321 (Frontend)
lsof -ti:4321 | xargs kill -9

# Or use the stop script
./stop-dev.sh
```

---

### 4. Module import errors

**Symptom:**
```
ModuleNotFoundError: No module named 'app'
```

**Solution:**
```bash
# Ensure you're in the project root directory
pwd  # Should end in /capstone-project

# Ensure virtual environment is activated
source .venv/bin/activate

# Reinstall dependencies
pip install -r requirements.txt
```

---

### 5. Frontend build errors

**Symptom:**
```
Error: Cannot find module '@astrojs/react'
```

**Solution:**
```bash
cd web-frontend
rm -rf node_modules package-lock.json
npm install
cd ..
```

---

## Service Health Checks

### Check all services are running:

```bash
# Redis (optional - only if using persistent storage)
docker ps | grep redis
# Should show redis container running, or empty if using in-memory storage

# BFF API (required)
curl http://localhost:8000/health
# Should return: {"status": "healthy"}

# Frontend (required)
curl http://localhost:4321/
# Should return HTML content
```

### View logs:

```bash
# If using start-dev.sh
tail -f logs/bff.log
tail -f logs/frontend.log

# If running manually
# Check terminal output where services were started
```

---

## Complete Reset

If all else fails, perform a complete reset:

```bash
# Stop all services
./stop-dev.sh

# Kill any remaining processes
pkill -f "python -m bff.app"
pkill -f "astro dev"

# Clear Redis data (optional - only if using Redis)
docker-compose down -v
# Note: If using in-memory storage, this step is not needed

# Clear application data
rm -rf data/*

# Restart services
./start-dev.sh
```

---

## Getting Help

When reporting issues, include:

1. **Error messages** from logs (bff.log, frontend.log)
2. **Service status** output from health checks
3. **Environment** (OS, Python version, Node version)
4. **Steps to reproduce** the issue

Check logs at:
- BFF: `logs/bff.log`
- Frontend: `logs/frontend.log`
- Browser console: Open DevTools → Console tab
