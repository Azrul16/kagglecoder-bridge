"""Authenticated Ollama chat bridge and experimental workspace tool adapter."""
import atexit
import hmac
import http.client
import http.server
import json
import os
import platform
import re
import secrets
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

MODEL = "huihui_ai/qwen2.5-coder-abliterate:14b-instruct"
MODEL_DIR = (Path("/kaggle/working") if Path("/kaggle/working").is_dir()
             else Path.home() / ".cache" / "qwen-fixed") / "ollama-models"
VERIFY_SECONDS = 90

def setting(name):
    value = os.getenv(name, "").strip()
    if not value:
        try:
            from kaggle_secrets import UserSecretsClient
            value = UserSecretsClient().get_secret(name).strip()
        except Exception:
            raise RuntimeError(f"Set {name} in environment or notebook secrets.") from None
    return value


def _settings():
    domain = setting("NGROK_DOMAIN").lower()
    token = setting("NGROK_AUTHTOKEN")
    key = setting("OLLAMA_PROXY_TOKEN")
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",domain):
        raise ValueError("NGROK_DOMAIN must be a hostname without scheme, path or port.")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}",key) or key == token:
        raise ValueError("Use an independent 32-128 character URL-safe OLLAMA_PROXY_TOKEN.")
    return "https://" + domain, key, token


def _env(**values):
    # Do not give the Ollama process the tunnel token or the client key.
    env = {k:v for k,v in os.environ.items() if k not in
           ("NGROK_AUTHTOKEN","NGROK_DOMAIN","OLLAMA_PROXY_TOKEN","OLLAMA_HOST","OLLAMA_MODELS")}
    env.update(values)
    return env

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

local_http = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
public_http = urllib.request.build_opener(NoRedirect)

def get_json(url, *, key=None, payload=None, timeout=10):
    body = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json",
        "Content-Type": "application/json", "Cache-Control": "no-cache"})
    if key:
        req.add_unredirected_header("Authorization", "Bearer " + key)
    opener = local_http if url.startswith("http://127.0.0.1:") else public_http
    try:
        with opener.open(req, timeout=timeout) as response:
            return json.load(response), response.headers
    except urllib.error.HTTPError as exc:
        with exc:
            detail = exc.read(8192)
        hint = next(iter(re.findall(r"ERR_NGROK_\d+", detail.decode("utf-8", "ignore"))), "")
        raise RuntimeError(f"HTTP {exc.code} {hint}".strip()) from None
    except (OSError, http.client.HTTPException) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, socket.gaierror):
            raise RuntimeError("DNS lookup failed for the host or configured proxy") from None
        if isinstance(reason, ssl.SSLError):
            raise RuntimeError("TLS verification or negotiation failed") from None
        raise RuntimeError(f"Connection failed ({reason})") from None
    except ValueError:
        raise RuntimeError("Expected a JSON response from the API") from None

import jsonschema
from referencing import Registry
# Only convert whole messages for named workspace tools. Never run them here.
WORKSPACE_TOOLS = set("create view edit str_replace read_file list_dir file_search grep_search create_file replace_string_in_file multi_replace_string_in_file insert_edit_into_file apply_patch readFile listDirectory findFiles findTextInFiles createFile replaceStringInFile applyPatch editFiles".split())

