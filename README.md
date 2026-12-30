# KaggleCoder Bridge

Connect Qwen 2.5 Coder 14B running on a remote Linux GPU to GitHub Copilot Chat in VS Code. The bridge serves an authenticated OpenAI-compatible chat endpoint through a fixed ngrok hostname. Your laptop runs the editor. Ollama runs the model on the remote machine.

[Quick start](#quick-start) · [Agent status](#agent-status) · [Contribute](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

## Agent status

**Chat works in the original setup. Agent support is experimental.** A previous run produced these results with the Huihui abliterated 14B model.

| Probe | Non-streaming request | Streaming request |
| --- | --- | --- |
| Return a structured read request | Passed | Passed |
| Use a simulated read result correctly | Failed | Failed |

Both follow-up requests use non-streaming responses. These checks simulate a file read. They do not demonstrate that VS Code created, edited or read a real file. [Help reproduce the result-handling issue](CONTRIBUTING.md#first-contributions).

## How it works

1. VS Code sends messages and optional tool descriptions over HTTPS through ngrok.
2. The Python proxy checks a bearer token, limits request size and selects the configured model.
3. Ollama uses the base model for chat and a local template variant for tool requests. Both share model weights.
4. If a complete reply contains a recognized JSON tool request, the adapter checks the advertised function and validates its arguments against the supplied schema. It can translate `create(path, file_text)` to `create_file(filePath, content)`. The client decides whether to run the requested action.
5. Chat streams directly. For requests with active tools the proxy buffers the response before emitting JSON or server-sent events. Expect a longer wait for the first event.

## Quick start

Use a Linux x86-64 machine with Python 3.12+, a compatible GPU, outbound internet and adequate disk space for Ollama and model weights. No local GPU is required on the VS Code computer. The bridge requests GPU spreading, a 32,768-token context and one active generation. Actual GPU allocation depends on Ollama and available memory.

**Choose a host that permits public tunnels and model serving.** The name reflects the notebook's origins. Do not use restricted free notebook compute for general-purpose hosting. You are responsible for compute and tunnel usage.

### 1. Configure the host

Reserve a stable hostname in [ngrok](https://dashboard.ngrok.com/). Supply three environment variables in the server process or grant the notebook access to secrets with these names.

| Name | Value |
| --- | --- |
| NGROK_DOMAIN | Assigned hostname only, without https, port or path |
| NGROK_AUTHTOKEN | Private ngrok agent token, used only by the host |
| OLLAMA_PROXY_TOKEN | Separate 32–128 character URL-safe client key |

Generate the client key once in a private terminal and store it in a password manager.

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Reusing the same hostname and client key keeps VS Code configured across restarts. No .env file is automatically loaded. Never paste secrets into tracked files or public notebook outputs.

### Credential placeholders (Kaggle Secrets)

The repository contains placeholders only. [.env.example](.env.example) lists the required settings; it contains no working credentials and is not loaded automatically.

| Placeholder | Kaggle Secret label | Replace with |
| --- | --- | --- |
| `YOUR_NGROK_DOMAIN` | `NGROK_DOMAIN` | Your assigned hostname from the [ngrok Domains dashboard](https://dashboard.ngrok.com/domains), without `https://`, port, or path |
| `YOUR_NGROK_AGENT_AUTHTOKEN` | `NGROK_AUTHTOKEN` | Your private agent token from [Your Authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) |
| `YOUR_SEPARATE_32_TO_128_CHARACTER_PROXY_KEY` | `OLLAMA_PROXY_TOKEN` | A separately generated random URL-safe key, 32 to 128 characters, using letters, digits, underscores, or hyphens |

In the Kaggle notebook editor, open **Add-ons > Secrets** (or the Secrets panel), add all three labels with your real values, and enable access for this notebook. Keep real values in Secrets; leave the repository template unchanged. The proxy key is required and must differ from the ngrok agent token. Enter only the proxy key in VS Code's secure API-key prompt.

The placeholder endpoint in [examples/model.json](examples/model.json) is `https://YOUR_NGROK_DOMAIN/v1/chat/completions`. Replace the hostname in your private client configuration. Keep its API key in the secure credential prompt, not in the JSON.

Clear notebook outputs before sharing: a runtime can print connection information or credentials. Revoke or rotate any key previously exposed in older files, logs, screenshots, notebook versions, or Git history.

### 2. Start one server

**Notebook:** Open [Qwen-Fixed-Endpoint.ipynb](Qwen-Fixed-Endpoint.ipynb) in a private IPython runtime on the permitted host. Run its single code cell. It installs Python dependencies and starts the server. Stop with `_coding_server.stop()` from another cell.

**Linux terminal:** After configuring the environment variables, run the following in the cloned repository.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python bridge.py
```

Use Ctrl+C to stop. The endpoint is offline when the session ends. Preinstall trusted Ollama and ngrok binaries on PATH to control versions. Otherwise the launcher downloads their Linux archives over HTTPS without pinned checksums. Model weights download on first use or when the cache is missing. Caches live under ~/.cache/qwen-fixed or /kaggle/working when present.

### 3. Connect VS Code

Open the Chat model picker and manage language models. Add a Custom Endpoint using Chat Completions. Enter the **proxy key** in the client credential prompt. Use the full URL printed by the server, including /v1/chat/completions. Copy the model fields from [examples/model.json](examples/model.json), replacing the example hostname. Keep the secret reference VS Code generates. The notebook can print the model block with `_coding_server.copilot_model()`.

Use ordinary chat first. For an Agent experiment, open a disposable folder, enable just the relevant workspace tools, keep approvals enabled and inspect each proposed action. The editor can transmit workspace content to the remote model through ngrok. [VS Code provider guide](https://code.visualstudio.com/docs/agent-customization/model-providers).

Text-to-edit conversion is **off by default**. Set BRIDGE_ALLOW_TEXT_EDITS=1 in the host environment before launch only for controlled experiments. Native structured calls still pass through. This flag is not a sandbox or a permission system. Never let the client auto-approve untrusted requests.

### 4. Verify the endpoint

In a shell with the domain and proxy token available, check the model list.

```bash
curl -fsS "https://${NGROK_DOMAIN}/v1/models" -H "Authorization: Bearer ${OLLAMA_PROXY_TOKEN}"
```

| Route | Purpose |
| --- | --- |
| GET /v1/health | Public readiness flag without model or credentials |
| GET /v1/models | Authenticated model list |
| POST /v1/chat/completions | Authenticated chat, up to 4 MB per request and 4,096 output tokens |

This is a limited chat interface. Responses API, vision and model administration are outside its scope.

## Troubleshooting

| Symptom | Next check |
| --- | --- |
| Hostname unreachable | Check the tunnel process, assigned hostname and competing sessions. |
| HTTP 401 | Match the VS Code key with OLLAMA_PROXY_TOKEN. |
| HTTP 411 | Send a request with Content-Length instead of chunked transfer. |
| HTTP 503 | Wait for model startup or check the local Ollama process. |
| JSON appears as chat | In the notebook inspect `_coding_server.last_workspace_tools` and `_coding_server.last_agent_status` immediately after the request. |
| Call passes but result fails | Run `_coding_server.test_agent()` and inspect `_coding_server.test_results`. Keep Agent use experimental. |
| Template mismatch | Check the exact model tag and template before adapting the launcher. |

## Development

Edit [bridge.py](bridge.py), then regenerate the notebook. Offline tests use the standard library test runner and a loopback server. No model, tunnel, account or GPU is required.

```bash
python scripts/build_notebook.py
python -m unittest discover -s tests -v
python scripts/build_notebook.py --check
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the roadmap, issue workflow and review checklist.

## License and credits

Maintained by [Azrul Amaline](https://github.com/Azrul16) · [Portfolio](https://azrul.is-a.dev)

Bridge code is available under the [MIT license](LICENSE). Third-party services, binaries and [model weights](https://ollama.com/huihui_ai/qwen2.5-coder-abliterate:14b-instruct) retain their own terms. This independent project is unaffiliated with the named providers.
