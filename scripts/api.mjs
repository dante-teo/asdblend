import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";

const path = "docs/api.md";
const previous = readFileSync(path, "utf8");
const entries = JSON.parse(execFileSync("dist/cli.js", ["api", "--json"]));
const start = previous.indexOf("## unit(");
const end = previous.indexOf("## Render destinations");
if (start < 0 || end <= start || !entries.length)
  throw Error("Missing API sections");
const sections = entries.map(({ signature, details, example }) =>
  ["## " + signature, "", details, "", "```text", example, "```", "", ""].join(
    "\n",
  ),
);
writeFileSync(
  path,
  previous.slice(0, start) + sections.join("") + previous.slice(end),
);
