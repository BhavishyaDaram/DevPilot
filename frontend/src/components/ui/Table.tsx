import type { HTMLAttributes, ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";
import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import { cn } from "../../lib/cn";

/** Scrolls horizontally inside its own box so the page never overflows on small screens. */
export const TableWrap = ({ className, ...rest }: HTMLAttributes<HTMLDivElement>) => <div className={cn("relative w-full overflow-x-auto", className)} {...rest} />;
export const Table = ({ className, ...rest }: HTMLAttributes<HTMLTableElement>) => <table className={cn("w-full min-w-max border-collapse text-sm", className)} {...rest} />;
export const Thead = ({ className, ...rest }: HTMLAttributes<HTMLTableSectionElement>) => <thead className={cn("border-b border-line text-left text-2xs font-semibold uppercase tracking-wider text-subtle", className)} {...rest} />;
export const Tr = ({ className, ...rest }: HTMLAttributes<HTMLTableRowElement>) => <tr className={cn("border-b border-line/70 transition-colors last:border-0 hover:bg-raised/60", className)} {...rest} />;
export const Th = ({ className, ...rest }: ThHTMLAttributes<HTMLTableCellElement>) => <th className={cn("whitespace-nowrap px-4 py-2.5 font-semibold", className)} {...rest} />;
export const Td = ({ className, ...rest }: TdHTMLAttributes<HTMLTableCellElement>) => <td className={cn("px-4 py-3 align-middle", className)} {...rest} />;

export type SortDir = "asc" | "desc";
export interface SortState<K extends string> { key: K; dir: SortDir }

/** Clickable column header with aria-sort. */
export function SortTh<K extends string>({ k, sort, onSort, children, className }: { k: K; sort: SortState<K>; onSort: (s: SortState<K>) => void; children: ReactNode; className?: string }) {
  const active = sort.key === k;
  const Icon = !active ? ChevronsUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
  return (
    <Th className={className} aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" onClick={() => onSort({ key: k, dir: active && sort.dir === "desc" ? "asc" : "desc" })} className={cn("-mx-1 inline-flex items-center gap-1 rounded px-1 uppercase tracking-wider transition-colors hover:text-fg", active && "text-fg")}>
        {children}<Icon className="h-3 w-3" aria-hidden />
      </button>
    </Th>
  );
}
