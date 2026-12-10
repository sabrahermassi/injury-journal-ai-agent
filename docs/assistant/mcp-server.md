# MCP server (Project 4, step 13)

MCP (Model Context Protocol) is a standard way for an AI assistant to use outside tools. With this
server, Claude Desktop, Claude Code or Cursor can search and question your injury journal: you ask
"what did my notes say about my knee in March?" in Claude Desktop, its model calls `askNotes`, and
the tool runs here, on your machine, on your database.

Code: `app/assistant/mcp_server.py`. Tests: `tests/assistant/test_mcp_server.py`.

## What it offers

| Tool | What it does |
|---|---|
| `searchNotes` | Finds notes and lists them, with filters |
| `askNotes` | Answers a question about the notes, with quotes |
| `askDatabase` | Counts and ranks with one read-only SELECT |

They are the same tools the agent uses, from the same registry: same arguments, same checks, same
30 second timeout. The agent is unchanged.

`addNote` and `rememberFact` are not offered. A test fails if a tool that writes is ever exposed.

## Run it

Postgres and Ollama must be running (askNotes and searchNotes use the local models).

```
uv run --env-file .env python -m app.assistant.mcp_server
```

It waits for a client on stdin. You normally don't start it yourself: the client starts it.

## Connect Claude Desktop

1. Find the absolute paths: `which uv` and, in the repo, `pwd`.
2. Claude Desktop → Settings → Developer → Edit Config. It opens `claude_desktop_config.json`.
3. Add this, with your paths:

```json
{
  "mcpServers": {
    "injury-journal": {
      "command": "/absolute/path/to/uv",
      "args": [
        "run", "--directory", "/absolute/path/to/repo",
        "--env-file", "/absolute/path/to/repo/.env",
        "python", "-m", "app.assistant.mcp_server"
      ]
    }
  }
}
```

4. Quit Claude Desktop fully and open it again. The tools appear under the tools icon.
5. Claude asks before each tool call. For askDatabase you see the SQL before it runs.

Logs: Settings → Developer → injury-journal → Open logs.

## Security

- **Read only.** Only the three read tools are offered. Writing needs the Confirm button in the web
  app.
- **askDatabase:** one checked SELECT, run as the read-only database user. Its low-confidence
  confirm is not used here, because the client already asks before every call and shows the SQL.
- **Prompt injection:** note text comes back with the step 12 data label, because an outside
  assistant can be prompt injected too.
- **Local only (stdio).** The client starts the server as a program on your machine; nothing on the
  network can reach it.
- **One user.** The tools use the default user `demo` and never take a user id as an argument.
- **Logs** go to stderr (stdout carries the protocol) and hold the tool name, status and seconds,
  never the arguments or results.
- **What leaves your machine:** tool results go to the client's model. With Claude Desktop, quotes
  from your notes are sent to Anthropic. With a local client and model, nothing leaves.

## Production (Project 4.1)

The basic version is local and has one user. The production version serves over HTTPS (Streamable
HTTP), signs users in with OAuth and takes the user from the token. Because the tools never take a
user id and the transport is one setting, those are the only parts that change.
