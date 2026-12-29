# KaggleCoder Bridge

Connect a GPU-hosted coding model to GitHub Copilot Chat in Visual Studio Code using Ollama and an OpenAI-compatible API.

KaggleCoder Bridge starts **Qwen 2.5 Coder 14B Abliterated**, exposes its chat endpoint through an authenticated proxy, and uses your ngrok domain for a consistent URL across sessions. Run `Qwen-Fixed-Endpoint.ipynb` on a permitted Linux GPU host.

## Features

- Start and manage the model server from a single notebook.
- Connect VS Code or another OpenAI-compatible client.
- Reuse your ngrok domain and a stable client API key across sessions.
- Request model distribution across multiple GPUs when available.
- Test tool-call formatting for VS Code Agent mode.

Agent mode and tool calling are experimental. A successful connection does not guarantee reliable file reading or tool use. GPU spreading can help distribute memory but does not guarantee faster responses.

## Technology stack

| Technology | Purpose |
| --- | --- |
| Jupyter Notebook | Starts and manages the model server |
| Qwen 2.5 Coder 14B Abliterated | Coding model |
| Ollama | Model loading and inference |
| OpenAI-compatible API | Chat completion interface |
| ngrok | Public HTTPS endpoint with a consistent domain |
| Visual Studio Code / GitHub Copilot Chat | Chat and Agent interface |

## How it works

```text
VS Code / GitHub Copilot Chat
              |
              v
       Your ngrok domain
              |
              v
     Authenticated API proxy
              |
              v
            Ollama
              |
              v
  Qwen 2.5 Coder 14B Abliterated
```

When the notebook session stops, the model and endpoint go offline. The domain remains associated with your ngrok account, but reaches the model only while the server is running.

## 1. Prepare the runtime

