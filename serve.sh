#!/bin/bash
# serve.sh - Quick localhost launcher for cloned sites

SITE=${1:-""}
PORT=${2:-3000}

if [ -z "$SITE" ]; then
    echo "Usage: ./serve.sh <domain> [port]"
    echo "Example: ./serve.sh example.com 3000"
    echo ""
    echo "Available cloned sites:"
    ls -1 output/ 2>/dev/null || echo "  No sites cloned yet"
    exit 1
fi

if [ ! -d "output/$SITE" ]; then
    echo "Error: output/$SITE not found"
    echo "Available sites:"
    ls -1 output/ 2>/dev/null
    exit 1
fi

echo "Serving $SITE on http://localhost:$PORT"
echo "Press Ctrl+C to stop"
cd "output/$SITE" && python3 -m http.server $PORT
