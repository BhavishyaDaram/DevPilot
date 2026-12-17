export interface DiffLine { kind: "add" | "del" | "ctx"; text: string; oldNo: number | null; newNo: number | null }
export interface Hunk { header: string; lines: DiffLine[] }
export interface FileDiff { path: string; status: "added" | "deleted" | "modified"; hunks: Hunk[]; additions: number; deletions: number }

/** Parse the output of `git diff` into per-file hunks with line numbers. */
export function parseUnifiedDiff(text: string): FileDiff[] {
  const files: FileDiff[] = [];
  let file: FileDiff | null = null;
  let hunk: Hunk | null = null;
  let oldNo = 0;
  let newNo = 0;
  for (const raw of text.split("\n")) {
    if (raw.startsWith("diff --git ")) {
      const m = /^diff --git a\/(.+) b\/(.+)$/.exec(raw);
      file = { path: m ? m[2] : raw.slice(11), status: "modified", hunks: [], additions: 0, deletions: 0 };
      files.push(file);
      hunk = null;
    } else if (!file) {
      continue;
    } else if (raw.startsWith("new file mode")) {
      file.status = "added";
    } else if (raw.startsWith("deleted file mode")) {
      file.status = "deleted";
    } else if (raw.startsWith("@@")) {
      const m = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(raw);
      oldNo = m ? parseInt(m[1], 10) : 0;
      newNo = m ? parseInt(m[2], 10) : 0;
      hunk = { header: raw, lines: [] };
      file.hunks.push(hunk);
    } else if (hunk && raw.startsWith("+") && !raw.startsWith("+++")) {
      hunk.lines.push({ kind: "add", text: raw.slice(1), oldNo: null, newNo: newNo++ });
      file.additions++;
    } else if (hunk && raw.startsWith("-") && !raw.startsWith("---")) {
      hunk.lines.push({ kind: "del", text: raw.slice(1), oldNo: oldNo++, newNo: null });
      file.deletions++;
    } else if (hunk && raw.startsWith(" ")) {
      hunk.lines.push({ kind: "ctx", text: raw.slice(1), oldNo: oldNo++, newNo: newNo++ });
    }
  }
  return files;
}
