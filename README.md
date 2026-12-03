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

## The orchestration

This is the heart of it. I wired the agents as a LangGraph state machine, and this picture is exported straight from the compiled graph, so it's what actually runs.

<p align="center">
  <img src="assets/research_graph.png" alt="Compiled LangGraph graph: supervisor, researcher, writer and critiquer" width="560">
</p>

| Agent | Job |
|---|---|
| **Supervisor** | Reads the shared state and decides who goes next. Plain Python rules, so routing is instant, free and testable |
| **Researcher** | Searches the web and condenses the top results into cited notes |
| **Writer** | Drafts from those notes, then revises using the reviewer's feedback |
| **Critiquer** | Scores coverage, evidence, structure, clarity and actionability, then approves or sends it back |

## See it in action

Everything below is the same question: how attention works in a Transformer.

<table>
  <tr>
    <td width="50%" valign="top"><img src="assets/orchestration.gif" alt="Handoffs between the four agents drawing themselves"><br><sub><b>Live handoffs.</b> The route draws itself as agents pass work along.</sub></td>
    <td width="50%" valign="top"><img src="assets/send-back-loop.png" alt="Example route where a draft is sent back and rewritten"><br><sub><b>The send-back loop.</b> The app's example route: rejected, rewritten, approved.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="assets/live-research.png" alt="Research notes with source links shown while the writer works"><br><sub><b>Research lands first.</b> Read the notes while the writer is still writing.</sub></td>
    <td valign="top"><img src="assets/live-draft.png" alt="Draft shown while the critiquer reviews it"><br><sub><b>Then the draft.</b> You see it while the critiquer is judging it.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="assets/report.gif" alt="Scrolling through the finished report"><br><sub><b>The report.</b> Structured, readable and downloadable.</sub></td>
    <td valign="top"><img src="assets/research-notes.png" alt="Research notes tab with sources"><br><sub><b>The receipts.</b> The notes behind the report, with links.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="assets/step-log.png" alt="Step log listing what each agent did"><br><sub><b>Step log.</b> What each agent did, in order.</sub></td>
    <td valign="top"><img src="assets/review.png" alt="Reviewer's note on the approved draft"><br><sub><b>Reviewer's verdict.</b></sub><br><br><img src="assets/settings.png" alt="Run settings with step limit, model and key status"><br><sub><b>Run settings.</b> Step limit, model, key check.</sub></td>
  </tr>
</table>

The same run in the terminal:

```text
[1] SUPERVISOR next: researcher
[2] RESEARCHER found: - For each token in the input sequence, the model computes three vectors...
[3] SUPERVISOR next: writer
[4] WRITER draft 1: 8440 characters
[5] CRITIQUER verdict: approved
[6] SUPERVISOR next: end | The report passed review
```

## What I built into it

**Agent orchestration.** A `StateGraph` with conditional routing, a revision loop and a typed shared state. Notes and warnings accumulate through reducers, and a step limit stops runaway loops.

**Control flow you can trust.** The reviewer has to answer `VERDICT: APPROVE` or `VERDICT: REVISE`. Anything unclear counts as not approved, so "I cannot approve this" never slips through as a yes.

**Failure handling.** Search down? It carries on and labels the report as unsourced. Summary fails? It falls back to raw excerpts. Output cut off? You get a warning. API rejects the key or rate limits you? You get a readable message, not a stack trace dumped on screen.

**Swappable services.** The model and the search tool are plain functions passed into the graph. That's why the whole workflow can be tested with fakes.

**Safety basics.** API keys are redacted from error details, HTML is escaped, prompts tell the model to ignore instructions hidden in web text, and only free models are allowed.

**A custom live UI.** The four-lane diagram is my own HTML and CSS generated from Python, animated, mobile-aware and respectful of reduced-motion settings. No custom JavaScript.

**Tests.** 88 of them, covering routing, verdict parsing, failure paths, the UI and a full end-to-end run, with network access blocked.

## Tech stack

| Area | What I used |
|---|---|
| **Language** | Python 3.12 |
| **Agent orchestration** | LangGraph 1.2 `StateGraph`: four nodes, conditional edges, a revision loop, a step limit and streamed state updates |
| **Shared state** | `TypedDict` and `Literal` types, with `operator.add` reducers that accumulate notes and warnings |
| **LLM framework** | LangChain: `ChatOpenAI` from `langchain-openai`, `TavilySearch` from `langchain-tavily`, tool errors from `langchain-core` |
| **LLM** | NVIDIA Nemotron 3 Ultra (free tier) by default; any OpenRouter `:free` model can replace it |
| **LLM API** | OpenRouter's OpenAI-compatible chat completions API, with the `openai` SDK for typed errors |
| **Retrieval (RAG-style)** | Live web search through the Tavily API; excerpts are summarised into cited notes that ground the writer's prompt |
| **Prompt engineering** | Separate role prompts, a fixed report outline, revision prompts, a strict verdict format and instructions to ignore commands found in source text |
| **Reliability** | Timeouts, retries, truncation detection, fallbacks when search or summarising fails, and a thread pool to bound search time |
| **Security** | Keys kept in `.env`, redacted from error details, HTML escaping, a free-model-only guard and a `localhost`-only server |
| **Configuration** | `python-dotenv`, environment variables, `.streamlit/config.toml` |
| **Frontend** | Streamlit 1.67: forms, tabs, popovers, metrics, session state, live redraws and file download |
| **Styling** | Custom theme, hand-written CSS with animations, reduced-motion and mobile rules, generated HTML, self-hosted Libre Franklin, SVG favicon |
| **Testing** | pytest 9, Streamlit `AppTest`, fake model and search services, mocked HTTP transport with `httpx2`, network blocked |
| **Tooling** | `uv` with a lockfile, Mermaid graph export through mermaid.ink |

## Model comparison

Why not just ask a chatbot? Here's the question I test with:

> **Explain how the attention mechanism in a Transformer-based Large Language Model works. How do Query, Key and Value vectors interact to determine which tokens receive attention, and how does this process help the model understand context?**

"Conventional" here means a lower-capability model answering directly, with no tools and no second pass.

| | Conventional model | Round Trip |
|---|---|---|
| Facts come from | Whatever the model remembers | A fresh web search with source links |
| Quality check | None | A separate reviewer with five criteria |
| Weak answer | You notice and ask again | It gets sent back and rewritten |
| What you can see | Final text | Notes, steps, review and verdict |
| Cost | One quick request | 3 to 6 requests, 1 search, a longer wait |

## Where it falls short

- One search per report, working from short excerpts of the top three results. The reviewer can't ask for more research.
- Claims aren't checked against the full source pages, so verify anything important.
- A third draft doesn't get reviewed, and it's labelled that way.
- It runs locally. No login, no hosting.

## Run it

You'll need [uv](https://docs.astral.sh/uv/), an [OpenRouter](https://openrouter.ai/) key and a [Tavily](https://tavily.com/) key.

```bash
uv sync
cp .env.example .env
uv run streamlit run app.py
```

Put your keys in `.env` and open http://localhost:8501.

| Variable | What it's for |
|---|---|
| `OPENROUTER_API_KEY` | The language model |
| `TAVILY_API_KEY` | Web search |
| `OPENROUTER_MODEL` | Optional. Any model ID ending in `:free` |

`uv run pytest` runs the tests. Your topic goes to Tavily and OpenRouter, so keep anything sensitive out.
