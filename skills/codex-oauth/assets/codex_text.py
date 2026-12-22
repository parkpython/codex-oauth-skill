"""One local, text-only Codex turn. Import run_text in a trusted desktop app."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


class CodexError(RuntimeError):
    """The caller must not commit an answer or switch providers on failure."""


_ENV = {
    "HOME", "USER", "LOGNAME", "PATH", "TMPDIR", "TEMP", "TMP", "LANG",
    "LC_ALL", "LC_CTYPE", "TZ", "CODEX_HOME", "SSL_CERT_FILE", "SSL_CERT_DIR",
    "SYSTEMROOT", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
}
_OFF = (
    "apps", "browser_use", "browser_use_external", "code_mode", "code_mode_host",
    "computer_use", "goals", "hooks", "image_generation", "in_app_browser",
    "memories", "multi_agent", "multi_agent_v2", "plugins", "remote_plugin",
    "shell_tool", "skill_search", "tool_suggest", "unified_exec", "view_image",
    "workspace_dependencies",
)


def _invoke(args, root, env, timeout, prompt=""):
    try:
        return subprocess.run(
            args, cwd=root, env=env, input=prompt, encoding="utf-8",
            capture_output=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        raise CodexError("Codex timed out") from None
    except (OSError, UnicodeError):
        raise CodexError("Cannot run the Codex CLI or decode its output") from None


def _check_login(result):
    status = result.stdout + "\n" + result.stderr
    if result.returncode or not re.search(
        r"(?im)^\s*logged in (?:using|with) chatgpt\b", status
    ):
        raise CodexError("ChatGPT login unconfirmed. Check codex login status.")


def _check_turn(result):
    if result.returncode:
        raise CodexError(f"codex exec exited with status {result.returncode}")
    completed = False
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            raise CodexError("Malformed Codex event") from None
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            raise CodexError("Malformed Codex event")
        kind = event["type"]
        if completed:
            raise CodexError("Unexpected event after turn completion")
        if kind in {"turn.failed", "error"}:
            raise CodexError("Codex reported a failed turn")
        if kind in {"thread.started", "turn.started"}:
            continue
        if kind in {"item.started", "item.updated", "item.completed"}:
            item = event.get("item")
            # A completed error item is a nonfatal notice, unlike a top-level error.
            if kind == "item.completed" and isinstance(item, dict) and item.get("type") == "error":
                continue
            if not isinstance(item, dict) or item.get("type") not in {"reasoning", "agent_message"}:
                raise CodexError("Unexpected item in a text-only turn")
        elif kind == "turn.completed":
            completed = True
        else:
            raise CodexError("Unknown Codex event")
    if not completed:
        raise CodexError("Incomplete Codex turn")


def run_text(prompt: str, *, schema: dict | None = None, model: str | None = None,
             timeout: float = 120, executable: str = "codex") -> str:
    """Return final text. For structured output, validate it in the calling app."""
    if not prompt.strip() or timeout <= 0:
        raise ValueError("Expected a nonempty prompt and a positive timeout")
    path = shutil.which(executable)
    if not path:
        raise CodexError("Codex CLI not found")
    cli = str(Path(path).resolve())
    env = {k: v for k, v in os.environ.items() if k in _ENV}
    with tempfile.TemporaryDirectory(prefix="codex-text-") as folder:
        root = Path(folder).resolve()
        _check_login(_invoke([cli, "login", "status"], root, env, 15))
        answer = root / "answer.txt"
        args = [
            cli, "exec", "--ephemeral", "--ignore-user-config",
            "--sandbox", "read-only", "--skip-git-repo-check", "--json",
            "--output-last-message", str(answer),
            "-c", 'forced_login_method="chatgpt"', "-c", 'approval_policy="never"',
            "-c", 'web_search="disabled"', "-c", "project_doc_max_bytes=0",
            "-c", 'history.persistence="none"', "-c", "mcp_servers={}",
            "-c", 'shell_environment_policy.inherit="none"',
        ]
        for feature in _OFF:
            args.extend(["-c", f"features.{feature}=false"])
        if model:
            args.extend(["--model", model])
        if schema is not None:
            spec = root / "schema.json"
            spec.write_text(json.dumps(schema, allow_nan=False), encoding="utf-8")
            args.extend(["--output-schema", str(spec)])
        _check_turn(_invoke([*args, "-"], root, env, timeout, prompt))
        if not answer.is_file() or answer.is_symlink():
            raise CodexError("Missing Codex answer")
        text = answer.read_text(encoding="utf-8").strip()
        if not text:
            raise CodexError("Empty Codex answer")
        return text
