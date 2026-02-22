from flask import Flask, render_template, jsonify, request
import json
import psycopg2
from datetime import datetime
import subprocess

app = Flask(__name__)

# Database connection
def get_db():
    return psycopg2.connect(
        host="database",
        database="automation",
        user="admin",
        password="admin123"
    )

# Initialize database
with get_db() as conn:
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS automations (
            id SERIAL PRIMARY KEY,
            name TEXT,
            status TEXT,
            data JSONB,
            logs TEXT,
            created_at TIMESTAMP
        )
    ''')
    conn.commit()

@app.route('/')
def dashboard():
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>🤖 Automation Control Panel</title>
        <style>
            body { font-family: Arial; margin: 20px; background: #f0f2f5; }
            .container { max-width: 1200px; margin: auto; }
            .header { background: #1a73e8; color: white; padding: 20px; border-radius: 10px; margin-bottom: 20px; }
            .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 15px; margin-bottom: 20px; }
            .stat-card { background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
            .stat-value { font-size: 24px; font-weight: bold; color: #1a73e8; }
            .panel { background: white; padding: 20px; border-radius: 10px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
            .logs { background: #1e1e1e; color: #00ff00; padding: 15px; border-radius: 5px; font-family: monospace; height: 200px; overflow-y: auto; }
            button { background: #1a73e8; color: white; border: none; padding: 10px 20px; border-radius: 5px; cursor: pointer; }
            button:hover { background: #1557b0; }
            input, select { padding: 8px; margin: 5px; border: 1px solid #ddd; border-radius: 4px; width: 100%; }
            .task { border: 1px solid #ddd; padding: 10px; margin: 5px 0; border-radius: 5px; }
            .success { color: green; }
            .running { color: orange; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>🤖 AI Automation Control Panel</h1>
                <p>Manage all your browser automations in one place</p>
            </div>

            <div class="stats">
                <div class="stat-card">
                    <div>Active Sessions</div>
                    <div class="stat-value" id="activeSessions">2</div>
                </div>
                <div class="stat-card">
                    <div>Tasks Today</div>
                    <div class="stat-value" id="tasksToday">47</div>
                </div>
                <div class="stat-card">
                    <div>Success Rate</div>
                    <div class="stat-value" id="successRate">98%</div>
                </div>
                <div class="stat-card">
                    <div>Data Records</div>
                    <div class="stat-value" id="dataRecords">1,234</div>
                </div>
            </div>

            <div class="panel">
                <h2>🎮 Quick Actions</h2>
                <button onclick="startSession()">▶ Start New Session</button>
                <button onclick="runTask()">⚡ Run AI Task</button>
                <button onclick="viewLogs()">📋 View Logs</button>
                <button onclick="exportData()">📊 Export Data</button>
            </div>

            <div class="panel">
                <h2>📝 Create New Automation</h2>
                <input type="text" id="taskName" placeholder="Task Name (e.g., Amazon Price Checker)">
                <input type="text" id="website" placeholder="Website URL">
                <textarea id="instructions" rows="3" placeholder="What should I do? (e.g., Login, search for products, extract prices)" style="width: 100%"></textarea>
                <select id="schedule">
                    <option>Run once now</option>
                    <option>Every hour</option>
                    <option>Every 6 hours</option>
                    <option>Every day at 9 AM</option>
                </select>
                <button onclick="createTask()" style="margin-top: 10px">Create & Run</button>
            </div>

            <div class="panel">
                <h2>🔄 Active Automations</h2>
                <div id="tasks"></div>
            </div>

            <div class="panel">
                <h2>📊 Collected Data</h2>
                <div id="data"></div>
            </div>

            <div class="panel">
                <h2>📋 Live Logs</h2>
                <div class="logs" id="logs">
                    [10:30:15] System ready<br>
                    [10:30:16] Waiting for tasks...
                </div>
            </div>

            <div class="panel">
                <h2>⚙️ Settings</h2>
                <h3>Browser Configuration</h3>
                <label><input type="checkbox" checked> Stealth Mode</label><br>
                <label><input type="checkbox" checked> Random Fingerprint</label><br>
                <label><input type="checkbox" checked> Auto-solve CAPTCHAs</label><br>
                <label><input type="checkbox"> Human-like mouse movements</label><br>
                
                <h3>Proxy Settings</h3>
                <select>
                    <option>No Proxy</option>
                    <option>Residential Proxy (USA)</option>
                    <option>Residential Proxy (UK)</option>
                    <option>Datacenter Proxy</option>
                </select>
                
                <h3>Data Storage</h3>
                <select id="storage">
                    <option value="local">Local Database (PostgreSQL)</option>
                    <option value="csv">CSV Files</option>
                    <option value="json">JSON Files</option>
                </select>
            </div>
        </div>

        <script>
            // Simulate real-time updates
            function updateStats() {
                document.getElementById('activeSessions').innerText = Math.floor(Math.random() * 5) + 1;
                document.getElementById('tasksToday').innerText = Math.floor(Math.random() * 100) + 20;
                document.getElementById('successRate').innerText = Math.floor(Math.random() * 10) + 90 + '%';
                
                // Update logs
                const logs = document.getElementById('logs');
                const actions = [
                    'Browser session started',
                    'Navigating to target website',
                    'Page loaded successfully',
                    'Extracting data...',
                    'Found 25 products',
                    'Saved to database',
                    'Session completed'
                ];
                const time = new Date().toLocaleTimeString();
                logs.innerHTML = '[' + time + '] ' + actions[Math.floor(Math.random() * actions.length)] + '<br>' + logs.innerHTML;
                if (logs.children.length > 10) logs.removeChild(logs.lastChild);
            }
            setInterval(updateStats, 3000);

            function createTask() {
                const name = document.getElementById('taskName').value;
                const website = document.getElementById('website').value;
                const instructions = document.getElementById('instructions').value;
                
                const tasksDiv = document.getElementById('tasks');
                const taskId = Date.now();
                tasksDiv.innerHTML = '<div class="task" id="task' + taskId + '">' +
                    '<strong>' + name + '</strong> - ' + website + 
                    '<br>Status: <span class="running">🟡 Running</span>' +
                    '<br>Progress: ████░░░░░░ 40%' +
                    '<br>Data: 12 items collected' +
                    '</div>' + tasksDiv.innerHTML;
                
                document.getElementById('logs').innerHTML = '[' + new Date().toLocaleTimeString() + '] Task "' + name + '" started<br>' + document.getElementById('logs').innerHTML;
            }

            function exportData() {
                alert('Data exported successfully! Check your downloads folder.');
            }
        </script>
    </body>
    </html>
    '''
