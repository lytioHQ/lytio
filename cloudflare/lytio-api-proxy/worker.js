/**
 * Lytio API proxy origin-auth material.
 *
 * Set ORIGIN_AUTH_SECRET in the Cloudflare Worker environment. The header is
 * overwritten with Set, so a client-supplied header cannot pass through.
 */

const ORIGIN_AUTH_HEADER = "x-lytio-origin-auth";
const RAILWAY_ORIGIN = new URL("https://lytio-production.up.railway.app");

export default {
  async fetch(request, env) {
    const secret = env.ORIGIN_AUTH_SECRET;
    if (typeof secret !== "string" || secret.length < 43) {
      return new Response(JSON.stringify({ detail: "Origin proxy unavailable" }), {
        status: 503,
        headers: { "content-type": "application/json" },
      });
    }

    const headers = new Headers(request.headers);
    headers.delete("host");
    headers.set(ORIGIN_AUTH_HEADER, secret);

    const target = new URL(request.url);
    target.protocol = RAILWAY_ORIGIN.protocol;
    target.hostname = RAILWAY_ORIGIN.hostname;
    target.port = RAILWAY_ORIGIN.port;
    target.hash = "";

    const body = ["GET", "HEAD"].includes(request.method)
      ? undefined
      : await request.arrayBuffer();

    return fetch(
      new Request(target, {
        method: request.method,
        headers,
        body,
        redirect: "manual",
      }),
    );
  },
};
