# codex-oauth

This Codex skill helps you change an app so it can use your local Codex login for text generation. Open the app’s repository in Codex and tell it which feature you want to change.

I built a book search tool that used Codex to answer questions. When I removed the OpenAI API key, search stopped working. The app still called the embeddings API to turn each question into a vector. That’s why the skill traces each feature separately.

## Install

Paste this into Codex.

```text
$skill-installer Install https://github.com/parkpython/codex-oauth-skill/tree/main/skills/codex-oauth
```

You can also copy the [codex-oauth folder](skills/codex-oauth) into `~/.agents/skills/`. If it doesn’t appear in the skill list, restart Codex.

## Use it in your project

To check where the key is still needed, ask Codex in the app’s repository.

```text
$codex-oauth What would break if I removed OPENAI_API_KEY?
Show me the relevant files without editing them.
```

To change one feature, describe what the app should keep doing.

```text
$codex-oauth Use my Codex login to classify comments. Keep the existing JSON format.
If the connection drops halfway through a response, don’t write it to the database.
```

The [local examples](skills/codex-oauth/references/local.md) use the ChatGPT session you set up with `codex login`. Prompts go to the model service and count toward your account’s usage limits. Keep your personal session off shared servers. Apps where users sign in individually need a [separate login flow](skills/codex-oauth/references/app-login.md). Both guides are in Korean.

## Field test with ShellGPT

I tried the skill on a local copy of [ShellGPT 1.5.1](https://github.com/TheR1D/shell_gpt/tree/a082bd5327ce0c4ef5a0284d9060e833be9444a6). The scanner found the [OpenAI client](https://github.com/TheR1D/shell_gpt/blob/a082bd5327ce0c4ef5a0284d9060e833be9444a6/sgpt/handlers/handler.py#L17-L33). It skipped the [first-run key prompt](https://github.com/TheR1D/shell_gpt/blob/a082bd5327ce0c4ef5a0284d9060e833be9444a6/sgpt/config.py#L65-L67) in `config.py`. Both needed changes before `sgpt` could start without a key.

I added an opt-in text mode using the skill’s [Python adapter](skills/codex-oauth/assets/codex_text.py). With no API key and the response cache disabled, I ran three live requests. The first was a simple calculation. In the next two, I gave ShellGPT a random parcel label and asked for it again from a new process using the same chat ID. It returned the exact label.

This change was local to the test copy. Installing the skill alone won’t change ShellGPT. I didn’t test shell execution or function calls through Codex.

## Run the scanner separately

From the root of this repository, point the scanner at your app.

```sh
python3 -I skills/codex-oauth/scripts/scan.py ../my-app
```

For example, a search app might produce these matches.

```text
search.py:14  embeddings
search.py:28  chat
```

The scanner prints file names, line numbers and tags. It runs locally without executing the app or making network requests. It skips configuration files and can miss calls hidden behind wrappers or split across lines.

## Tests

The offline tests use simulated responses. They require Python 3.10+ and Node.js 20+ with no extra packages.

```sh
python3 -m unittest discover -s tests
node --test tests/stream.test.mjs
```
