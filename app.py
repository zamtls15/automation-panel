import asyncio
import json
import os
import threading
from datetime import datetime
from flask import Flask, request, jsonify
from flask_socketio import SocketIO, emit
from database import init_db, save_run, finish_run, save_result, save_log, get_history, get_run_results

app = Flask(__name__)
app.config["SECRET_KEY"] = "automation-panel-secret"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

init_db()

is_running = False

def log(sid, run_id, level, message):
    socketio.emit("log", {"time": datetime.now().strftime("%H:%M:%S"), "level": level, "msg": message}, to=sid)
    if run_id:
        save_log(run_id, level, message)

def run_agent(sid, prompt, model_name, settings):
    global is_running
    is_running = True
    run_id = save_run(prompt, model_name)
    try:
        log(sid, run_id, "info", f"Starting agent with model: {model_name}")
        llm = build_llm(sid, run_id, model_name, settings)
        if llm is None:
            finish_run(run_id, "failed")
            return
        asyncio.run(run_browser_agent(sid, run_id, prompt, llm, settings))
        finish_run(run_id, "done")
    except Exception as e:
        log(sid, run_id, "err", f"Agent crashed: {str(e)}")
        finish_run(run_id, "failed")
    finally:
        is_running = False
        socketio.emit("done", {"run_id": run_id}, to=sid)

def build_llm(sid, run_id, model_name, settings):
    try:
        if model_name in ("gemini-2.0-flash", "gemini-1.5-pro"):
            from browser_use.llm.google.chat import ChatGoogle
            api_key = settings.get("apiKey") or os.environ.get("GEMINI_API_KEY", "")
            model_id = "gemini-2.0-flash" if model_name == "gemini-2.0-flash" else "gemini-1.5-pro"
            llm = ChatGoogle(model=model_id, api_key=api_key if api_key else None)
            log(sid, run_id, "success", f"LLM ready: {model_id}")
            return llm
        elif model_name == "ollama-local":
            from browser_use.llm.ollama.chat import ChatOllama
            host = settings.get("baseUrl") or "http://172.20.224.1:11434"
            model = "deepseek-v3.1:671b-cloud"
            llm = ChatOllama(model=model, host=host)
            log(sid, run_id, "success", f"LLM ready: Ollama at {host}")
            return llm
        elif model_name == "gpt-4o-mini":
            from browser_use.llm.openai.chat import ChatOpenAI
            api_key = settings.get("apiKey") or os.environ.get("OPENAI_API_KEY", "")
            llm = ChatOpenAI(model="gpt-4o-mini", api_key=api_key)
            log(sid, run_id, "success", "LLM ready: gpt-4o-mini")
            return llm
        else:
            log(sid, run_id, "err", f"Unknown model: {model_name}")
            return None
    except Exception as e:
        log(sid, run_id, "err", f"Failed to build LLM: {e}")
        return None

async def run_browser_agent(sid, run_id, prompt, llm, settings):
    from browser_use.agent.service import Agent
    from browser_use.browser.session import BrowserSession

    log(sid, run_id, "info", "Launching browser...")
    browser_session = BrowserSession(headless=settings.get("headless", True))
    step_logs = []

    class LoggingAgent(Agent):
        async def step(self, *args, **kwargs):
            result = await super().step(*args, **kwargs)
            step_num = len(step_logs) + 1
            step_logs.append(step_num)
            log(sid, run_id, "info", f"Step {step_num}: Agent acting...")
            return result

    log(sid, run_id, "success", "Browser ready. Running agent...")
    agent = LoggingAgent(task=prompt, llm=llm, browser_session=browser_session,
                         max_actions_per_step=int(settings.get("maxSteps", 20)))

    try:
        result = await agent.run()
        log(sid, run_id, "success", "Agent completed task.")
        if result:
            final = result.final_result()
            if final:
                record = {"result": final, "task": prompt[:80], "timestamp": datetime.now().isoformat()}
                save_result(run_id, record)
                socketio.emit("data", record, to=sid)
                log(sid, run_id, "success", f"Result saved to database.")
    except Exception as e:
        log(sid, run_id, "err", f"Agent error: {str(e)}")
    finally:
        try:
            await browser_session.close()
        except Exception:
            pass
        log(sid, run_id, "info", "Browser closed.")

@socketio.on("connect")
def on_connect():
    emit("log", {"time": datetime.now().strftime("%H:%M:%S"), "level": "success", "msg": "Connected to server."})

@socketio.on("run")
def on_run(data):
    global is_running
    if is_running:
        emit("log", {"time": datetime.now().strftime("%H:%M:%S"), "level": "warn", "msg": "Agent already running."})
        return
    prompt = data.get("prompt", "").strip()
    if not prompt:
        emit("log", {"time": datetime.now().strftime("%H:%M:%S"), "level": "err", "msg": "No prompt provided."})
        return
    sid = request.sid
    thread = threading.Thread(target=run_agent,
        args=(sid, prompt, data.get("model", "ollama-local"), data.get("settings", {})), daemon=True)
    thread.start()

@socketio.on("stop")
def on_stop():
    global is_running
    is_running = False
    emit("log", {"time": datetime.now().strftime("%H:%M:%S"), "level": "warn", "msg": "Stop requested."})

@app.route("/")
def index():
    return open("panel.html").read()

@app.route("/history")
def history():
    return jsonify(get_history())

@app.route("/history/<int:run_id>")
def run_detail(run_id):
    return jsonify(get_run_results(run_id))

if __name__ == "__main__":
    print("\n🚀 Automation Panel running at http://localhost:5000\n")
    socketio.run(app, host="0.0.0.0", port=5000, debug=False)
