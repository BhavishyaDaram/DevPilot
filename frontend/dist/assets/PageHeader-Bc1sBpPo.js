import{c as x,j as e,t as d,g as h,L as o}from"./index-CWe_c-8B.js";import{C as u}from"./Card-DUBbXiKx.js";/**
 * @license lucide-react v0.469.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const f=x("ArrowDownRight",[["path",{d:"m7 7 10 10",key:"1fmybs"}],["path",{d:"M17 7v10H7",key:"6fjiku"}]]);/**
 * @license lucide-react v0.469.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const j=x("ArrowUpRight",[["path",{d:"M7 7h10v10",key:"1tivn9"}],["path",{d:"M7 17 17 7",key:"1vkiza"}]]);function w({title:n,description:i,actions:t,eyebrow:s}){return e.jsxs("header",{className:"mb-6 flex flex-wrap items-end justify-between gap-4",children:[e.jsxs("div",{className:"min-w-0",children:[s&&e.jsx("div",{className:"mb-1.5 text-xs font-medium text-accent",children:s}),e.jsx("h1",{className:"truncate text-2xl font-semibold tracking-tight",children:n}),i&&e.jsx("p",{className:"mt-1 max-w-2xl text-sm text-muted",children:i})]}),t&&e.jsx("div",{className:"flex flex-wrap items-center gap-2",children:t})]})}function b({label:n,value:i,icon:t,hint:s,to:l,loading:m,tone:a,trend:c}){const r=e.jsxs(u,{interactive:!!l,className:"h-full p-4",children:[e.jsxs("div",{className:"flex items-center justify-between",children:[e.jsx("p",{className:"text-xs font-medium text-muted",children:n}),t&&e.jsx("span",{className:d("flex h-7 w-7 items-center justify-center rounded-md bg-raised ring-1 ring-inset ring-line",a==="accent"&&"text-accent",a==="ok"&&"text-ok",a==="warn"&&"text-warn",a==="bad"&&"text-bad",!a&&"text-muted"),children:t})]}),m?e.jsx(h,{className:"mt-3 h-8 w-16"}):e.jsxs("p",{className:"mt-2 flex items-baseline gap-2 text-3xl font-semibold tabular-nums tracking-tight",children:[i,c&&(c==="up"?e.jsx(j,{className:"h-4 w-4 text-ok"}):e.jsx(f,{className:"h-4 w-4 text-bad"}))]}),s&&e.jsx("p",{className:"mt-1 text-xs text-subtle",children:s})]});return l?e.jsx(o,{to:l,className:"block rounded-xl focus-visible:outline-offset-4",children:r}):r}export{j as A,w as P,b as S};
