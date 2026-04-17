#!/bin/bash

# Development startup script for YouTube Q&A Chatbot
# Starts both BFF backend and Astro frontend
# Redis is optional - if not available, in-memory database will be used

echo "🚀 Starting YouTube Q&A Chatbot Development Environment..."

# Check if .venv exists
if [ ! -d ".venv" ]; then
    echo "❌ Error: .venv not found. Please create virtual environment first:"
    echo "   python -m venv .venv"
    echo "   source .venv/bin/activate"
    echo "   pip install -r requirements.txt"
    exit 1
fi

# Check if node_modules exists
if [ ! -d "web-frontend/node_modules" ]; then
    echo "❌ Error: node_modules not found. Please install frontend dependencies:"
    echo "   cd web-frontend && npm install"
    exit 1
fi

# Check if .env exists
if [ ! -f ".env" ]; then
    echo "⚠️  Warning: .env file not found. Make sure environment variables are set."
fi

# Create log directory
mkdir -p logs

# Try to start Redis (optional)
REDIS_STARTED=false
if command -v docker &> /dev/null; then
    echo "📦 Starting Redis (Docker - optional)..."
    if docker compose up -d redis 2>/dev/null || docker-compose up -d redis 2>/dev/null; then
        REDIS_STARTED=true
        echo "   ✅ Redis started successfully"
    else
        echo "   ⚠️  Could not start Redis - will use in-memory database"
    fi
else
    echo "⚠️  Docker not found - will use in-memory database instead of Redis"
fi

echo "🔧 Starting BFF service on port 8000..."
.venv/bin/python -m bff.app > logs/bff.log 2>&1 &
BFF_PID=$!
echo "   BFF PID: $BFF_PID"

# Wait for BFF to start
sleep 2

echo "🌐 Starting Astro frontend on port 4321..."
cd web-frontend
npm run dev > ../logs/frontend.log 2>&1 &
FRONTEND_PID=$!
echo "   Frontend PID: $FRONTEND_PID"
cd ..

echo ""
echo "✅ Services started successfully!"
echo ""
echo "📋 Service URLs:"
echo "   Frontend:  http://localhost:4321"
echo "   BFF API:   http://localhost:8000"

if [ "$REDIS_STARTED" = true ]; then
    echo "   Redis UI:  http://localhost:5540"
    echo ""
    echo "💾 Vector Storage: Redis (persistent)"
else
    echo ""
    echo "💾 Vector Storage: In-memory (non-persistent)"
fi

echo ""
echo "📊 Process IDs:"
echo "   BFF:       $BFF_PID"
echo "   Frontend:  $FRONTEND_PID"
echo ""
echo "📝 Logs:"
echo "   BFF:       tail -f logs/bff.log"
echo "   Frontend:  tail -f logs/frontend.log"
echo ""
echo "🛑 To stop services:"
echo "   ./stop-dev.sh"
echo "   (or manually: kill $BFF_PID $FRONTEND_PID)"
echo ""

# Save PIDs to file for easy cleanup
echo "$BFF_PID" > logs/bff.pid
echo "$FRONTEND_PID" > logs/frontend.pid

echo "📺 Tailing logs (Ctrl+C to stop viewing logs, services will continue running)..."
echo ""

# Wait and tail logs
sleep 2
tail -f logs/bff.log logs/frontend.log
