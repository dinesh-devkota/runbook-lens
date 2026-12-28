# Runbook Lens

A local incident triage assistant with retrieval-augmented generation (RAG), two human review steps and a traceable record of decisions. The app finds a relevant runbook, shows its source passages and waits for a reviewer before drafting a response. It never runs operational commands or sends messages.

## Run on a new computer

Use Python 3.11 or 3.12 with SQLite FTS5. The browser application uses the Python standard library. The six fictional runbooks and three skills are included.

```sh
git clone https://github.com/dinesh-devkota/runbook-lens.git
cd runbook-lens
python -m unittest discover -v
python app.py --open
```

Open http://127.0.0.1:8765/ if your browser does not launch. On macOS or Linux, use `python3` if necessary. Stop with Ctrl+C. Run `python app.py --port 8877` to change ports.

## Five-minute walkthrough

1. Enter **Kafka consumer lag is rising on the orders topic**. Choose the incident triage skill. Start offline or select a local model.
2. Check the symptoms, checks and escalation passages from [RB-101](runbooks/RB-101.md). If the topic and consumer group do not fit, reject the sources. Nothing has been sent to a model at this point.
3. Choose **Generate draft**. Check the recommended first step against the source. Review the time thresholds before approving. Edit the wording and keep the source citation.
4. Reload the page and reopen the saved run. A completed decision is final. For a second opinion, start a new run with the shift handoff skill.
5. Ask about a piano lesson. With insufficient evidence the app declines to generate a response.

## Use a local model

Start your local Ollama service, run `ollama list` and reload the page. Choose a locally installed instruction model with structured JSON support. A small model such as `qwen2.5:3b` is a starting point if available. No model download happens in this app.

The model may summarize the reported symptom and prioritize one check. Python assembles the checks, escalation guidance and citations from the reviewed source. Invalid replies or service errors produce a labeled extractive fallback. Offline mode uses the same source passages and review controls without invoking a model.

## Implementation

- [Retrieval and generation](lens.py) use SQLite FTS5 with Porter stemming and BM25 ranking. The selected document is expanded to include all three sections.
- [Skills](skills/) are Markdown prompts for triage, shift handoff and stakeholder briefing. [The loader](skills.py) reads trusted local skill files.
- [Web server](app.py) binds only to loopback. [The client](static/) is plain HTML, CSS and JavaScript.
- [Retrieval fixtures](eval_cases.json) cover 12 in-domain questions and six unrelated requests. The tests also simulate model responses, rejection, invalid citations and restart recovery.

This is a single-user demonstration using synthetic incidents. Keep real customer data, credentials and production logs out of it. The local SQLite database contains questions, retrieved text and review snapshots in plaintext. It stays in the ignored `.local/` directory. Git transfers the code, examples and documentation. Your local model weights and review history stay on your computer.
