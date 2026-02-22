import asyncio
import json
import os
import threading
from datetime import datetime
from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit

app = Flask(__name__)
app.config["SECRET_KEY"] = "automation-panel-secret"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

# Store results in memory
results_store = []
is_running = False


def log(sid, level, message):
    """Send a log entry to the frontend via WebSocket."""
    socketio.emit(
        "log",
        {
            "time": datetime.now().strftime("%H:%M:%S"),
            "level": level,  # info | success | warn | err
            "msg": message,
        },
        to=sid,
    )


def send_data(sid, record):
    """Send a structured data record to the frontend."""
    socketio.emit("data", record, to=sid)


def run_agent(sid, prompt, model_name, settings):
    """Run browser-use agent in a thread and stream logs back."""
    global is_running, results_store
    is_running = True
    results_store = []

    try:
        log(sid, "info", f"Starting browser-use agent...")
        log(sid, "info", f"Model: {model_name}")
        log(sid, "info", f"Headless: {settings.get('headless', True)}")
        log(sid, "info", f"Max steps: {settings.get('maxSteps', 20)}")

        # Build the LLM based on selected model
        llm = build_llm(sid, model_name, settings)
        if llm is None:
            return

        # Run the async browser-use agent
        asyncio.run(run_browser_agent(sid, prompt, llm, settings))

    except Exception as e:
        log(sid, "err", f"Agent crashed: {str(e)}")
    finally:
        is_running = False
        socketio.emit("done", {"records": len(results_store)}, to=sid)


def build_llm(sid, model_name, settings):
    """Build the LangChain-compatible LLM object."""
    try:
        if model_name in ("gemini-2.0-flash", "gemini-1.5-pro"):
            from langchain_google_genai import ChatGoogleGenerativeAI

            api_key = settings.get("apiKey") or os.environ.get("GEMINI_API_KEY", "")
            if not api_key:
                log(sid, "warn", "No Gemini API key found. Using free tier (may be rate-limited).")

            model_id = "gemini-2.0-flash" if model_name == "gemini-2.0-flash" else "gemini-1.5-pro"
            llm = ChatGoogleGenerativeAI(
                model=model_id,
                google_api_key=api_key if api_key else None,
                temperature=0.0,
            )
            log(sid, "success", f"LLM ready: {model_id}")
            return llm

        elif model_name == "gpt-4o-mini":
            from langchain_openai import ChatOpenAI

            api_key = settings.get("apiKey") or os.environ.get("OPENAI_API_KEY", "")
            llm = ChatOpenAI(model="gpt-4o-mini", openai_api_key=api_key, temperature=0.0)
            log(sid, "success", "LLM ready: gpt-4o-mini")
            return llm

        elif model_name == "ollama-local":
            from langchain_ollama import ChatOllama

            base_url = settings.get("baseUrl") or "http://localhost:11434"
            llm = ChatOllama(model="llama3.2", base_url=base_url, temperature=0.0)
            log(sid, "success", f"LLM ready: Ollama at {base_url}")
            return llm

        elif model_name == "claude-3-haiku":
            from langchain_anthropic import ChatAnthropic

            api_key = settings.get("apiKey") or os.environ.get("ANTHROPIC_API_KEY", "")
            llm = ChatAnthropic(model="claude-3-haiku-20240307", anthropic_api_key=api_key, temperature=0.0)
            log(sid, "success", "LLM ready: claude-3-haiku")
            return llm

        else:
            log(sid, "err", f"Unknown model: {model_name}")
            return None

    except ImportError as e:
        log(sid, "err", f"Missing package for {model_name}: {e}")
        log(sid, "warn", f"Run: pip install {get_install_hint(model_name)}")
        return None
    except Exception as e:
        log(sid, "err", f"Failed to build LLM: {e}")
        return None


def get_install_hint(model_name):
    hints = {
        "gemini-2.0-flash": "langchain-google-genai",
        "gemini-1.5-pro": "langchain-google-genai",
        "gpt-4o-mini": "langchain-openai",
        "ollama-local": "langchain-ollama",
        "claude-3-haiku": "langchain-anthropic",
    }
    return hints.get(model_name, "langchain")


