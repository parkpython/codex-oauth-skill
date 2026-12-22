"""Find possible model integrations by line. Never import the project or print its source."""

import argparse
import os
from pathlib import Path
import re
import stat


MAX_BYTES = 512 * 1024
SKIP_DIRS = set("""
    node_modules bower_components vendor third_party site-packages venv virtualenv
    __pycache__ dist build target coverage out bin obj pods deriveddata generated
    config configuration settings env environments secrets credentials logs cache fixtures
""".split())
SOURCE = set("""
    .py .js .jsx .mjs .cjs .ts .tsx .mts .cts .vue .svelte .html .htm .sh .bash .zsh .ps1
    .go .rs .rb .php .cs .java .kt .swift .dart .scala .ex .exs .cpp
""".split())
SKIP_NAME = re.compile(
    r"(?:^|[._-])(?:env|settings|config|credentials?|secrets?|generated|min|bundle|log)[._-]",
    re.I,
)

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
    "key-ref": r"\b(?:(?:azure_)?openai|llm)_api_key\b",
    "key-check": r"\b(?:if|unless|guard|assert)\b.{0,80}?\b(?:(?:(?:azure_)?openai|llm)_?)?api_?key\b",
}
PATTERNS = [(tag, re.compile(rule, re.I)) for tag, rule in RULES.items()]


def sources(root):
    for directory, dirs, files in os.walk(root, followlinks=False):
        base = Path(directory)
        dirs[:] = sorted(
            name for name in dirs
            if not name.startswith(".") and name.lower() not in SKIP_DIRS
            and not (base / name).is_symlink()
        )
        for name in sorted(files):
            path = base / name
            if name.startswith(".") or path.suffix.lower() not in SOURCE or SKIP_NAME.search(name):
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
        for number, line in enumerate(source.splitlines(), 1):
            if line.lstrip().startswith(("#", "//", "/*", "*", "<!--")):
                continue
            tags = [tag for tag, pattern in PATTERNS if pattern.search(line)]
            if tags:
                print(f"{label}:{number}  {', '.join(tags)}")


if __name__ == "__main__":
    main()
