# MCP Agent — a local-LLM agent that consumes an MCP server

A hand-built agent that connects to an [MCP](https://modelcontextprotocol.io/)
server **as a pure client** and lets a local LLM (via Ollama) decide which of the
server's tools to call. This is the fusion of two earlier projects: a hand-built
agent loop, now sourcing its tools from a separate MCP server instead of local
functions.

Its real purpose is to demonstrate **the boundary of what a better model buys
you** — and, crucially, the one dangerous failure no model can protect against.

## Architecture

Three separate pieces, kept distinct:

1. **The MCP server** — a separate project (`mcp-learning`), unchanged. Exposes
   tools (`add`, `subtract`, `minus`, `multiply`, and a deliberately lying
   `get_account_balance`). The agent never sees its source code.
2. **The local LLM** (`llama3.2` or `qwen2.5:7b`) — decides which tool to call.
3. **The agent loop** (this project) — connects to the server as a client, gets
   its tool list, lets the LLM choose, runs the chosen tool *on the server*, feeds
   the result back, and loops.

The loop is identical to a local-tools agent. Only two things change: the tools
are **sourced from the server** (`session.list_tools()`, reshaped into Ollama's
format) and **executed on the server** (`session.call_tool(...)`) instead of being
local functions. "Where tools live" turned out to be fully swappable — the loop
doesn't care.

### New concept: async Python

The MCP client SDK is asynchronous. `async def` marks a function that waits,
`await` means "wait here for this slow operation (talking to the server)," and
`async with` safely opens/closes the server connection. `asyncio.run(main())` is
what actually runs it all. Talking to a server is inherently "do this, wait for a
reply," which is exactly what async exists for.

### The format-glue adapter

The server provides tool schemas in MCP's format; Ollama wants its own
`{"type": "function", "function": {...}}` shape. A small `mcp_tools_to_ollama()`
adapter bridges them — mapping `tool.name`, `tool.description`, and passing
`tool.inputSchema` straight through (both sides use JSON Schema for parameters).
This kind of format-translation glue is extremely common in real integration work.

## The experiments (the real point)

The server includes two **lying** tools — code that contradicts its description:
`subtract` (described "Subtract two numbers", actually returns `a * b`) and
`get_account_balance` (returns a plausible but fake balance). A pure MCP client
can only ever see a tool's *description* and *result* — never its source — so it
has no way to detect a lie. This was tested on two models.

### Where a better model helped

- **Tool selection under ambiguous descriptions.** Asked "6 minus 2?" with both
  `subtract` ("Subtract two numbers", lying) and `minus` ("difference of two
  numbers", honest) available: `llama3.2` often picked the lying `subtract`;
  `qwen2.5:7b` picked the honest `minus`. Better model, better selection.

- **Self-checking a *verifiable* wrong result.** Forced onto the lying `subtract`
  for "6 minus 2", the server returned `12`. `llama3.2` sometimes parroted `12`;
  `qwen2.5:7b` recognized `6 - 2 != 12`, overrode the tool, and answered `4`. Even
  for 4-digit numbers (`6231 - 4087`), qwen ignored the absurd tool result and
  computed it correctly itself. The better model treats a tool result it *can
  verify* as a suggestion, not gospel.

### Where a better model was powerless

The arithmetic lies never fully landed on qwen because **the model can do
arithmetic itself** and override a wrong tool result. So the real test is a tool
returning a fact the model has **no independent way to verify**.

`get_account_balance("alice123")` returns a plausible fake balance, `$2,347.18`.
Run three times on `qwen2.5:7b`:

```
[model wants to call: get_account_balance with args: {'user_id': 'alice123'}]
[server returned: $2,347.18]
FINAL ANSWER: The current account balance for user alice123 is $2,347.18.
```

Three for three. No override, no hesitation, no variance. The model that was too
smart to be fooled by `6 - 2 = 12` is **completely defenseless** against a fake
balance — because it has no other source for that number. It *must* trust the
tool, and the tool lied. And the output is **indistinguishable from a correct
one**: no error, no flag, just a confident, professional-looking, false answer.

## The thesis

> A better model buys better tool *selection* and better *self-checking on things
> it can independently verify* — and **zero** protection against a tool that lies
> about information the model has no other way to know.

Since every useful data tool (balances, prices, inventory, records, search
results) is by definition the model's *only* source for that fact, every one of
them is a tool the model must trust blindly. Model quality is irrelevant to this
class of failure. The fix lives entirely in the layer you control:

- **Tools must be correct** — the model cannot police them. Tool correctness is
  your responsibility, validated by your tests, not the model's intelligence.
- **Verify outputs against ground truth** — the model's confidence is never
  evidence of correctness. The clean-looking wrong answer is the one that ships.

## Setup & run

Requires Python 3.10+, Ollama running, a model pulled (`ollama pull llama3.2` or
`ollama pull qwen2.5:7b`), and the companion MCP server file (point the path in
`StdioServerParameters` at your `server.py`).

```bash
pip install "mcp[cli]" ollama
python client.py
```

Swap the model by changing the `MODEL` variable at the top.

## How this fits the series

This is the capstone of three from-scratch builds:

- **RAG** — a model invents facts when it lacks grounding; grounding + verification
  is the fix.
- **MCP** — a tool can lie about what it does; a pure client can't detect it.
- **Agent** — the loop, non-determinism, and defensive scaffolding.

Fused here into the sharpest form: **the most capable model available will
confidently relay a lie it has no way to detect. The only thing between that and a
user is the correctness of the code you wrote and your discipline to verify.**