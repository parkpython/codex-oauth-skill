"""Find possible model integrations by line. Never import the project or print its source."""

import argparse
import ast
import os
from pathlib import Path
import re
import stat
import warnings


MAX_BYTES = 512 * 1024
SKIP_DIRS = set("""
    node_modules bower_components vendor third_party site-packages venv virtualenv
    __pycache__ dist build target coverage out bin obj pods deriveddata generated
    env environments logs cache fixtures
""".split())
SOURCE = set("""
    .py .js .jsx .mjs .cjs .ts .tsx .mts .cts .vue .svelte .html .htm .sh .bash .zsh .ps1
    .go .rs .rb .php .cs .java .kt .swift .dart .scala .ex .exs .cpp
""".split())
# Config modules often prompt for a key during import. Skip private overrides
# and credential stores even when they live next to that code.
PRIVATE_NAME = re.compile(r"(?:^|[._-])(?:env|credentials?|secrets?|private|tokens?)(?:[._-]|$)", re.I)
SKIP_NAME = re.compile(r"(?:^|[._-])(?:generated|min|bundle|log)[._-]|(?:^|\.)local\.", re.I)

# Tags point to candidates. An import, a model name or a key read alone proves no login.
RULES = {
    "openai": r"""\b(?:Async|Azure|AsyncAzure)?OpenAI\s*\(|\b(?:from|import)\s+['"]?openai\b|"""
              r"""\brequire\(\s*['"]openai['"]|\bapi\.openai\.com\b""",
    "chat": r"\bchat\.completions\.(?:create|parse|stream|new)\b|/chat/completions\b|\bChatCompletion\.create\b",
    "responses": r"\bresponses\.(?:create|parse|stream|new)\b|/v1/responses\b",
    "embeddings": r"\bembeddings?\.(?:create|new)\b|/embeddings\b",
    "transcription": r"\btranscriptions\.(?:create|new)\b|/audio/transcriptions\b",
    "image-generation": r"\bimages\.(?:generate|edit|new|create_variation)\b|['\"]type['\"]\s*:\s*['\"]image_generation['\"]|"
                        r"/images/(?:generations|edits|variations)\b",
    "codex-sdk": r"@openai/codex-sdk\b|\bopenai_codex\b|\bnew\s+Codex\s*\(",
    "codex-cli": r"""\bcodex(?:\.exe)?(?:\s+|['"]\s*,\s*\[?['"])(?:exec|login|app-server)\b|"""
                 r"""\b(?:spawn|execFile|Command::new|exec\.Command)\(\s*['"]codex['"]""",
    "openclaw": r"\bopenclaw\b|\bopenclaw_(?:runtime|gateway|api|base)\w*|\bOpenClawRuntime\w*",
    "codex-provider": r"\bopenai-codex/|\bcodex_oauth\b|\bforced_login_method\b",
    "codex-cli-flags": r"--(?:output-last-message|skip-git-repo-check|ignore-user-config)\b",
    "key-ref": r"\b(?:(?:azure_?)?openai|llm)_?api_?key\b",
    "key-check": r"\b(?:if|unless|guard|assert)\b.{0,120}?\b(?:(?:(?:azure_?)?openai|llm)_?)?api_?key\b",
}
PATTERNS = [(tag, re.compile(rule, re.I)) for tag, rule in RULES.items()]
KEY_LABEL = re.compile(r"\b_*(?:(?:azure[ _-]?)?openai[ _-]?|llm[ _-]?)?api[ _-]?key\b|\bopenai key\b", re.I)
PROMPT = re.compile(r"\b(?:getpass|input|prompt|ask|password)\s*\(", re.I)


def node_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def mentions_key(node):
    for part in ast.walk(node):
        value = part.value if isinstance(part, ast.Constant) else node_name(part)
        if isinstance(value, str) and KEY_LABEL.search(value):
            return True
    return False


def is_prompt(node):
    return isinstance(node, ast.Call) and node_name(node.func) in {
        "getpass", "input", "prompt", "ask", "password",
    }


def python_checks(source):
    """Locate multi-line guards and prompts without evaluating project code."""
    try:
        with warnings.catch_warnings():
            # Parser diagnostics can quote the source line.
            warnings.simplefilter("ignore")
            tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return None

    checks = {}
    # A prompt labelled only "Enter key" can still have an explicit API key
    # destination, or be the fallback for an empty environment variable.
    key_inputs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if node.value and any(mentions_key(target) for target in targets):
                key_inputs.update(child for child in ast.walk(node.value) if is_prompt(child))
        elif isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            if any(mentions_key(value) for value in node.values[:-1]):
                key_inputs.add(node.values[-1])
        elif isinstance(node, (ast.If, ast.IfExp, ast.Assert)) and mentions_key(node.test):
            checks.setdefault(node.lineno, set()).add("key-check")
        elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
            if node_name(node.value) == "environ" and mentions_key(node.slice):
                checks.setdefault(node.lineno, set()).add("key-check")
        elif is_prompt(node) and (node in key_inputs or mentions_key(node)):
            checks.setdefault(node.lineno, set()).add("key-prompt")
    return checks


def sources(root):
    for directory, dirs, files in os.walk(root, followlinks=False):
        base = Path(directory)
        dirs[:] = sorted(
            name for name in dirs
            if not name.startswith(".") and name.lower() not in SKIP_DIRS
            and not PRIVATE_NAME.search(name)
            and not (base / name).is_symlink()
        )
        for name in sorted(files):
            path = base / name
            if (name.startswith(".") or path.suffix.lower() not in SOURCE
                    or PRIVATE_NAME.search(name) or SKIP_NAME.search(name)):
                continue
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
                    continue
                with path.open("rb") as source:
                    data = source.read(MAX_BYTES + 1)
                if len(data) <= MAX_BYTES and b"\0" not in data:
                    yield path.relative_to(root), data.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                continue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, metavar="PATH", help="Project directory")
    root = parser.parse_args().path
    if root.is_symlink() or not root.is_dir():
        parser.error("Pass a project directory, not a file or symlink.")
    for path, source in sources(root):
        # Keep terminal controls and embedded newlines out of reports.
        label = "".join(c if c.isprintable() else "?" for c in path.as_posix())
        checks = python_checks(source) if path.suffix.lower() == ".py" and KEY_LABEL.search(source) else None
        for number, line in enumerate(source.splitlines(), 1):
            if line.lstrip().startswith(("#", "//", "/*", "*", "<!--")):
                continue
            tags = [tag for tag, pattern in PATTERNS
                    if (checks is None or tag != "key-check") and pattern.search(line)]
            if checks is not None:
                tags.extend(sorted(checks.get(number, ())))
            elif PROMPT.search(line) and KEY_LABEL.search(line):
                tags.append("key-prompt")
            if tags:
                print(f"{label}:{number}  {', '.join(tags)}")


if __name__ == "__main__":
    main()
