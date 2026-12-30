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

## 1. Set up the Kaggle notebook

1. Download `Qwen-Fixed-Endpoint.ipynb` from this repository.
2. Sign in to [Kaggle](https://www.kaggle.com/code) and create a notebook. Use the editor's import/upload notebook option to upload the `.ipynb` file.
3. In notebook settings, select an available **GPU** accelerator and enable **Internet**. Complete account verification if Kaggle requires it for these options.
4. Keep the notebook private while setting it up. Confirm the runtime has Python 3.12 or newer, as required by the code cell.
5. Allow roughly 9 GB for model weights plus room for binaries and caches. GPU memory requirements depend on context length and offloading; multiple GPUs can help distribute the model.

Kaggle provides the notebook runtime. Setup is performed in the browser; the code cell installs required components, starts Ollama and ngrok, and downloads the model. See [Kaggle's notebook documentation](https://www.kaggle.com/docs/notebooks) for runtime settings.

Use this workflow only where hosting is permitted. Kaggle's compute policies and session limits still apply; this project does not grant permission to run a public model service.

On your computer, you need VS Code with GitHub Copilot Chat available and an ngrok account. The model runs in the notebook session.

## 2. Get your ngrok credentials and domain

1. Sign in to the [ngrok dashboard](https://dashboard.ngrok.com/).
2. Open [Your Authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) and copy the **agent authtoken**. This is `NGROK_AUTHTOKEN`. Keep it private. An ngrok API key or a domain ID beginning with `rd_` is not a substitute.
3. Open [Domains](https://dashboard.ngrok.com/domains). Copy your account's assigned development domain, or a domain available under your plan. Use the exact hostname shown in your dashboard; do not invent a hostname or copy someone else's.
4. Set `NGROK_DOMAIN` to that hostname only, with no `https://`, port, slash, or `/v1` suffix.

The [ngrok free plan](https://ngrok.com/docs/pricing-limits/free-plan-limits) includes an assigned development domain that persists across agent restarts. Domain suffixes and plan limits can vary; use the dashboard value. The token and domain must belong to the same account. This notebook supplies the token to the agent directly, so you do not need to run `ngrok config add-authtoken` or start a separate tunnel. See the [official ngrok setup guide](https://ngrok.com/docs/start).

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

## 3. Add credentials using Kaggle Secrets

1. Open **Add-ons > Secrets**, or the **Secrets** section in the editor's add-ons panel.
2. Add the following entries with these exact labels:

   | Secret label | Value |
   | --- | --- |
   | `NGROK_AUTHTOKEN` | Your ngrok agent authtoken from the dashboard |
   | `NGROK_DOMAIN` | Your assigned domain hostname, without a scheme or path |

3. Enable/attach both secrets to this notebook. Saving a secret without granting the notebook access is insufficient.
4. Leave `USE_SAVED_KEY = False` for the default setup. Run the main cell after attaching the secrets.

The notebook reads these values with Kaggle's `UserSecretsClient`. Secret values belong in the Secrets interface. Keep them out of source cells and published outputs. See [Kaggle's secret setup instructions](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md).

### Optional: supply a separate client API key

The default setup derives a stable client API key from your ngrok token and domain and prints it after startup. Copy that generated key into VS Code's secure credential prompt.

If you want a separate client key that stays the same when the ngrok token changes:

1. Generate a random URL-safe password using a trusted password manager: 32 to 128 letters, digits, underscores, or hyphens.
2. Add it as a third Kaggle secret named `OLLAMA_PROXY_TOKEN` and enable access for this notebook. It must differ from your ngrok authtoken.
3. Change `USE_SAVED_KEY = False` to `USE_SAVED_KEY = True` in the code cell.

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

- **Restart:** enable the same Kaggle secrets and run the cell again. It stops its previous instance first. Keep only one runtime using this endpoint. With the default key derivation, changing the token or domain changes the client key; update the saved client credential.
- **Stop:** run `_coding_server.stop()` in a temporary cell, or shut down the kernel/runtime.
- **Missing secret:** check the exact secret labels and confirm each secret is enabled for this notebook.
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
