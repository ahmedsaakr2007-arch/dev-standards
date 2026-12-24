import { createServer } from "node:http";
import { readFile, stat } from "node:fs/promises";
import { extname, join, normalize, resolve } from "node:path";

const root = resolve(process.argv[2] ?? ".");
const entry = process.argv[3] ?? "index.html";

const types = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".gif": "image/gif",
  ".webp": "image/webp",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
};

const server = createServer(async (req, res) => {
  const url = decodeURIComponent((req.url ?? "/").split("?")[0]);
  const target = normalize(join(root, url.endsWith("/") ? `${url}index.html` : url));
  if (!target.startsWith(root)) {
    res.writeHead(403).end();
    return;
  }
  try {
    const body = await readFile(target);
    res.writeHead(200, { "content-type": types[extname(target)] ?? "application/octet-stream" });
    res.end(body);
  } catch {
    res.writeHead(404).end("not found");
  }
});

const port = await new Promise((done) => {
  server.listen(0, "127.0.0.1", () => done(server.address().port));
});
const base = `http://127.0.0.1:${port}`;

const failures = [];
const seen = new Set();

const check = async (path) => {
  const url = path.startsWith("http") ? path : new URL(path, `${base}/`).toString();
  if (seen.has(url)) return null;
  seen.add(url);
  const res = await fetch(url, { redirect: "follow" });
  if (!res.ok) failures.push(`${res.status} ${url}`);
  return res.ok ? res.text() : null;
};

/* only a real href/src counts: data-src, data-href and the like are flags,
   not URLs. A bare number ("1") is a flag value too, not a path. */
const refs = (html) =>
  [...html.matchAll(/(?<![\w-])(?:href|src)\s*=\s*["']([^"'#]+)["']/g)]
    .map((m) => m[1].trim())
    .filter(
      (p) =>
        p &&
        !/^\d+$/.test(p) &&
        !p.startsWith("data:") &&
        !p.startsWith("mailto:") &&
        !p.startsWith("tel:") &&
        !p.includes("${") &&
        !p.includes("{{"),
    );

const entryHtml = await check(`/${entry}`);
if (!entryHtml) {
  failures.push(`entry page ${entry} did not load`);
} else {
  if (!/<title>[^<]+<\/title>/i.test(entryHtml)) failures.push(`${entry} has no <title>`);
  for (const ref of refs(entryHtml)) {
    if (/^https?:/.test(ref)) continue;
    await check(ref);
  }
  /* Only this checkout's own pages. A link to another host is someone else's page, and its
     relative links belong to that host: fetching it here and then resolving its refs against
     this local server reports pages that exist as missing. Skipping it is not dead code. */
  const linked = [...entryHtml.matchAll(/href\s*=\s*["']([^"'#]+\.html)["']/g)]
    .map((m) => m[1])
    .filter((p) => !/^https?:/i.test(p));
  for (const page of linked) {
    const html = await check(page);
    if (html) {
      for (const ref of refs(html)) {
        if (/^https?:/.test(ref)) continue;
        await check(new URL(ref, `${base}/${page}`).pathname);
      }
    }
  }
}

await stat(root);
server.close();

if (failures.length) {
  console.error("smoke failed:");
  for (const f of failures) console.error(`  ${f}`);
  process.exit(1);
}
console.log(`smoke ok: ${seen.size} local URLs answered`);
