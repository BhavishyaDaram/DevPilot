/** @type {import('tailwindcss').Config} */
const c = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: c("base"), surface: c("surface"), raised: c("raised"), overlay: c("overlay"),
        line: c("line"), "line-strong": c("line-strong"),
        fg: c("fg"), muted: c("muted"), subtle: c("subtle"),
        accent: { DEFAULT: c("accent"), soft: c("accent-soft"), fg: c("accent-fg") },
        ok: c("ok"), warn: c("warn"), bad: c("bad"), info: c("info"),
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
      },
      fontSize: { "2xs": ["0.6875rem", { lineHeight: "1rem" }] },
      borderRadius: { DEFAULT: "6px", md: "8px", lg: "10px", xl: "14px" },
      boxShadow: {
        card: "0 1px 0 0 rgb(var(--shadow-hi) / 0.04) inset, 0 1px 2px 0 rgb(0 0 0 / var(--shadow-a))",
        pop: "0 12px 32px -8px rgb(0 0 0 / var(--shadow-b)), 0 0 0 1px rgb(var(--line) / 1)",
        glow: "0 0 0 1px rgb(var(--accent) / 0.5), 0 8px 24px -8px rgb(var(--accent) / 0.45)",
      },
      keyframes: {
        "fade-up": { from: { opacity: "0", transform: "translateY(6px)" }, to: { opacity: "1", transform: "none" } },
        "fade-in": { from: { opacity: "0" }, to: { opacity: "1" } },
        "pop-in": { from: { opacity: "0", transform: "scale(0.97) translateY(4px)" }, to: { opacity: "1", transform: "none" } },
        "slide-in": { from: { opacity: "0", transform: "translateX(-8px)" }, to: { opacity: "1", transform: "none" } },
        shimmer: { "100%": { transform: "translateX(100%)" } },
        "pulse-ring": { "0%": { boxShadow: "0 0 0 0 rgb(var(--info) / 0.5)" }, "100%": { boxShadow: "0 0 0 8px rgb(var(--info) / 0)" } },
        drift: { "0%,100%": { transform: "translate3d(0,0,0)" }, "50%": { transform: "translate3d(24px,-18px,0)" } },
        flow: { to: { strokeDashoffset: "-24" } },
      },
      animation: {
        "fade-up": "fade-up .28s cubic-bezier(.2,.7,.2,1) both",
        "fade-in": "fade-in .18s ease-out both",
        "pop-in": "pop-in .16s cubic-bezier(.2,.7,.2,1) both",
        "slide-in": "slide-in .24s cubic-bezier(.2,.7,.2,1) both",
        "pulse-ring": "pulse-ring 1.6s ease-out infinite",
        drift: "drift 14s ease-in-out infinite",
        flow: "flow 1s linear infinite",
      },
    },
  },
  plugins: [],
};
