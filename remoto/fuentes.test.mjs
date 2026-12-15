import assert from "node:assert/strict";
import test from "node:test";
import { bounded } from "./fuentes.mjs";

const block = 64 * 1024;
const encoder = new TextEncoder();

test("una cartelera respeta el límite en bytes aunque el corte parta una letra o un emoji", async () => {
  for (const text of [
    "",
    "Béjar",
    "a".repeat(block),
    "a".repeat(block - 1) + "ñ🎦",
    "b".repeat(block - 2) + "🎦 Cádiz",
  ]) {
    const bytes = encoder.encode(text);
    const stream = new Response(bytes).body;
    assert.equal(await bounded(stream, Math.max(block, bytes.byteLength)), text);
    assert.equal(stream.locked, false);
    if (bytes.byteLength > block) {
      const tooLong = new Response(bytes).body;
      await assert.rejects(bounded(tooLong, bytes.byteLength - 1), RangeError);
      assert.equal(tooLong.locked, false);
    }
  }
});

test("un origen que sigue enviando datos se cancela tras el primer byte de más", async () => {
  const views = [];
  let cancelled = 0;
  const stream = new ReadableStream({
    type: "bytes",
    pull(controller) {
      const request = controller.byobRequest;
      views.push(request.view.byteLength);
      request.view.fill(65);
      request.respond(request.view.byteLength);
    },
    cancel() {
      cancelled++;
    },
  });
  await assert.rejects(bounded(stream, block * 2), RangeError);
  assert.deepEqual(views, [block, block, 1]);
  assert.equal(cancelled, 1);
  assert.equal(stream.locked, false);
});

test("no se publican textos dañados, aunque el último carácter esté incompleto", async () => {
  for (const bytes of [
    [0x61, 0xf0, 0x9f],
    [0xff, 0x61],
  ]) {
    for (const max of [16384, block]) {
      const stream = new Response(Uint8Array.from(bytes)).body;
      await assert.rejects(bounded(stream, max), TypeError);
      assert.equal(stream.locked, false);
    }
  }
});

test("los flujos sin BYOB y los mensajes pequeños conservan el lector habitual", async () => {
  assert.equal(await bounded(null, 10), "");
  for (const max of [3, block]) {
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(Uint8Array.of(0x43, 0xc3));
        controller.enqueue(Uint8Array.of(0xb3));
        controller.close();
      },
    });
    assert.equal(await bounded(stream, max), "Có");
    assert.equal(stream.locked, false);
  }
  const stream = new Response("Fuera de límite").body;
  await assert.rejects(bounded(stream, 3), RangeError);
  assert.equal(stream.locked, false);
});

test("un fallo de red conserva la causa y libera el lector", async () => {
  const error = new Error("Conexión interrumpida");
  const stream = new ReadableStream({
    type: "bytes",
    pull(controller) {
      controller.error(error);
    },
  });
  await assert.rejects(bounded(stream, block), (cause) => cause === error);
  assert.equal(stream.locked, false);
});
