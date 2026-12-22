import assert from "node:assert/strict";
import test from "node:test";
import { readTurn } from "../skills/codex-oauth/assets/stream.mjs";

const done = { type: "turn.completed" };
const message = (text, id = "a", type = "item.completed") => ({
  type, item: { type: "agent_message", id, text },
});

test("previews replace changed text by ID and skip repeated snapshots", async () => {
  async function* events() {
    yield { type: "thread.started" };
    yield { type: "turn.started" };
    yield { type: "item.completed", item: { type: "reasoning", text: "hidden" } };
    yield message("", "a", "item.started");
    yield message("One", "a", "item.updated");
    yield message("One more", "a", "item.updated");
    yield message("Two", "b");
    yield message("First");
    yield message("First");
    yield done;
  }
  const previews = [];
  const result = await readTurn(events(), async text => previews.push(text));
  assert.deepEqual(previews, ["One", "One more", "One more\n\nTwo", "First\n\nTwo"]);
  assert.equal(result, previews.at(-1));
});

test("requires a completed turn and nonblank final text", async () => {
  await assert.rejects(readTurn([message("draft")]), /turn.completed/);
  await assert.rejects(readTurn([done]), /no text/);
  await assert.rejects(readTurn([message("draft"), message("  "), done]), /no text/);
  await assert.rejects(readTurn([message("draft"), done, message("late")]));
});

test("tool items, malformed messages and unknown events fail closed", async () => {
  for (const type of ["command_execution", "file_change", "web_search", "mcp_tool_call", "other"]) {
    const tool = { type: "item.started", item: { type } };
    await assert.rejects(readTurn([message("draft"), tool, done]));
  }
  for (const invalid of [message(42), message("x", ""), { type: "unknown" }]) {
    await assert.rejects(readTurn([message("draft"), invalid, done]));
  }
});

test("a partial preview cannot turn a failure into success or expose diagnostics", async () => {
  for (const type of ["error", "turn.failed"]) {
    const failure = { type, message: "private", error: { message: "private" } };
    await assert.rejects(readTurn([message("draft"), failure, done]), /Codex text stream failed/);
  }
  async function* broken() {
    yield message("draft");
    throw new Error("private");
  }
  await assert.rejects(readTurn(broken()), { message: "Codex text stream failed" });
});

test("cancellation prevents stale updates and closes the iterator", async () => {
  const controller = new AbortController();
  let closed = false;
  async function* events() {
    try {
      yield message("preview");
      yield message("stale");
      yield done;
    } finally {
      closed = true;
    }
  }
  const previews = [];
  const onText = text => {
    previews.push(text);
    controller.abort();
  };
  await assert.rejects(readTurn(events(), onText, controller.signal), { name: "AbortError" });
  assert.equal(closed, true);
  await assert.rejects(readTurn([message("late"), done], onText, controller.signal), { name: "AbortError" });
  assert.deepEqual(previews, ["preview"]);
});

test("a nonfatal notice neither aborts nor completes a turn", async () => {
  const notice = { type: "item.completed", item: { type: "error", message: "unavailable" } };
  assert.equal(await readTurn([notice, message("ok"), done]), "ok");
  await assert.rejects(readTurn([notice, message("draft")]));
  await assert.rejects(readTurn([notice, message("draft"), { type: "error" }]));
});
