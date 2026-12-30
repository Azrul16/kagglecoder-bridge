"""Build the portable notebook from the same source CI imports."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / "Qwen-Fixed-Endpoint.ipynb"
setup = """# KaggleCoder Bridge
Use a permitted Linux x86-64 GPU host. Add NGROK_DOMAIN (hostname only), NGROK_AUTHTOKEN and a separate OLLAMA_PROXY_TOKEN to secrets or environment. Keep the key private. Read README.md before running. This starts a public authenticated tunnel. Agent support is experimental. Keep tool approvals enabled. Stop from another cell with `_coding_server.stop()`.
"""
deps = " ".join('"'+d+'"' for d in (root/"requirements.txt").read_text().splitlines() if d)
code = "%pip install -q "+deps+"\n"+(root/"bridge.py").read_text()
nb = dict(nbformat=4, nbformat_minor=5, metadata=dict(kernelspec=dict(name="python3",language="python",display_name="Python 3")),cells=[
    dict(id="instructions",cell_type="markdown",source=setup.splitlines(True),metadata={}),
    dict(id="bridge",cell_type="code",source=code.splitlines(True),metadata={},outputs=[],execution_count=None)])
data = json.dumps(nb,indent=1)+"\n"
if "--check" in sys.argv:
    if target.read_text()!=data:
        sys.exit("Regenerate Qwen-Fixed-Endpoint.ipynb")
else:
    target.write_text(data)
