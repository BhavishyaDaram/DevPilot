import{c as o,j as a,t}from"./index-CWe_c-8B.js";/**
 * @license lucide-react v0.469.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const l=o("ArrowDown",[["path",{d:"M12 5v14",key:"s699le"}],["path",{d:"m19 12-7 7-7-7",key:"1idqje"}]]);/**
 * @license lucide-react v0.469.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const p=o("ArrowUp",[["path",{d:"m5 12 7-7 7 7",key:"hav0vg"}],["path",{d:"M12 19V5",key:"x0mq9r"}]]);/**
 * @license lucide-react v0.469.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const x=o("ChevronsUpDown",[["path",{d:"m7 15 5 5 5-5",key:"1hf1tw"}],["path",{d:"m7 9 5-5 5 5",key:"sgt6xg"}]]),b=({className:s,...e})=>a.jsx("div",{className:t("relative w-full overflow-x-auto",s),...e}),w=({className:s,...e})=>a.jsx("table",{className:t("w-full min-w-max border-collapse text-sm",s),...e}),u=({className:s,...e})=>a.jsx("thead",{className:t("border-b border-line text-left text-2xs font-semibold uppercase tracking-wider text-subtle",s),...e}),f=({className:s,...e})=>a.jsx("tr",{className:t("border-b border-line/70 transition-colors last:border-0 hover:bg-raised/60",s),...e}),m=({className:s,...e})=>a.jsx("th",{className:t("whitespace-nowrap px-4 py-2.5 font-semibold",s),...e}),g=({className:s,...e})=>a.jsx("td",{className:t("px-4 py-3 align-middle",s),...e});function j({k:s,sort:e,onSort:n,children:c,className:d}){const r=e.key===s,i=r?e.dir==="asc"?p:l:x;return a.jsx(m,{className:d,"aria-sort":r?e.dir==="asc"?"ascending":"descending":"none",children:a.jsxs("button",{type:"button",onClick:()=>n({key:s,dir:r&&e.dir==="desc"?"asc":"desc"}),className:t("-mx-1 inline-flex items-center gap-1 rounded px-1 uppercase tracking-wider transition-colors hover:text-fg",r&&"text-fg"),children:[c,a.jsx(i,{className:"h-3 w-3","aria-hidden":!0})]})})}export{j as S,b as T,w as a,u as b,m as c,f as d,g as e};
