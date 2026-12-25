/**
 * Prove that every asset a page pulls actually exists and loads.
 *
 * A build once went live with the document fine and all 28 images missing: the page answered 200,
 * the words were right, and every <img> was a 404. The images were not in the HTML at all - a script
 * built them from data - so checking the document alone would have passed that build.
 *
 * This walks the entry page, every local script and stylesheet it loads, and every asset those
 * reference (including the paths a script hands to an <img>), and fails on any that does not answer.
 *
 *   node check-assets.mjs . index.html
 */
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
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
  ".avif": "image/avif",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
  ".ttf": "font/ttf",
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

const ASSET = /["'`(]((?:\.{0,2}\/)?[\w./-]+\.(?:jpg|jpeg|png|webp|avif|gif|svg|css|js|mjs|woff2?|ttf|ico|json))["'`)]/gi;
const failures = [];
const seen = new Set();

async function fetchPath(path) {
  const url = new URL(path, `${base}/`).toString();
  if (seen.has(url)) return null;
  seen.add(url);
  const res = await fetch(url, { redirect: "follow" });
  if (!res.ok) {
    failures.push(`${res.status} ${path}`);
    return null;
  }
  return res;
}

const entryPath = `/${entry}`;
const entryRes = await fetchPath(entryPath);
if (!entryRes) {
  failures.push(`entry page ${entry} did not load`);
} else {
  const entryHtml = await entryRes.text();
  const queue = [];
  for (const match of entryHtml.matchAll(/(?:src|href)\s*=\s*["']([^"'#]+)["']/gi)) queue.push(match[1]);
  for (const match of entryHtml.matchAll(ASSET)) queue.push(match[1]);

  const walked = new Set();
  for (let i = 0; i < queue.length && i < 4000; i += 1) {
    const ref = queue[i];
    if (/^https?:|^\/\/|^data:|^mailto:|^tel:|^#/.test(ref)) continue;
    if (walked.has(ref)) continue;
    walked.add(ref);
    const res = await fetchPath(ref);
    if (!res) continue;
    const type = res.headers.get("content-type") ?? "";
    if (/javascript|css|json/.test(type)) {
      const text = await res.text();
      for (const match of text.matchAll(ASSET)) queue.push(new URL(match[1], new URL(ref, `${base}/`)).pathname);
    }
  }
}

server.close();

if (failures.length) {
  console.error("asset check failed:");
  for (const failure of failures.slice(0, 40)) console.error(`  ${failure}`);
  if (failures.length > 40) console.error(`  ... and ${failures.length - 40} more`);
  process.exit(1);
}
console.log(`asset check ok: ${seen.size} assets answered`);
