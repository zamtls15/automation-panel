import asyncio
from browser_use.llm.ollama.chat import ChatOllama
from browser_use.agent.service import Agent
from browser_use.browser.session import BrowserSession

async def main():
    llm = ChatOllama(model="deepseek-v3.1:671b-cloud", host="http://172.20.224.1:11434")
    browser_session = BrowserSession(headless=True)
    agent = Agent(task="Go to example.com and tell me the page title", llm=llm, browser_session=browser_session)
    result = await agent.run()
    print("RESULT:", result)

asyncio.run(main())
