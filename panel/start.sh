#!/bin/bash
# Run from your automation-panel directory

cd "$(dirname "$0")"

echo "Installing dependencies..."
pip install flask flask-socketio eventlet langchain-google-genai

echo ""
echo "Starting Automation Panel..."
echo "Open http://localhost:5000 in your browser"
echo ""

python app.py