- Use Linux x86-64 with Python 3.12 or newer, internet access, and a GPU with drivers available to Ollama. Windows users need a suitable Linux runtime (for example, WSL2 with GPU support) or a remote Linux GPU machine; the code cell does not run directly in Windows Python.
- Allow roughly 9 GB for the initial model download plus room for binaries and caches. GPU memory requirements depend on context size and offloading; 16 GB or more is a useful starting point, not a guarantee for the configured 32K context.
- Choose a host whose terms permit public model endpoints. Confirm the host permits downloads and outbound ngrok connections.
- Obtain an [ngrok account](https://dashboard.ngrok.com/signup). For VS Code, install VS Code and enable GitHub Copilot Chat with an account that can use it.

On your Linux runtime, open a terminal in the directory containing the notebook:

```bash
python3 --version
nvidia-smi  # For NVIDIA GPUs: verify that the driver sees the GPU.
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install jupyterlab ipykernel
```

On a managed notebook service with a suitable Python kernel, use its existing notebook environment instead. There is no `main.py` or `requirements.txt` in this project. The code cell uses the Python standard library and installs `zstandard` automatically if needed. It also downloads the official Linux ngrok and Ollama binaries if they are not already on PATH, starts the services, and pulls the model automatically. No separate Ollama account, Hugging Face token, OpenAI key, or ngrok API key is required.

## 2. Get your ngrok credentials and domain

1. Sign in to the [ngrok dashboard](https://dashboard.ngrok.com/).
2. Open [Your Authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) and copy the **agent authtoken**. This is `NGROK_AUTHTOKEN`. Keep it private. An ngrok API key or a domain ID beginning with `rd_` is not a substitute.
3. Open [Domains](https://dashboard.ngrok.com/domains). Copy your account's assigned development domain, or a domain available under your plan. Use the exact hostname shown there, shown in your dashboard; do not invent a hostname or copy someone else's.
4. Set `NGROK_DOMAIN` to that hostname only, with no `https://`, port, slash, or `/v1` suffix.

The [ngrok free plan](https://ngrok.com/docs/pricing-limits/free-plan-limits) includes an assigned development domain that persists across agent restarts. Domain suffixes and plan limits can vary; use the dashboard value. The token and domain must belong to the same account. This notebook supplies the token to the agent directly, so you do not need to run `ngrok config add-authtoken` or start a separate tunnel. See the [official ngrok setup guide](https://ngrok.com/docs/start).

## 3. Supply secrets without editing the notebook

For a local or remote Linux Jupyter setup, run the following in the same terminal where you will launch Jupyter. These prompts avoid putting token values in shell history:

```bash
read -r -s -p 'ngrok agent authtoken: ' NGROK_AUTHTOKEN
printf '\n'
export NGROK_AUTHTOKEN
read -r -p 'ngrok domain (hostname only): ' NGROK_DOMAIN
export NGROK_DOMAIN
jupyter lab Qwen-Fixed-Endpoint.ipynb
```

Select the Python kernel from the environment you prepared. Jupyter must start after the variables are exported so its kernel inherits them. If Jupyter was already running, stop and restart it from this terminal.

The notebook also supports Kaggle's secret API: create secrets named `NGROK_AUTHTOKEN` and `NGROK_DOMAIN` and enable access for the notebook. Use this only where hosting is permitted by the platform. Other hosted environments should inject these environment variables through their supported secret mechanism; they are not automatically read from arbitrary providers.

Environment variables take precedence over Kaggle secrets. A `.env` file is not loaded automatically.

### Optional: use your own client API key

By default, the notebook derives a stable client bearer key from your ngrok token and domain. It prints that key after startup. Use this generated key in your client; never give your client the ngrok agent authtoken.

To use an independent key that stays the same when the ngrok token changes:

1. Generate a URL-safe key on a trusted machine:

   ```bash
   python -c 'import secrets; print(secrets.token_urlsafe(32))'
   ```

2. Save the value as the `OLLAMA_PROXY_TOKEN` environment variable or enabled notebook secret. For a Linux terminal, use `read -r -s -p 'Client API key: ' OLLAMA_PROXY_TOKEN`, then `export OLLAMA_PROXY_TOKEN` before starting Jupyter.
3. Change `USE_SAVED_KEY = False` to `USE_SAVED_KEY = True` in the notebook. The key must contain 32?128 letters, digits, underscores, or hyphens and must differ from the ngrok token.

## 4. Start the endpoint and find your ngrok link

Run the notebook's code cell. It checks the runtime and credentials, opens the tunnel, downloads and starts Ollama, pulls `huihui_ai/qwen2.5-coder-abliterate:14b-instruct`, and verifies a chat response locally and through ngrok. The first run may take several minutes. Model weights are reused if their cache directory persists.

After successful startup, the cell prints:

```text
URL        : https://YOUR_DOMAIN/v1/chat/completions
Model name : huihui_ai/qwen2.5-coder-abliterate:14b-instruct
API key    : <private client key printed by the notebook>
```

Your links are:

| Purpose | URL |
| --- | --- |
| Public origin | `https://YOUR_DOMAIN` |
| OpenAI-compatible base URL | `https://YOUR_DOMAIN/v1` |
| Chat Completions endpoint | `https://YOUR_DOMAIN/v1/chat/completions` |
| Model list (requires bearer key) | `https://YOUR_DOMAIN/v1/models` |
| Health check (no key required) | `https://YOUR_DOMAIN/v1/health` |

Replace `YOUR_DOMAIN` with your dashboard hostname. Browsing the root URL can return an authentication error; use the health route to check connectivity. The domain stays assigned to your account, but the API only works while the notebook runtime, model, and tunnel are running.

## 5. Connect VS Code Copilot Chat

Follow the current [VS Code model provider guide](https://code.visualstudio.com/docs/agent-customization/model-providers); available UI and organization policies may vary.

1. Open Chat and run **Chat: Manage Language Models** from the Command Palette.
2. Choose **Add Models**, then **Custom Endpoint**, and choose **Chat Completions** where prompted.
3. Enter the full URL printed by the notebook and its printed **client API key** when requested. If a client asks for a base URL instead, use the `/v1` URL from the table.
4. Run `_coding_server.copilot_model()` in a temporary notebook cell to print the model configuration without credentials.
5. Where VS Code uses `chatLanguageModels.json`, retain the generated credential reference and place the printed model object in the custom endpoint group's `models` list. An example model object is:

   ```json
   {
     "id": "huihui_ai/qwen2.5-coder-abliterate:14b-instruct",
     "name": "Qwen Coder 14B",
     "url": "https://YOUR_DOMAIN/v1/chat/completions",
     "apiType": "chat-completions",
     "toolCalling": true,
     "vision": false,
     "maxInputTokens": 24576,
     "maxOutputTokens": 4096
   }
   ```

6. Select **Qwen Coder 14B** in Chat and send a short test message. If your VS Code build offers `chat.agentHost.byokModels.enabled` for the Copilot harness, enable it as directed by the provider guide.

For an optional tool-call formatting check, run `_coding_server.test_agent()` in another notebook cell. It requests a simulated tool call without executing a tool. If it fails, set `toolCalling` to `false` and use ordinary text chat. Keep normal client tool approvals enabled.

## Agent mode

The selected model supports tool calling, but behavior depends on the model, VS Code version, and account policies.

1. Open your project folder in VS Code.
2. Select **Agent** mode and **Qwen Coder 14B**.
3. Enable the workspace tools needed for the task.
4. Try a read-only request, replacing the filename with a file in your project:

   ```text
   Read main.py using the file-reading tool.
   Report its imports and function names.
   Do not modify any files.
   ```

Check the chat activity to confirm the tool actually ran. Keep tool approvals enabled and review proposed commands and edits. If the model invents project details, verify the open project folder and whether file-reading or search tools ran.

The notebook's `_coding_server.test_agent()` checks a simulated tool-call response format; it does not execute the simulated tool or prove end-to-end Agent reliability.

## 6. Verify from another client

With the endpoint running, this example prompts for the client key without placing it in source or command history:

```python
import getpass
import json
import urllib.request

base_url = input('Base URL (https://YOUR_DOMAIN/v1): ').rstrip('/')
key = getpass.getpass('Client API key: ')
request = urllib.request.Request(
    base_url + '/chat/completions',
    data=json.dumps({
        'model': 'huihui_ai/qwen2.5-coder-abliterate:14b-instruct',
        'messages': [{'role': 'user', 'content': 'Reply with OK.'}],
        'stream': False,
        'max_tokens': 16,
    }).encode(),
    headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key},
)
with urllib.request.urlopen(request, timeout=180) as response:
    print(json.load(response)['choices'][0]['message']['content'])
```

## 7. Restart, stop, and troubleshoot

- **Restart:** supply the same environment variables/secrets and run the cell again. It stops its previous instance first. Keep only one runtime using this endpoint. With the default key derivation, changing the token or domain changes the client key; update the saved client credential.
- **Stop:** run `_coding_server.stop()` in a temporary cell, or shut down the kernel/runtime.
- **Missing secret:** check exact variable names and notebook secret access. Restart Jupyter if you changed its parent shell environment.
- **Linux runtime error:** use Linux x86-64 and a current Python 3.12+ environment.
- **ngrok error / hostname mismatch:** check your dashboard hostname, account token, plan limits, network restrictions, and any older session claiming the domain. Consult [ngrok error codes](https://ngrok.com/docs/errors) using the printed `ERR_NGROK_...` code.
- **401:** use the notebook's client API key, not the ngrok token. Replace a stale client key after credential changes.
- **503 or model startup failure:** wait for loading, check GPU availability, free memory/disk, and model download connectivity. Error output names a temporary local log directory containing setup and Ollama logs. Review logs before sharing them.
- **Slow responses or GPU memory errors:** reduce `OLLAMA_CONTEXT_LENGTH` in the notebook and lower the client token limits accordingly; use a larger GPU if necessary.
- **Model disappears when idle/session ends:** the notebook host must keep running. A persistent ngrok hostname does not keep the model online.

## Credential handling

The previously embedded ngrok token was removed, account-specific domain settings were removed, and saved notebook outputs were cleared. **Revoke or rotate the old token in the ngrok dashboard before reusing this project.** File edits do not remove credentials from older copies, saved notebook versions, or Git history. The default client-key derivation was also updated to remove the old reservation ID; copy the newly printed client key when migrating.

The final notebook output contains a private client API key. Clear all outputs before saving or sharing the notebook. Do not commit credentials, environment files, or logs. Requests and chat contents travel through ngrok to your runtime; use data you are allowed to send there. The proxy authenticates model routes and keeps Ollama on loopback, while its basic health route is public.

## Current status

This project is experimental. Chat connectivity, Agent behavior, model quality, performance, and availability depend on the runtime, model, tunnel, and VS Code configuration.

## Contributions

Issues, suggestions, and pull requests are welcome. Include the runtime, Python version, model ID, steps to reproduce, and sanitized error details when reporting a problem. Remove credentials, notebook outputs, and private project data from reports and contributions.

## License

The original bridge code and documentation are available under the [MIT License](LICENSE). Model weights, Ollama, ngrok, and other third-party software remain subject to their own licenses and terms. The project name does not imply endorsement by Kaggle; use a host that permits model hosting.
