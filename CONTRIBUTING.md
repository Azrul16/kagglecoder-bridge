# Contributing to KaggleCoder Bridge

Documentation, minimal reproductions, tests and code changes are welcome. You can work on the adapter without a GPU.

## First contributions

- **Good first issue:** add a test that confirms multiple fenced JSON examples remain plain text. Cover a malformed closing tag too.
- **Good first issue:** add a mock response containing a native tool call and assert its original ID survives conversion and SSE delivery.
- **High priority:** reproduce the failed tool-result checks. Start with a synthetic assistant call ID and a random marker returned by a mock tool. Check how the template encodes the assistant and tool messages. Record whether the model repeats the call or omits the marker. Keep the assertion strict. Never supply the marker in the initial prompt.
- **Performance:** compare time to first event with and without buffering. Report model, context, hardware and prompt size.
- **Reliability:** test updated Ollama templates and provide actionable diagnostics for incompatible formats.

## Development workflow

1. Search [existing issues](https://github.com/Azrul16/kagglecoder-bridge/issues). Discuss broad changes before implementation. Use a bug or feature template.
2. Fork the repository and clone your fork. Create a topic branch with `git switch -c fix/tool-result-history`.
3. Use Python 3.12 or 3.13 in a virtual environment. Install with `python -m pip install -r requirements.txt`.
4. Change bridge.py and add a focused regression test in tests/. Keep tests deterministic. Mock external calls and bind local HTTP fixtures to loopback.
5. Run these checks from the repository root.

```bash
python scripts/build_notebook.py
python -m unittest discover -s tests -v
python scripts/build_notebook.py --check
git diff --check
git status --short
```

6. Review the diff, commit only relevant files, push your branch to your fork and open a pull request against main. Link the issue and state which live paths remain untested.

## Review expectations

Keep ordinary chat compatible. Preserve client approvals. Never convert arbitrary prose into actions. Document new flags and provide positive and negative tests for schema or permission changes. Avoid dependencies that require a GPU for CI. No credentials, user prompts, live domains, model weights, generated outputs or machine-specific IDE settings in commits.

By contributing, you agree that your contribution can be distributed under this project's MIT license. Follow the [code of conduct](CODE_OF_CONDUCT.md). Report vulnerabilities according to [SECURITY.md](SECURITY.md).
