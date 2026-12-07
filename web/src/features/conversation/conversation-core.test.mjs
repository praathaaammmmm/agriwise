// Node built-in tests (node --test): conversation context and actions.
import assert from "node:assert/strict";
import { test } from "node:test";
import { actionFor, replyLanguageFor, sanitizeContext } from "./conversation-core.js";

test("context keeps only allowed, valid fields and never free text", () => {
  const c = sanitizeContext({ topics: ["soil_ph", "Free Text!", 3, "rainfall", "wind", "humidity"], days: 7, season: "rabi",
    reply_language: "hi", asked: "days", reasks: 1, turn: 2, question: "my secret question", note: "x" });
  assert.deepEqual(c, { topics: ["soil_ph", "rainfall", "wind"], days: 7, season: "rabi", reply_language: "hi", asked: "days", reasks: 1, turn: 2 });
  assert.ok(!JSON.stringify(c).includes("secret"));
});

test("invalid values are dropped", () => {
  assert.equal(sanitizeContext(null), null);
  assert.equal(sanitizeContext("x"), null);
  assert.equal(sanitizeContext([]), null);
  const c = sanitizeContext({ days: 99, season: "summer", reply_language: "fr", asked: "name", reasks: 5, turn: -1, topics: "soil_ph" });
  assert.deepEqual(c, { topics: [], days: null, season: null, reply_language: null, asked: null, reasks: 0, turn: 0 });
});

test("interrupt stops playback, listens and keeps context; end/cancel clear it", () => {
  assert.deepEqual(actionFor("interrupt"), { playback: "stop", next: "listen", context: "keep" });
  assert.equal(actionFor("stop").context, "keep");
  for (const e of ["end", "cancel", "leave"]) assert.equal(actionFor(e).context, "clear");
  assert.equal(actionFor("answer_follow_up").next, "listen");
  assert.equal(actionFor("answer_ok").next, "answered");
  assert.throws(() => actionFor("bogus"));
});

test("reply language: continuing keeps the conversation language; otherwise the choice", () => {
  const detect = () => "en";
  const ctx = sanitizeContext({ reply_language: "hi" });
  assert.equal(replyLanguageFor({ mode: "auto", detected: "English", text: "six", context: ctx, continuing: true, detect }), "hi");
  assert.equal(replyLanguageFor({ mode: "auto", detected: "English", text: "x", context: ctx, continuing: false, detect }), "en");
  assert.equal(replyLanguageFor({ mode: "hi", detected: "English", text: "x", context: null, continuing: true, detect }), "hi");
  assert.equal(replyLanguageFor({ mode: "auto", detected: null, text: "x", context: null, continuing: false, detect }), "en");
});