def normalize(req, result, model):
    result["model"]=model
    choice=result["choices"][0]
    msg=choice["message"]
    if msg.get("tool_calls") or choice.get("finish_reason")!="stop":
        return
    text=(msg.get("content") or "").strip()
    for tag in ("tools","tool_call"):
        if text.startswith("<"+tag+">") and text.endswith("</"+tag+">"):
            text=text[len(tag)+2:-len(tag)-3].strip()
            break
    def unique(pairs):
        if len(dict(pairs))!=len(pairs): raise ValueError()
        return dict(pairs)
    try:
        call=json.loads(text,object_pairs_hook=unique)
        if not isinstance(call,dict) or set(call)!={"name","arguments"}: return
        name,args=call["name"],call["arguments"]
        if name=="create" and isinstance(args,dict) and set(args)=={"path","file_text"}:
            offered=[t["function"]["name"] for t in req["tools"] if t.get("type")=="function"]
            if name not in offered:
                name,=[x for x in offered if x in ("create_file","createFile")]
                args={"filePath":args["path"],"content":args["file_text"]}
        if name not in WORKSPACE_TOOLS or not isinstance(args,dict): return
        if name in {"create","createFile","create_file","edit","str_replace","replace_string_in_file","multi_replace_string_in_file","insert_edit_into_file","apply_patch","replaceStringInFile","applyPatch","editFiles"} and os.getenv("BRIDGE_ALLOW_TEXT_EDITS") != "1":
            return
        mode=req.get("tool_choice","auto")
        if mode not in ("auto","required") and mode!={"type":"function","function":{"name":name}}: return
        spec,=[t["function"] for t in req["tools"] if t.get("type")=="function" and t["function"]["name"]==name]
        schema=spec["parameters"]
        if schema.get("type")!="object" or set(args)-set(schema.get("properties",{})): return
        jsonschema.Draft202012Validator(schema,registry=Registry()).validate(args)
        encoded=json.dumps(args,allow_nan=False)
    except Exception:
        return
    choice["finish_reason"]="tool_calls"
    choice["message"]={"role":"assistant","content":None,"tool_calls":[
        {"id":"call_"+secrets.token_hex(12),"type":"function","function":{"name":name,"arguments":encoded}}]}

def events(result,usage):
    head={k:result[k] for k in ("id","created","model")}
    head["object"]="chat.completion.chunk"
    choice=result["choices"][0]
    msg=choice["message"]
    def chunk(delta,finish=None):
        return dict(head,choices=[dict(index=0,delta=delta,finish_reason=finish)])
    yield chunk({"role":"assistant"})
    if msg.get("content"): yield chunk({"content":msg["content"]})
    if msg.get("tool_calls"):
        yield chunk({"tool_calls":[dict(t,index=i) for i,t in enumerate(msg["tool_calls"])]})
    yield chunk({},choice["finish_reason"])
    if usage and "usage" in result: yield dict(head,choices=[],usage=result["usage"])

