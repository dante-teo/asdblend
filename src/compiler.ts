import { createHash } from "node:crypto";
import { native, pythonCheck } from "./native.js";
import { readFileSync, realpathSync, statSync } from "node:fs";
import {
  basename,
  dirname,
  isAbsolute,
  relative,
  resolve,
  sep,
} from "node:path";
type Token = {
  v: string;
  line: number;
  col: number;
  raw?: [string, boolean][];
};
type Statement = { head: Token[]; body?: Statement[] };
function fail(t: Token, msg: string): never {
  throw Error(t.line + ":" + t.col + ": " + msg);
}
export function lex(source: string) {
  let s = source.replace(/\r\n?/g, "\n"),
    line = 1,
    col = 1;
  const tokens: Token[] = [];
  while (s) {
    const m =
      /^(?:[ \t]+|\/\/[^\n]*|\n|py\b[ \t]*\{|[A-Za-z_]\w*|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\w*|#\w*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|==|!=|<=|>=|\*\*|[-+*\/%=<>.,:(){}@\[\]])/.exec(
        s,
      );
    if (!m) throw Error(line + ":" + col + ": unexpected " + s[0]);
    let part = m[0],
      t: Token = { v: part, line, col };
    if (part.startsWith("py") && part.endsWith("{")) {
      try {
        const rest = s.slice(part.length),
          [n, raw] = native(rest);
        part += Array.from(rest).slice(0, n).join("");
        t.raw = raw;
        t.v = "py";
      } catch (e) {
        fail(t, String(e));
      }
    }
    if (!/^(?:[ \t]|\/\/)/.test(part)) tokens.push(t);
    const lines = part.split("\n");
    line += lines.length - 1;
    col = lines.length === 1 ? col + part.length : lines.at(-1)!.length + 1;
    s = s.slice(part.length);
  }
  return tokens;
}
export function parse(ts: Token[]) {
  let i = 0;
  function block(open?: Token): Statement[] {
    const nodes: Statement[] = [];
    while (i < ts.length) {
      const t = ts[i++];
      if (t.v === "\n") continue;
      if (t.v === "}") {
        if (!open) fail(t, "unexpected }");
        return nodes;
      }
      const node: Statement = { head: [t] };
      nodes.push(node);
      if (t.raw) continue;
      if (t.v === "{") fail(t, "missing block target");
      let depth = Number(["(", "["].includes(t.v));
      while (i < ts.length) {
        const x = ts[i];
        if (x.raw) fail(x, "py blocks must be standalone statements");
        if (x.v === "}" || (!depth && x.v === "\n")) break;
        i++;
        if (x.v === "{") {
          node.body = block(x);
          break;
        }
        if (["(", "["].includes(x.v)) depth++;
        if ([")", "]"].includes(x.v)) depth--;
        if (x.v !== "\n") node.head.push(x);
      }
    }
    if (open) fail(open, "missing }");
    return nodes;
  }
  return block();
}
const id = /^[a-zA-Z_]\w*$/;
// These tokens cannot be the callee of a parenthesized selector target.
const boundaries = new Set(
  "return if elif while for in is not and or else yield await".split(" "),
);
function expr(ts: Token[]): string {
  const parts: string[] = [];
  const delimiters: string[] = [];
  for (let i = 0; i < ts.length; i++) {
    const t = ts[i];
    let v = t.v;
    if (v === "(" || v === "[") delimiters.push(v);
    if (v === ")" || v === "]") delimiters.pop();
    if (
      v === ":" &&
      (delimiters.at(-1) !== "(" || !id.test(ts[i - 1]?.v ?? ""))
    )
      fail(t, "use name:value inside calls");
    if (v === "=" && delimiters.length) fail(t, "use name:value for keywords");
    if (v === "@") {
      const name = ts[++i];
      if (!name || !id.test(name.v)) fail(t, "expected region");
      let region = name.v;
      while (ts[i + 1]?.v === "." && id.test(ts[i + 2]?.v ?? "")) {
        region += "." + ts[i + 2].v;
        i += 2;
      }
      let key = JSON.stringify(region);
      if (region === "group" && ts[i + 1]?.v === "(") {
        let end = i + 2,
          depth = 1;
        for (; end < ts.length; end++) {
          if (ts[end].v === "(") depth++;
          if (ts[end].v === ")" && !--depth) break;
        }
        if (depth) fail(t, "missing )");
        key = expr(ts.slice(i + 2, end));
        i = end;
      }
      let start = parts.length - 1,
        depth = 0;
      for (; start >= 0; start--) {
        const p = parts[start];
        if ([")", "]"].includes(p)) depth++;
        else if (depth) {
          if (["(", "["].includes(p)) depth--;
        } else if (boundaries.has(p) || (p !== "." && !id.test(p))) {
          break;
        } else if (start > 0 && parts[start - 1] !== "." && p !== ".") {
          start--;
          break;
        }
      }
      const obj = join(parts.splice(start + 1));
      if (!obj) fail(t, "missing selector target");
      v = "select(" + obj + ", " + key + ")";
    } else if (v.startsWith("#")) {
      if (!/^#[0-9a-f]{6}$/i.test(v)) fail(t, "expected #RRGGBB");
      v = 'rgb("' + v + '")';
    } else if (/^(?:\d|\.\d)/.test(v)) {
      const m = /^((?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(\w+)?$/.exec(v)!;
      if (m[2]) {
        if (!["mm", "m", "cm", "um", "rad", "deg"].includes(m[2]))
          fail(t, "unknown unit " + m[2]);
        v = "unit(" + m[1] + ', "' + m[2] + '")';
      }
    } else if (v === ":") v = "=";
    parts.push(v);
  }
  return join(parts);
}
function join(p: string[]) {
  return p
    .map(
      (v, i) =>
        (i &&
        ![".", ",", ")", "]", "(", "["].includes(v) &&
        ![".", "(", "["].includes(p[i - 1])
          ? " "
          : "") + v,
    )
    .join("");
}
// Show only the public surface of a library. Preserve DSL units and defaults.
export function signatures(source: string) {
  return parse(lex(source)).flatMap(({ head, body }) => {
    const [keyword, name, ...args] = head;
    if (!body || keyword.v !== "fn" || !name || name.v.startsWith("_"))
      return [];
    let signature = name.v;
    for (const [i, { v }] of args.entries()) {
      // Separate adjacent words without expanding the DSL defaults.
      if (i && /^\w/.test(v) && /\w$/.test(args[i - 1].v)) signature += " ";
      signature += v;
    }
    return [{ name: name.v, signature, line: keyword.line }];
  });
}

// A component declares inputs by name. The runtime owns the corresponding
// Blender IDs, while the compiler only orders functions and fingerprints code.
function component(node: Statement) {
  return (
    node.body &&
    node.head[0].v === "component" &&
    id.test(node.head[1]?.v ?? "")
  );
}
function componentOrder(nodes: Statement[]) {
  const definitions = new Map<string, { node: Statement; deps: string[] }>();
  for (const node of nodes) {
    const [t, name, ...rest] = node.head;
    if (!component(node)) fail(t, "place shared code before component blocks");
    if (definitions.has(name.v)) fail(name, "duplicate component " + name.v);
    if (!node.body!.length) fail(t, "empty component");
    const args = rest.slice(1, -1);
    if (
      rest.length &&
      (rest[0].v !== "(" ||
        rest.at(-1)?.v !== ")" ||
        (args.length && args.length % 2 === 0) ||
        args.some((x, i) => (i % 2 ? x.v !== "," : !id.test(x.v))))
    )
      fail(t, "expected component name or component name(input,...)");
    const deps = args.filter((_, i) => i % 2 === 0).map((x) => x.v);
    if (new Set(deps).size !== deps.length)
      fail(t, "duplicate component input");
    definitions.set(name.v, { node, deps });
  }
  const ordered = new Set<string>(),
    pending = new Set<string>();
  function visit(name: string, from: Token) {
    if (ordered.has(name)) return;
    const entry = definitions.get(name);
    if (!entry) fail(from, "unknown component " + name);
    if (pending.has(name)) fail(from, "component cycle at " + name);
    pending.add(name);
    for (const input of entry.deps) visit(input, entry.node.head[0]);
    pending.delete(name);
    ordered.add(name);
  }
  for (const [name, entry] of definitions) visit(name, entry.node.head[0]);
  return [...ordered].map((name) => ({ name, ...definitions.get(name)! }));
}

type ModuleRef = { key: string; imports: Set<string> };
type ModuleSource = { name: string; code: string; map: number[] };
export type Dependencies = Record<string, string | null>;

// Watch must fingerprint exactly the files the compiler would accept.
export function moduleSnapshot(path: string) {
  try {
    if (realpathSync(path) !== path || !statSync(path).isFile()) return null;
    const bytes = readFileSync(path);
    return { bytes, digest: createHash("sha256").update(bytes).digest("hex") };
  } catch (error) {
    if (
      ["ENOENT", "ENOTDIR", "ELOOP"].includes(
        (error as NodeJS.ErrnoException).code ?? "",
      )
    )
      return null;
    throw error;
  }
}

export function compile(
  source: string,
  library = true,
  preload = false,
  file?: string,
  dependencies: Dependencies = {},
) {
  // A null key marks a module on the current traversal stack. Completed
  // modules share one embedded copy even through diamond dependencies.
  const keys = new Map<string, ModuleRef | null>();
  const modules: Record<string, ModuleSource> = {};
  const project = { library, preload, modules, use };
  let entry: string | undefined;
  function use(from: string, token: Token, path: string): ModuleRef {
    if (!library) fail(token, "use requires the runtime");
    if (!file) fail(token, "use requires an entry file");
    entry ??=
      file === "-"
        ? resolve(realpathSync("."), "stdin.asdb")
        : realpathSync(file);
    const root = dirname(entry);
    const target = resolve(root, dirname(from), path);
    const name = relative(root, target);
    if (
      isAbsolute(path) ||
      name.split(sep)[0] === ".." ||
      !name.endsWith(".asdb")
    )
      fail(token, "expected a relative .asdb file inside the entry directory");
    const cached = keys.get(name);
    if (name === basename(entry) || cached === null)
      fail(token, "module cycle at " + name);
    if (cached) return cached;
    keys.set(name, null);
    try {
      const snapshot = moduleSnapshot(target);
      dependencies[target] = snapshot?.digest ?? null;
      if (!snapshot)
        throw Error("expected an existing regular .asdb file without symlinks");
      const imports = new Set([name]);
      const { code, map } = generate(
        snapshot.bytes.toString("utf8"),
        project,
        name,
        imports,
      );
      // The compiled body already contains the keys of its dependencies.
      const key = createHash("sha256")
        .update(JSON.stringify([name, code]))
        .digest("hex");
      modules[key] = { name, code, map };
      const ref = { key, imports };
      keys.set(name, ref);
      return ref;
    } catch (error) {
      fail(
        token,
        name + ":" + (error instanceof Error ? error.message : error),
      );
    }
  }

  return { ...generate(source, project), dependencies };
}

type Project = {
  library: boolean;
  preload: boolean;
  modules: Record<string, ModuleSource>;
  use: (from: string, token: Token, path: string) => ModuleRef;
};

function generate(
  source: string,
  { library, preload, modules, use }: Project,
  moduleName?: string,
  imports = new Set<string>(),
) {
  const tree = parse(lex(source)),
    lines: string[] = [],
    map: number[] = [];
  function emit(s: string, l: number) {
    lines.push(s);
    map.push(l);
  }
  function walk(nodes: Statement[], pad = "", fn = false) {
    for (const node of nodes) {
      const { head: h, body } = node;
      const t = h[0],
        k = t.v;
      if (k === "use" && /^['"]/.test(h[1]?.v ?? "")) {
        const path = h[1].v.slice(1, -1);
        if (
          body ||
          h.length !== 4 ||
          h[2].v !== "as" ||
          !id.test(h[3].v) ||
          path.includes("\\")
        )
          fail(t, 'expected use "file.asdb" as name');
        const ref = use(moduleName ?? ".", t, path);
        for (const name of ref.imports) imports.add(name);
        emit(pad + h[3].v + ' = __asdb_use("' + ref.key + '")', t.line);
        continue;
      }
      if (component(node)) fail(t, "components must be top-level");
      if (t.raw) {
        t.raw.forEach(([s, keep], i) =>
          emit(keep || !s ? s : pad + s, t.line + i),
        );
        continue;
      }
      if (
        [
          "import",
          "from",
          "def",
          "class",
          "try",
          "with",
          "global",
          "nonlocal",
          "raise",
          "assert",
          "del",
          "async",
        ].includes(k)
      )
        fail(t, "use a py block for Python statements");
      if (["fn", "for", "if", "else", "elif", "while"].includes(k)) {
        if (!body) fail(t, "expected block");
        emit(
          pad +
            (k === "fn" ? "def" : k) +
            (h.length > 1 ? " " + expr(h.slice(1)) : "") +
            ":",
          t.line,
        );
        walk(body, pad + "    ", fn || k === "fn");
        continue;
      }
      if (k === "return" && !fn) fail(t, "return outside function");
      if (!body) {
        emit(pad + expr(h), t.line);
        continue;
      }
      const keys = new Set<string>();
      const props = body.map((p) => {
        const [key, c, ...rest] = p.head;
        if (
          !id.test(key.v) ||
          c?.v !== ":" ||
          !rest.length ||
          p.body ||
          (p.head.filter((x) => x.v === ":").length > 1 &&
            !rest.some((x) => x.v === "("))
        )
          fail(key, "expected property: value, one per line");
        if (keys.has(key.v)) fail(key, "duplicate " + key.v);
        keys.add(key.v);
        return { key, value: expr(rest) };
      });
      if (
        h.some((x) => x.v === "=") ||
        (k === "render" && h.length === 1) ||
        h.at(-1)?.v === ")"
      ) {
        let prefix = expr(h);
        if (prefix.endsWith(")"))
          prefix = prefix.slice(0, -1) + (prefix.endsWith("()") ? "" : ", ");
        else prefix += "(";
        emit(
          pad +
            prefix +
            props.map(({ key, value }) => key.v + "=" + value).join(", ") +
            ")",
          t.line,
        );
      } else {
        if (!props.length) fail(t, "empty property block");
        for (const { key, value } of props)
          emit(pad + expr(h) + "." + key.v + " = " + value, key.line);
      }
    }
  }
  const usesRuntime = library && tree.some((n) => !n.head[0].raw);
  const index = tree.findIndex(component);
  const components = index < 0 ? [] : componentOrder(tree.splice(index));
  if (components.length && moduleName)
    fail(components[0].node.head[0], "declare components in the entry file");
  if (components.length && !library)
    fail(components[0].node.head[0], "components require the runtime");
  // Keep module docstrings and future imports before helper definitions.
  if (
    usesRuntime &&
    tree[0]?.head[0].raw?.some(([s]) =>
      s.trim().startsWith("from __future__ import"),
    )
  )
    walk(tree.splice(0, 1));
  if (usesRuntime && !preload && !moduleName) {
    const runtime = readFileSync(
      new URL("../runtime.py", import.meta.url),
      "utf8",
    );
    for (const l of runtime.split("\n")) emit(l, 0);
  }
  const startOfUserCode = lines.length;
  walk(tree);
  if (components.length) {
    const prelude = lines.filter((_, i) => map[i]).join("\n");
    const entries = [];
    const preludeImports = imports;
    const users = new Map<string, string[]>();
    for (const { name, node, deps } of components) {
      const start = lines.length;
      const fn = "__asdb_build_" + name;
      emit("def " + fn + "():", node.head[0].line);
      imports = new Set(preludeImports);
      walk(node.body!, "    ");
      for (const path of imports) {
        if (!users.has(path)) users.set(path, []);
        users.get(path)!.push(name);
      }
      const digest = createHash("sha256")
        .update(JSON.stringify([prelude, deps, lines.slice(start)]))
        .digest("hex");
      entries.push(`("${name}",${JSON.stringify(deps)},"${digest}",${fn})`);
    }
    const shared = [...users.values()].filter((group) => group.length > 1);
    emit(
      "__asdb_result__ = _rebuild([" +
        entries.join(",") +
        '], globals().get("__asdb_options__", {})' +
        (shared.length ? ", " + JSON.stringify(shared) : "") +
        ")",
      components[0].node.head[0].line,
    );
  }
  if (!moduleName && Object.keys(modules).length) {
    const table = JSON.stringify(modules);
    lines.splice(
      startOfUserCode,
      0,
      "__asdb_use = _module_loader(" + table + ")",
    );
    map.splice(startOfUserCode, 0, 0);
  }
  const code = lines.join("\n") + "\n";
  const r = pythonCheck(
    `import sys
try: compile(sys.stdin.read(),'<generated>','exec')
except SyntaxError as e: print(e.lineno,e.offset,e.msg);sys.exit(1)`,
    code,
  );
  if (r.status !== 0) {
    const [n, c, ...msg] = r.stdout?.trim().split(" ") || [];
    throw Error(
      (map[+n - 1] || "generated " + n) +
        ":" +
        c +
        ": " +
        (msg.join(" ") || r.error || r.stderr),
    );
  }
  return {
    code,
    map,
    usesRuntime,
    components: components.map((c) => c.name),
  };
}
