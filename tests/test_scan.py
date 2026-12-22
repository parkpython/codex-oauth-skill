"""Offline checks for the standalone source inventory."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCANNER = Path(__file__).resolve().parents[1] / "skills/codex-oauth/scripts/scan.py"


class ScanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "sample"
        self.root.mkdir()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def run_scan(self, path=None):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(SCANNER), str(path or self.root)],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=10,
        )

    def scan(self):
        result = self.run_scan()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout.splitlines()

    def test_key_checks_and_separate_calls(self):
        self.write("src/분류.py", """from openai import OpenAI
api_key = os.getenv("OPENAI_API_KEY")
if not api_key: raise ValueError("do not echo this")
client.chat.completions.create(messages=messages)
client.responses.parse(input=question)
client.embeddings.create(input=question)
client.audio.transcriptions.create(file=clip)
client.images.generate(prompt=caption)
client.responses.create(tools=[{"type": "image_generation"}])
""")
        self.assertEqual(self.scan(), [
            "src/분류.py:1  openai",
            "src/분류.py:2  key-ref",
            "src/분류.py:3  key-check",
            "src/분류.py:4  chat",
            "src/분류.py:5  responses",
            "src/분류.py:6  embeddings",
            "src/분류.py:7  transcription",
            "src/분류.py:8  image-generation",
            "src/분류.py:9  responses, image-generation",
        ])

    def test_worker_and_gateway(self):
        self.write("worker.ts", """import { Codex } from "@openai/codex-sdk"
spawn("codex", ["exec", "-"])
const model = "openai-codex/example"
const gateway = new OpenClawRuntimeClient()
fetch("https://api.openai.com/v1/responses")
if (!process.env.OPENAI_API_KEY) throw Error("missing")
""")
        self.write("jobs/task.sh", "codex login status\n")
        self.assertEqual(self.scan(), [
            "worker.ts:1  codex-sdk",
            "worker.ts:2  codex-cli",
            "worker.ts:3  codex-provider",
            "worker.ts:4  openclaw",
            "worker.ts:5  openai, responses",
            "worker.ts:6  key-ref, key-check",
            "jobs/task.sh:1  codex-cli",
        ])

    def test_indirect_cli_and_html_client(self):
        self.write("worker.py", """features = {"image_generation": False}
args = [binary, "exec", "--ignore-user-config"]
args.extend(["--output-last-message", path])
""")
        self.write("reader.html", "<script>fetch(base + '/chat/completions')</script>")
        self.assertEqual(self.scan(), [
            "reader.html:1  chat",
            "worker.py:2  codex-cli-flags",
            "worker.py:3  codex-cli-flags",
        ])

    def test_first_run_key_prompt_without_importing_config(self):
        self.write("app/config.py", """open("config_was_run", "w").close()
if not defaults.get("OPENAI_API_KEY") and not os.getenv("OPENAI_API_KEY"):
    key = getpass(prompt="Please enter your OpenAI API key: ")
defaults["OPENAI_API_KEY"] = "synthetic-value-do-not-print"
""")
        self.assertEqual(self.scan(), [
            "app/config.py:2  key-ref, key-check",
            "app/config.py:3  key-prompt",
            "app/config.py:4  key-ref",
        ])
        self.assertFalse((self.root / "config_was_run").exists())

    def test_multiline_key_prompt_uses_call_line(self):
        self.write("settings.py", """from getpass import getpass
password = getpass("Database password: ")
key = getpass(
    prompt="OpenAI API key: "
)
""")
        self.assertEqual(self.scan(), ["settings.py:3  key-prompt"])

    def test_config_source_files_and_directories(self):
        self.write("app.config.ts", 'if (!process.env.OPENAI_API_KEY) throw Error("missing")')
        self.write("config/providers/openai.py", 'key = os.getenv("OPENAI_API_KEY")')
        self.write("settings/client.js", 'const key = process.env.OPENAI_API_KEY')
        self.assertEqual(self.scan(), [
            "app.config.ts:1  key-ref, key-check",
            "config/providers/openai.py:1  key-ref",
            "settings/client.js:1  key-ref",
        ])

    def test_prompt_identified_by_destination_or_fallback(self):
        self.write("config/api_key.py", """api_key = getpass("Enter key")
client.api_key: str = typer.prompt("Enter key")
key = os.getenv("OPENAI_API_KEY") or input("Value: ")
password = getpass("Database password")
""")
        self.assertEqual(self.scan(), [
            "config/api_key.py:1  key-prompt",
            "config/api_key.py:2  key-prompt",
            "config/api_key.py:3  key-ref, key-prompt",
        ])

    def test_optional_read_required_lookup_and_multiline_guard(self):
        self.write("configuration/local/providers.py", """k = os.getenv("OPENAI_API_KEY")
required = os.environ["OPENAI_API_KEY"]
if (
    not os.getenv("LLM_API_KEY")
):
    raise ValueError("missing")
if debug: log_name("OPENAI_API_KEY")
""")
        self.assertEqual(self.scan(), [
            "configuration/local/providers.py:1  key-ref",
            "configuration/local/providers.py:2  key-ref, key-check",
            "configuration/local/providers.py:3  key-check",
            "configuration/local/providers.py:4  key-ref",
            "configuration/local/providers.py:7  key-ref",
        ])

    def test_fallback_for_unparseable_config_does_not_log_source(self):
        self.write("config.py", """if not os.getenv("OPENAI_API_KEY"):
    key = input("API key: ")
bad = (synthetic_private_value
""")
        self.assertEqual(self.scan(), [
            "config.py:1  key-ref, key-check",
            "config.py:2  key-prompt",
        ])

    def test_skip_private_settings_and_data(self):
        for name in (
            ".env", ".env.local", "env.local.ts", "env/lib/app.py", "config/.env.py",
            "config/keys.json", "config/private.py", "settings.local.py",
            "config/secrets.py", "secrets/keys.py", "config/credentials.py",
            "credentials/keys.py", "logs/config.py",
        ):
            self.write(name, 'OPENAI_API_KEY = "synthetic-value-do-not-print"')
        self.assertEqual(self.scan(), [])

    def test_no_imports_or_unrelated_files(self):
        for name in (
            ".hidden.py", ".git/hooks/task.py", "node_modules/api/index.js",
            "vendor/client.go", "app/dist/bundle.js", "client.min.js", "README.md", "client.json",
        ):
            self.write(name, "codex exec")
        self.write("large.js", "codex exec" + " " * (512 * 1024))
        self.write("binary.py", "codex exec\0")
        self.write("ui.ts", "// codex exec\nconst codex = 'label'\n")
        self.write("app.py", "open('unexpected', 'w').close()\n# codex exec\n")
        self.assertEqual(self.scan(), [])
        self.assertFalse((self.root / "unexpected").exists())

    def test_symlinks(self):
        outside = self.root.parent / "other"
        outside.mkdir()
        source = outside / "client.py"
        source.write_text("codex exec", encoding="utf-8")
        try:
            (self.root / "link.py").symlink_to(source)
            (self.root / "linked").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Symlinks unavailable")
        self.assertEqual(self.scan(), [])
        result = self.run_scan(self.root / "linked")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
