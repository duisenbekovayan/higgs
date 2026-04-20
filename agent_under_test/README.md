# Agent Under Test

This directory vendors the **Deep Research Lite** agent from
<https://github.com/dalidayerkuli/higgsfield-deep-research-hometask>.

**Do not modify any file here.** The framework wraps it — it does not replace
it. The vendored files are:

- `agent.py` — the agent loop and Anthropic adapter
- `tools.py` — `web_search`, `fetch_url`, `extract_quotes`, `finish`
- `run.py` — the single-shot CLI
- `corpus/` — local corpus + `index.json`
- `task.md` — original take-home brief (kept here for reference)

The framework imports `agent_under_test.agent.run_agent` to execute a case
end-to-end. A run produces a trace dict that is persisted to disk and scored
offline, so re-scoring never requires re-calling the agent.
