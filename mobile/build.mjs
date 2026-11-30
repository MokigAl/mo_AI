import { mkdir, readFile, writeFile, copyFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");
const source = path.join(root, "static");
const output = path.join(here, "www");

const configuredApi = process.env.MOAI_API_BASE_URL || "https://my-ai-cloud-1.onrender.com";
let apiBase;
try {
  const parsed = new URL(configuredApi);
  if (parsed.protocol !== "https:" || parsed.username || parsed.password || parsed.pathname !== "/" || parsed.search || parsed.hash) {
    throw new Error("MOAI_API_BASE_URL must be an HTTPS origin without a path, query, or credentials.");
  }
  apiBase = parsed.origin;
} catch (error) {
  console.error("Invalid MOAI_API_BASE_URL:", error.message);
  process.exit(1);
}

await mkdir(output, { recursive: true });
await copyFile(path.join(source, "app.css"), path.join(output, "app.css"));
await copyFile(path.join(source, "app.js"), path.join(output, "app.js"));

let html = await readFile(path.join(source, "index.html"), "utf8");
html = html.replace(/href="\/static\/app\.css([^"]*)"/, 'href="./app.css$1"');
html = html.replace(/src="\/static\/app\.js([^"]*)"/, 'src="./app.js$1"');
html = html.replace(
  '<script src="./app.js',
  '<script>window.MOAI_API_BASE_URL = ' + JSON.stringify(apiBase) + ';</script>\n<script src="./app.js'
);

if (html.includes('/static/app.css') || html.includes('/static/app.js')) {
  throw new Error("Could not rewrite the web asset paths for the native bundle.");
}
await writeFile(path.join(output, "index.html"), html, "utf8");
console.log(`Built moAI mobile web bundle → ${path.relative(root, output)} (API: ${apiBase})`);
