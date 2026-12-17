/** A tiny, dependency-free single-line syntax highlighter. Good enough for diffs and search snippets. */
export interface Token { t: string; c?: string }

const KW: Record<string, string> = {
  python: "False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield self",
  js: "async await break case catch class const continue default delete do else export extends false finally for from function if import in instanceof let new null of return static super switch this throw true try typeof undefined var void while yield interface type enum implements readonly public private protected as",
  java: "abstract boolean break byte case catch char class const continue default do double else enum extends final finally float for if implements import instanceof int interface long new null package private protected public return short static super switch this throw throws true false try void while var",
  sql: "select from where and or not insert into values update set delete create table index join left right inner outer on group by order limit as null is in",
  shell: "if then else elif fi for in do done while case esac function return export echo cd",
  json: "true false null",
};

export function langFromPath(path: string): string {
  const ext = path.split(".").pop()?.toLowerCase() ?? "";
  const map: Record<string, string> = { py: "python", js: "js", jsx: "js", ts: "js", tsx: "js", mjs: "js", cjs: "js", java: "java", json: "json", sql: "sql", sh: "shell", bash: "shell", yml: "shell", yaml: "shell", toml: "shell", md: "text", txt: "text" };
  return map[ext] ?? "text";
}

/** Accepts either a path-derived language or a backend `language` label (python, javascript, typescript, markdown...). */
export function normalizeLang(lang: string): string {
  const l = lang.toLowerCase();
  if (l === "javascript" || l === "typescript" || l === "tsx" || l === "jsx") return "js";
  if (l === "markdown") return "text";
  return KW[l] ? l : l === "js" ? "js" : "text";
}

const cache = new Map<string, RegExp>();
function matcher(lang: string): RegExp {
  const hit = cache.get(lang);
  if (hit) return hit;
  const kw = (KW[lang] ?? "").split(" ").filter(Boolean).join("|");
  const comment = lang === "python" || lang === "shell" ? "#.*" : lang === "sql" ? "--.*" : "\\/\\/.*|\\/\\*.*?\\*\\/";
  const parts = [
    `(?<com>${comment})`,
    "(?<str>\"(?:[^\"\\\\]|\\\\.)*\"?|'(?:[^'\\\\]|\\\\.)*'?|`(?:[^`\\\\]|\\\\.)*`?)",
    "(?<num>\\b\\d[\\d_]*(?:\\.\\d+)?\\b)",
    kw ? `(?<kw>\\b(?:${kw})\\b)` : "(?<kw>(?!))",
    "(?<fn>\\b[A-Za-z_]\\w*(?=\\())",
    "(?<ty>\\b[A-Z][A-Za-z0-9_]*\\b)",
  ];
  const re = new RegExp(parts.join("|"), lang === "sql" ? "gi" : "g");
  cache.set(lang, re);
  return re;
}

const CLS: Record<string, string> = { com: "tok-com", str: "tok-str", num: "tok-num", kw: "tok-kw", fn: "tok-fn", ty: "tok-ty" };

export function highlightLine(line: string, lang: string): Token[] {
  if (lang === "text" || line.length > 600) return [{ t: line }];
  const re = matcher(lang);
  re.lastIndex = 0;
  const out: Token[] = [];
  let last = 0;
  for (let m = re.exec(line); m; m = re.exec(line)) {
    if (m[0] === "") { re.lastIndex++; continue; }
    if (m.index > last) out.push({ t: line.slice(last, m.index) });
    const g = m.groups ?? {};
    const key = Object.keys(g).find((k) => g[k] !== undefined) ?? "";
    out.push({ t: m[0], c: CLS[key] });
    last = m.index + m[0].length;
  }
  if (last < line.length) out.push({ t: line.slice(last) });
  return out.length ? out : [{ t: line }];
}
