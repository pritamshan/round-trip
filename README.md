# Round Trip

**I built a team of AI agents that researches a topic, writes the report, and then argues with itself about whether it's good enough.**

You give it one question. A researcher goes to the web, a writer drafts, a reviewer reads it and either passes it or throws it back. And you don't stare at a spinner while that happens. You watch every handoff, live.

`Python` `LangGraph` `LangChain` `LLM APIs` `OpenRouter` `Tavily` `Retrieval` `Streamlit` `pytest`

![Round Trip running a research question from start to approved report](assets/demo.gif)

<sub>A real run, waiting time cut out. 102 seconds from question to approved report.</sub>

## What it does

- Takes a question and runs a **four-agent workflow** on it
- Pulls **live web results** and turns them into notes with source links
- Writes a structured report: summary, background, findings, analysis, implications, conclusion and next actions
- **Reviews its own work** on five criteria and rewrites when it fails, up to three drafts
- Shows the **whole route on screen** as it happens, plus the notes, drafts and reviewer comments
- Lets you **download** the finished report
