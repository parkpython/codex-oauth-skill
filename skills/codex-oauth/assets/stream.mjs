// Pass the same AbortSignal to thread.runStreamed(input, { signal }).
// Replace the preview on each callback. Commit only the resolved return value.
// Rejecting a tool event cannot undo a tool call. Restrict tools before starting.
export async function readTurn(events, onText = () => {}, signal) {
  const messages = new Map();
  let text = "";
  let complete = false;

  function checkAbort() {
    if (signal?.aborted) throw new DOMException("Turn cancelled", "AbortError");
  }

  checkAbort();
  try {
    for await (const event of events) {
      checkAbort();
      if (complete) throw new Error("Unexpected event after turn completion");
      switch (event.type) {
        case "thread.started":
        case "turn.started":
          continue;
        case "turn.completed":
          complete = true;
          continue;
        case "turn.failed":
        case "error":
          throw new Error("Turn failed");
        case "item.started":
        case "item.updated":
        case "item.completed":
          break;
        default:
          throw new Error("Unknown event");
      }

      const { item } = event;
      if (item.type === "reasoning") continue;
      if (event.type === "item.completed" && item.type === "error") continue;
      if (item.type !== "agent_message") throw new Error("Unexpected item");
      if (typeof item.id !== "string" || !item.id) throw new Error("Invalid message ID");
      const value = event.type === "item.started" ? item.text ?? "" : item.text;
      if (typeof value !== "string") throw new Error("Invalid message text");

      // Each item carries its current text, which may replace a previous draft.
      messages.set(item.id, value);
      const snapshot = [...messages.values()].filter(Boolean).join("\n\n");
      if (snapshot !== text) {
        text = snapshot;
        await onText(text);
        checkAbort();
      }
    }
  } catch {
    checkAbort();
    // SDK errors and event payloads may contain private input or local paths.
    throw new Error("Codex text stream failed");
  }
  checkAbort();
  if (!complete) throw new Error("Codex turn ended before turn.completed");
  if (!text.trim()) throw new Error("Codex returned no text");
  return text;
}
