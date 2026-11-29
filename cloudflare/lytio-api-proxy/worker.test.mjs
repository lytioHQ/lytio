import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { Buffer } from "node:buffer";

const source = readFileSync(new URL("./worker.js", import.meta.url), "utf8");
const moduleUrl = `data:text/javascript;base64,${Buffer.from(source).toString("base64")}`;
const { default: worker } = await import(moduleUrl);

const SECRET = `test-${"a".repeat(64)}`;
const RAILWAY_ORIGIN = "https://lytio-production.up.railway.app";

async function withMockedFetch(handler, callback) {
  const calls = [];
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (request) => {
    calls.push(request);
    return handler(request);
  };
  try {
    return await callback(calls);
  } finally {
    globalThis.fetch = originalFetch;
  }
}

test("forwards business paths to the fixed Railway origin and overwrites origin auth", async () => {
  await withMockedFetch(
    () => new Response("upstream", { status: 201, headers: { "x-upstream": "yes" } }),
    async (calls) => {
      const request = new Request("https://api.lytio.co/api/projects/42?run=7&flag=1", {
        headers: {
          host: "api.lytio.co",
          "x-lytio-origin-auth": "forged-client-value",
          "x-business-header": "keep-me",
        },
      });
      const response = await worker.fetch(request, { ORIGIN_AUTH_SECRET: SECRET });

      assert.equal(calls.length, 1);
      assert.equal(calls[0].url, `${RAILWAY_ORIGIN}/api/projects/42?run=7&flag=1`);
      assert.equal(calls[0].method, "GET");
      assert.equal(calls[0].headers.get("x-lytio-origin-auth"), SECRET);
      assert.notEqual(calls[0].headers.get("x-lytio-origin-auth"), "forged-client-value");
      assert.notEqual(calls[0].headers.get("host"), "api.lytio.co");
      assert.equal(calls[0].headers.get("x-business-header"), "keep-me");
      assert.equal(response.status, 201);
      assert.equal(response.headers.get("x-upstream"), "yes");
      assert.equal(await response.text(), "upstream");
    },
  );
});

test("preserves HEAD without a request body", async () => {
  await withMockedFetch(
    () => new Response(null, { status: 204 }),
    async (calls) => {
      const request = new Request("https://api.lytio.co/api/config/ai-policy", {
        method: "HEAD",
        headers: { host: "api.lytio.co" },
      });
      const response = await worker.fetch(request, { ORIGIN_AUTH_SECRET: SECRET });
      const upstream = await response.text();

      assert.equal(calls[0].method, "HEAD");
      assert.equal(calls[0].url, `${RAILWAY_ORIGIN}/api/config/ai-policy`);
      assert.equal(calls[0].body, null);
      assert.equal(response.status, 204);
      assert.equal(upstream, "");
    },
  );
});

test("preserves POST bodies and does not consume them twice", async () => {
  await withMockedFetch(
    () => new Response("created", { status: 201 }),
    async (calls) => {
      const request = new Request("https://api.lytio.co/api/upload", {
        method: "POST",
        body: "binary-body",
        headers: {
          host: "api.lytio.co",
          "content-type": "text/plain",
        },
      });
      const response = await worker.fetch(request, { ORIGIN_AUTH_SECRET: SECRET });
      const upstreamBody = await calls[0].text();

      assert.equal(calls[0].method, "POST");
      assert.equal(calls[0].url, `${RAILWAY_ORIGIN}/api/upload`);
      assert.equal(upstreamBody, "binary-body");
      assert.equal(response.status, 201);
      assert.equal(await response.text(), "created");
    },
  );
});

test("forwards CORS preflight without changing its method", async () => {
  await withMockedFetch(
    () => new Response(null, { status: 204, headers: { "access-control-allow-origin": "https://www.lytio.co" } }),
    async (calls) => {
      const request = new Request("https://api.lytio.co/api/auth/login", {
        method: "OPTIONS",
        headers: {
          host: "api.lytio.co",
          origin: "https://www.lytio.co",
          "access-control-request-method": "POST",
        },
      });
      const response = await worker.fetch(request, { ORIGIN_AUTH_SECRET: SECRET });

      assert.equal(calls[0].method, "OPTIONS");
      assert.equal(calls[0].url, `${RAILWAY_ORIGIN}/api/auth/login`);
      assert.equal(response.status, 204);
      assert.equal(response.headers.get("access-control-allow-origin"), "https://www.lytio.co");
      assert.equal(await response.text(), "");
    },
  );
});

test("fails closed without a secret", async () => {
  let upstreamCalls = 0;
  await withMockedFetch(
    () => {
      upstreamCalls += 1;
      return new Response("unexpected", { status: 200 });
    },
    async () => {
      const request = new Request("https://api.lytio.co/health");
      const response = await worker.fetch(request, {});
      const body = await response.text();

      assert.equal(response.status, 503);
      assert.equal(body, '{"detail":"Origin proxy unavailable"}');
      assert.equal(upstreamCalls, 0);
    },
  );
});

test("fails closed when the configured secret is too short", async () => {
  let upstreamCalls = 0;
  await withMockedFetch(
    () => {
      upstreamCalls += 1;
      return new Response("unexpected", { status: 200 });
    },
    async () => {
      const request = new Request("https://api.lytio.co/health");
      const response = await worker.fetch(request, { ORIGIN_AUTH_SECRET: "short" });

      assert.equal(response.status, 503);
      assert.equal(upstreamCalls, 0);
    },
  );
});