async def run_browser_agent(sid, prompt, llm, settings):
    """Async function that runs browser-use and streams results."""
    from browser_use import Agent, Browser, BrowserConfig

    log(sid, "info", "Launching browser...")

    browser_config = BrowserConfig(
        headless=settings.get("headless", True),
    )

    browser = Browser(config=browser_config)

    # Custom callback to stream step logs
    step_logs = []

    class LoggingAgent(Agent):
        async def step(self, *args, **kwargs):
            result = await super().step(*args, **kwargs)
            step_num = len(step_logs) + 1
            step_logs.append(step_num)
            log(sid, "info", f"Step {step_num}: Agent thinking and acting...")
            # Emit intermediate state if available
            if hasattr(self, "state") and self.state:
                try:
                    current_url = self.state.url if hasattr(self.state, "url") else ""
                    if current_url:
                        log(sid, "info", f"Current page: {current_url}")
                except Exception:
                    pass
            return result

    log(sid, "success", "Browser launched. Running agent...")

    agent = LoggingAgent(
        task=prompt,
        llm=llm,
        browser=browser,
        max_actions_per_step=int(settings.get("maxSteps", 20)),
    )

    try:
        result = await agent.run()
        log(sid, "success", "Agent completed task successfully.")

        # Parse and emit the result as structured data
        if result:
            parse_and_emit_result(sid, result, prompt)

    except Exception as e:
        log(sid, "err", f"Agent error: {str(e)}")
    finally:
        await browser.close()
        log(sid, "info", "Browser closed.")


def parse_and_emit_result(sid, result, prompt):
    """Try to parse agent result and emit as structured data records."""
    global results_store

    raw = str(result)

    # Try to extract JSON if present
    try:
        import re
        json_match = re.search(r"\[.*\]|\{.*\}", raw, re.DOTALL)
        if json_match:
            parsed = json.loads(json_match.group())
            if isinstance(parsed, list):
                for i, item in enumerate(parsed):
                    record = item if isinstance(item, dict) else {"value": str(item)}
                    record["_index"] = i + 1
                    record["_task"] = prompt[:60] + ("..." if len(prompt) > 60 else "")
                    results_store.append(record)
                    send_data(sid, record)
                log(sid, "success", f"Parsed {len(parsed)} structured records.")
                return
            elif isinstance(parsed, dict):
                parsed["_task"] = prompt[:60]
                results_store.append(parsed)
                send_data(sid, parsed)
                log(sid, "success", "Parsed 1 structured record.")
                return
    except Exception:
        pass

    # Fallback: emit raw result as a single record
    record = {
        "result": raw[:500] + ("..." if len(raw) > 500 else ""),
        "task": prompt[:80],
        "timestamp": datetime.now().isoformat(),
    }
    results_store.append(record)
    send_data(sid, record)
    log(sid, "info", "Result saved as raw text record.")


# ── WebSocket Events ──────────────────────────────────────────────────────────

@socketio.on("connect")
def on_connect():
    emit("log", {"time": datetime.now().strftime("%H:%M:%S"), "level": "success", "msg": "Connected to Automation Panel server."})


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

    model = data.get("model", "gemini-2.0-flash")
    settings = data.get("settings", {})
    sid = request.sid

    thread = threading.Thread(target=run_agent, args=(sid, prompt, model, settings), daemon=True)
    thread.start()


@socketio.on("stop")
def on_stop():
    global is_running
    is_running = False
    emit("log", {"time": datetime.now().strftime("%H:%M:%S"), "level": "warn", "msg": "Stop requested. Agent will halt after current step."})


# ── HTTP ──────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return open("panel.html").read()


@app.route("/results")
def get_results():
    return json.dumps(results_store), 200, {"Content-Type": "application/json"}


if __name__ == "__main__":
    print("\n🚀 Automation Panel running at http://localhost:5000\n")
    socketio.run(app, host="0.0.0.0", port=5000, debug=False)