def handler_for(owner):
    class Proxy(http.server.BaseHTTPRequestHandler):
        timeout = 45
        def log_message(self, *args):
            pass  # Do not log client requests or credentials.

        def reply(self, code, data):
            body = json.dumps(data, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Coding-Instance", owner.instance)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def forward(self):
            path = self.path.partition("?")[0].rstrip("/")
            # The public health probe verifies the destination before a key is sent.
            if self.command in ("GET", "HEAD") and path in ("/v1", "/v1/health"):
                return self.reply(200, {"ok": True, "ready": owner.live()})
            actual = self.headers.get("Authorization", "").encode()
            if owner.stopped or not owner.key or not hmac.compare_digest(actual, ("Bearer " + owner.key).encode()):
                return self.reply(401, {"error": {"message": "Invalid or missing API key"}})
            if not owner.live():
                return self.reply(503, {"error": {"message": "Model offline or loading"}})
            if self.command == "GET" and path == "/v1/models":
                return self.reply(200, {"object":"list", "data":[
                    {"id":owner.model, "object":"model", "created":0, "owned_by":"ollama"}]})
            if self.command != "POST" or path != "/v1/chat/completions":
                return self.reply(404, {"error": {"message": "Unsupported route"}})
            try:
                if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                    return self.reply(411, {"error":{"message":"Provide a single Content-Length"}})
                size = int(self.headers["Content-Length"])
                if not 0 < size <= 4_000_000:
                    return self.reply(413, {"error":{"message":"Invalid request size"}})
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
                    raise ValueError()
                if data.get("model", owner.model) != owner.model:
                    return self.reply(404, {"error":{"message":"Use the model ID printed by this notebook."}})
                data["model"] = owner.agent_model if data.get("tools") else owner.model
                limit = data.pop("max_completion_tokens", None) or data.get("max_tokens") or 4096
                data["max_tokens"] = min(4096, max(1, int(limit)))
                owner.last_workspace_tools = [t.get("function",{}).get("name") for t in (data.get("tools") or []) if isinstance(t,dict) and t.get("function",{}).get("name") in WORKSPACE_TOOLS]
                owner.last_agent_status = "awaiting response" if owner.last_workspace_tools else "no recognized workspace tools offered"
                adapt = bool(data.get("tools")) and data.get("tool_choice")!="none"
                if adapt:
                    streaming=data.get("stream",False)
                    usage=(data.pop("stream_options",None) or {}).get("include_usage")
                    data["stream"]=False
                body = json.dumps(data).encode()
            except (TypeError, ValueError, OverflowError, OSError, RecursionError):
                return self.reply(400, {"error":{"message":"Invalid chat request"}})

            # Keep the bearer key at the proxy. No client headers go to Ollama.
            req = urllib.request.Request(owner.url + path, data=body,
                                         headers={"Content-Type": "application/json"})
            try:
                upstream = local_http.open(req, timeout=900)
            except urllib.error.HTTPError as exc:
                upstream = exc
            except (OSError, http.client.HTTPException):
                return self.reply(502, {"error": {"message": "Local Ollama unavailable"}})
            with upstream:
                if adapt and upstream.status==200:
                    try:
                        result=json.load(upstream)
                        normalize(data,result,owner.model)
                        if owner.last_workspace_tools:
                            owner.last_agent_status = "structured call" if result["choices"][0]["message"].get("tool_calls") else "text response"
                        if not streaming: return self.reply(200,result)
                        wire=b"".join(b"data: "+json.dumps(e).encode()+b"\n\n" for e in events(result,usage))+b"data: [DONE]\n\n"
                    except Exception:
                        return self.reply(502,{"error":{"message":"Malformed agent response"}})
                    self.send_response(200)
                    self.send_header("Content-Type","text/event-stream")
                    self.send_header("Cache-Control","no-store")
                    self.send_header("Content-Length",str(len(wire)))
                    self.end_headers()
                    self.wfile.write(wire)
                    return
                self.send_response(upstream.status)
                self.send_header("Content-Type", upstream.headers.get("Content-Type", "application/json"))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                try:
                    while chunk := upstream.read1(65536):
                        self.wfile.write(chunk)
                        self.wfile.flush()
                except (OSError, http.client.HTTPException):
                    pass

        do_GET = do_POST = do_HEAD = forward
    return Proxy

class CodingServer:
    def __init__(self):
        self.public, self.key, self.tunnel_token = _settings()
        self.instance = secrets.token_hex(16)  # Per-run readiness check only. This is not a credential.
        self.model = MODEL
        self.logs = Path(tempfile.mkdtemp(prefix="qwen-fixed-log-"))
        self.processes = []
        self.proxy = self.worker = self.tunnel = self.ollama = None
        self.ready = self.stopped = False
        self.tunnel_error = ""
        self.stage = "initialization"

    def live(self):
        return bool(self.ready and not self.stopped and self.ollama and self.ollama.poll() is None)

    def run(self, cmd, **kwargs):
        kwargs.setdefault("env", _env())
        with (self.logs / "setup.log").open("ab") as log:
            subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT, **kwargs)

    def spawn(self, cmd, filename, **kwargs):
        with (self.logs / filename).open("wb") as log:
            proc = subprocess.Popen(cmd, start_new_session=True, stdout=log,
                                    stderr=subprocess.STDOUT, **kwargs)
        self.processes.append(proc)
        return proc

    def stop(self):
        self.stopped, self.ready = True, False
        self.key = self.tunnel_token = ""
        for proc in self.processes:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=6)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait(timeout=4)
                except ProcessLookupError:
                    proc.wait(timeout=4)
        self.processes.clear()
        if self.proxy:
            if self.worker and self.worker.is_alive():
                self.proxy.shutdown()
            self.proxy.server_close()
            self.proxy = None

    def binary(self, name):
        installed = shutil.which(name)
        if installed:
            return installed
        # Reuse a successful install on cell reruns without touching system services.
        files = globals().setdefault("_fixed_coder_binaries", {})
        if name in files and os.access(files[name], os.X_OK):
            return files[name]
        root = Path(tempfile.mkdtemp(prefix="qwen-bin-"))
        if name == "ngrok":
            self.stage = "ngrok installation"
            url = "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-amd64.tgz"
            binary = root / "ngrok"
            with urllib.request.urlopen(url,timeout=120) as resp, tarfile.open(fileobj=resp,mode="r|gz") as ar:
                for member in ar:
                    if member.isfile() and Path(member.name).name == "ngrok":
                        with ar.extractfile(member) as src, binary.open("wb") as out:
                            shutil.copyfileobj(src, out)
                        break
        else:
            self.stage = "Zstandard installation"
            try:
                import zstandard
            except ImportError:
                packages = root / "packages"
                self.run([sys.executable,"-m","pip","install","--disable-pip-version-check",
                          "--no-input","--only-binary=:all:","--target",str(packages),"zstandard>=0.23,<1"])
                sys.path.insert(0,str(packages))
                import zstandard
            self.stage = "Ollama installation"
            if not hasattr(tarfile, "data_filter"):
                raise RuntimeError("Use a current Python 3.12+ Linux notebook.")
            url = "https://ollama.com/download/ollama-linux-amd64.tar.zst"
            binary = root / "bin" / "ollama"
            with urllib.request.urlopen(url, timeout=240) as resp:
                with zstandard.ZstdDecompressor().stream_reader(resp, read_across_frames=True) as src:
                    with tarfile.open(fileobj=src,mode="r|") as ar:
                        ar.extractall(root, filter="data")
        if not binary.is_file():
            raise RuntimeError(f"The official {name} archive did not contain the expected binary.")
        binary.chmod(0o700)
        files[name] = str(binary)
        return str(binary)

    def verify_identity(self, base):
        body, headers = get_json(base + "/v1/health", timeout=6)
        if not isinstance(body,dict) or body.get("ok") is not True or headers.get("X-Coding-Instance") != self.instance:
            raise RuntimeError("This hostname did not reach this notebook. Check NGROK_DOMAIN and any older session.")

    def open_domain(self):
        binary = self.binary("ngrok")
        self.stage = "ngrok connection"
        self.proxy = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_for(self))
        self.worker = threading.Thread(target=self.proxy.serve_forever, daemon=True)
        self.worker.start()
        self.local = f"http://127.0.0.1:{self.proxy.server_port}"
        self.tunnel = subprocess.Popen(
            [binary, "http", self.local, "--url", self.public, "--inspect=false",
             "--log=stdout", "--log-format=json"],
            env=_env(NGROK_AUTHTOKEN=self.tunnel_token), start_new_session=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.processes.append(self.tunnel)
        self.tunnel_token = ""
        # Discard raw logs because auth failures can include the supplied token.
        def drain(proc):
            with proc.stdout:
                for line in proc.stdout:
                    error = re.search(rb"ERR_NGROK_[0-9]+", line)
                    if error:
                        self.tunnel_error = error.group().decode()
        self.reader = threading.Thread(target=drain, args=(self.tunnel,), daemon=True)
        self.reader.start()
        self.wait_domain()

    def wait_domain(self):
        last = "No reply"
        until = time.monotonic() + VERIFY_SECONDS
        while time.monotonic() < until:
            if self.tunnel.poll() is not None:
                self.reader.join(timeout=1)
                raise RuntimeError(f"ngrok stopped {self.tunnel_error}. Check your domain, account token, host policy and other active sessions.")
            try:
                self.verify_identity(self.public)
                return
            except RuntimeError as exc:
                last = str(exc)
                time.sleep(2)
        raise RuntimeError(f"The configured domain is unavailable. {last} {self.tunnel_error}")

    def start_model(self):
        binary = self.binary("ollama")
        self.stage = "Ollama startup"
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            address = f"127.0.0.1:{sock.getsockname()[1]}"
        self.url = "http://" + address
        env = _env(OLLAMA_HOST=address, OLLAMA_MODELS=str(MODEL_DIR),
                   OLLAMA_SCHED_SPREAD="1", OLLAMA_NUM_PARALLEL="1",
                   OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_KEEP_ALIVE="-1",
                   OLLAMA_CONTEXT_LENGTH="32768", OLLAMA_FLASH_ATTENTION="1",
                   OLLAMA_KV_CACHE_TYPE="q8_0", OLLAMA_NO_CLOUD="1")
        self.ollama = self.spawn([binary, "serve"], "ollama.log", env=env)
        for _ in range(90):
            if self.ollama.poll() is not None:
                raise RuntimeError("Ollama exited. See ollama.log.")
            try:
                tags, _ = get_json(self.url + "/api/tags", timeout=2)
                break
            except RuntimeError:
                time.sleep(1)
        else:
            raise RuntimeError("Ollama startup timed out.")
        self.stage = "model download"
        if not any(m.get("name") == self.model for m in tags.get("models", [])):
            self.run([binary, "pull", self.model], env=env)
        self.stage = "agent template"
        self.agent_model = "qwen-agent-local:14b"
        info, _ = get_json(self.url+"/api/show", payload={"model":self.model})
        template = info["template"]
        if not all(t in template for t in ("<tools>", "<tool_call>", ".ToolCalls")):
            raise RuntimeError("Unexpected base template. Review before patching.")
        template = template.replace("within <tools></tools> XML tags", "below")
        template = template.replace("<tools>", "").replace("</tools>", "")
        template = template.replace("# Tools", "# Available functions")
        template = template.replace('{"name": <function-name>, "arguments": <args-json-object>}',
            '{"name": "example_function", "arguments": {"path": "example.txt"}}')
        template = template.replace("\n</tool_call>", """\n</tool_call>
The example illustrates syntax only. Use only a listed function and its actual schema.
When requesting a function, begin with <tool_call> and end with </tool_call>.
Wait for the result before reporting success. Never invent file contents.""",1)
        result,_ = get_json(self.url+"/api/create", payload={"model":self.agent_model,
            "from":self.model,"template":template,"stream":False},timeout=180)
        if result.get("status") != "success":
            raise RuntimeError("Local agent model creation failed.")
        self.stage = "model warm-up"
        self.ready = True
        self.confirm_chat(self.local, 600)

    def confirm_chat(self, base, timeout):
        self.verify_identity(base)
        payload = {"model":self.model, "messages":[{"role":"user","content":"Reply with OK."}],
                   "stream":False, "temperature":0, "max_tokens":8}
        data, _ = get_json(base + "/v1/chat/completions", key=self.key, payload=payload, timeout=timeout)
        try:
            if data["choices"][0]["message"]["content"].strip():
                return
        except (AttributeError, KeyError, TypeError, IndexError):
            pass
        raise RuntimeError("The server returned no assistant text.")

    def copilot_model(self):
        """Print just the model block for chatLanguageModels.json, without either secret."""
        print(json.dumps({"id":self.model, "name":"Qwen Coder 14B",
                          "url":self.public + "/v1/chat/completions",
                          "apiType":"chat-completions", "toolCalling":True, "vision":False,
                          "maxInputTokens":24576, "maxOutputTokens":4096}, indent=2))

    def test_agent(self):
        self.verify_identity(self.public)
        endpoint = self.public + "/v1/chat/completions"
        p = {"model":self.model,"temperature":0,"max_tokens":512,
             "messages":[{"role":"user","content":"Use read_file to read main.py. Then reply with only its contents."}],
             "tools":[{"type":"function","function":{"name":"read_file","description":"Read a file.",
             "parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}}]}
        results=[]
        for stream in (False,True):
            p["stream"]=stream
            label="Streaming" if stream else "Non-streaming"
            if not stream:
                data,_=get_json(endpoint,key=self.key,payload=p,timeout=240)
                calls=data["choices"][0]["message"].get("tool_calls") or []
            else:
                req=urllib.request.Request(endpoint,data=json.dumps(p).encode(),headers={"Content-Type":"application/json"})
                req.add_unredirected_header("Authorization","Bearer "+self.key)
                parts={}
                with public_http.open(req,timeout=240) as response:
                    for line in response:
                        if not line.startswith(b"data:"): continue
                        raw=line[5:].strip()
                        if raw==b"[DONE]": break
                        for choice in json.loads(raw)["choices"]:
                            for item in choice["delta"].get("tool_calls") or []:
                                a=parts.setdefault(item["index"],{"id":"","type":"function","function":{"name":"","arguments":""}})
                                a["id"]=item.get("id") or a["id"]
                                for k in ("name","arguments"):
                                    a["function"][k]+=(item.get("function") or {}).get(k) or ""
                calls=list(parts.values())
            try:
                f=calls[0]["function"]
                valid=(len(calls)==1 and calls[0]["id"] and f["name"]=="read_file"
                       and json.loads(f["arguments"])=={"path":"main.py"})
            except (IndexError,KeyError,TypeError,ValueError):
                valid=False
            results.append((label+" call",bool(valid)))
            if not valid: continue
            marker=secrets.token_hex(6)
            follow=dict(p,stream=False,messages=p["messages"]+[
                {"role":"assistant","content":"","tool_calls":calls},
                {"role":"tool","tool_call_id":calls[0]["id"],"content":marker}])
            data,_=get_json(endpoint,key=self.key,payload=follow,timeout=240)
            msg=data["choices"][0]["message"]
            results.append((label+" result",marker in (msg.get("content") or "") and not msg.get("tool_calls")))
        self.test_results=results
        return len(results)==4 and all(v for _,v in results)


    def launch(self):
        if platform.system() != "Linux" or platform.machine() != "x86_64":
            raise RuntimeError("This cell requires a Linux x86_64 runtime.")
        self.open_domain()  # Detect invalid credentials before downloading the model.
        self.start_model()
        self.stage = "public endpoint verification"
        self.wait_domain()
        data, _ = get_json(self.public + "/v1/models", key=self.key, timeout=12)
        if not any(m.get("id") == self.model for m in data.get("data",[])):
            raise RuntimeError("Missing model in /v1/models.")
        self.confirm_chat(self.public, 90)
        if self.tunnel.poll() is not None or not self.live():
            raise RuntimeError("The tunnel or model stopped.")
        return self.public

def start():
    server = CodingServer()
    try:
        url = server.launch()
        try:
            passed = server.test_agent()
        except Exception as exc:
            print("Agent probe error", type(exc).__name__)
            passed = False
        print("Agent probe", getattr(server, "test_results", []))
        if not passed:
            print("Agent probe incomplete. Use ordinary chat.")
        print("URL", url + "/v1/chat/completions")
        print("Model", server.model)
        print("Use your saved OLLAMA_PROXY_TOKEN in the client.")
        atexit.register(server.stop)
        return server
    except BaseException:
        server.stop()
        raise


if __name__ == "__main__":
    if "_coding_server" in globals():
        _coding_server.stop()
        atexit.unregister(_coding_server.stop)
    _coding_server = start()
    if "get_ipython" not in globals():
        try:
            while _coding_server.live() and _coding_server.tunnel.poll() is None:
                time.sleep(2)
        except KeyboardInterrupt:
            pass
        finally:
            _coding_server.stop()
