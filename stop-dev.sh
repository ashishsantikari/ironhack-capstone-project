#!/bin/bash

# Cleanup script for YouTube Q&A Chatbot development processes

echo "🛑 Stopping YouTube Q&A Chatbot services..."

# Kill processes from PID files
if [ -f "logs/bff.pid" ]; then
    BFF_PID=$(cat logs/bff.pid)
    if ps -p $BFF_PID > /dev/null 2>&1; then
        echo "   Stopping BFF (PID: $BFF_PID)..."
        kill $BFF_PID
    fi
    rm logs/bff.pid
fi

if [ -f "logs/frontend.pid" ]; then
    FRONTEND_PID=$(cat logs/frontend.pid)
    if ps -p $FRONTEND_PID > /dev/null 2>&1; then
        echo "   Stopping Frontend (PID: $FRONTEND_PID)..."
        kill $FRONTEND_PID
    fi
    rm logs/frontend.pid
fi

# Fallback: kill by process name
echo "   Cleaning up any remaining processes..."
pkill -f "python -m bff.app" 2>/dev/null || true
pkill -f "astro dev" 2>/dev/null || true

# Stop Docker services (optional)
if command -v docker &> /dev/null; then
    if docker ps | grep -q redis 2>/dev/null; then
        echo "   Stopping Redis..."
        docker compose down 2>/dev/null || docker-compose down 2>/dev/null || true
    fi
fi

echo "✅ All services stopped."
