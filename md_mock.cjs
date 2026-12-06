// Мок-документ: собирает markdown вместо docx.
const fs = require("fs");

const formulas = [
  [/^ν = z/, "\\nu = z - H x^{-}, \\qquad S = H P^{-} H^{T} + R,", "1"],
  [
    /^σ²\(τ\) = 1/,
    "\\sigma^2(\\tau) = \\frac{1}{2m^2 (N - 2m + 1)} \\sum \\left[ S(i+2m) - 2S(i+m) + S(i) \\right]^2, \\quad \\tau = m\\tau_0,",
    "2",
  ],
  [/^NIS ≤ χ²/, "\\mathrm{NIS} \\le \\chi^2(m,\\,1-\\alpha).", "3"],
  [
    /^R\(k\) =/,
    "R(k) = (1-\\beta)R(k-1) + \\beta\\,\\mathrm{clip}\\!\\left(\\nu^2 - H P^{-} H^{T}\\right),",
    "4",
  ],
  [/^NEES = e/, "\\mathrm{NEES} = e^{T} P^{-1} e", "5"],
];

function createDoc() {
  const blocks = [];
  let started = false;
  let code = [];
  let lang = "text";
  let src = [];

  const flushCode = () => {
    if (!code.length) return;
    blocks.push("```" + lang + "\n" + code.join("\n") + "\n```");
    code = [];
  };
  const flushSrc = () => {
    if (!src.length) return;
    blocks.push(src.join("\n"));
    src = [];
  };
  const push = (s) => {
    flushCode();
    flushSrc();
    blocks.push(s);
  };

  const api = {
    heading(text, level = 1) {
      if (!started) return api;
      push((level === 1 ? "# " : "## ") + text);
      return api;
    },
    paragraph(text, o = {}) {
      if (!started) {
        if (text === "СОДЕРЖАНИЕ") started = true;
        return api;
      }
      if (text.startsWith("\u200B")) {
        code.push(text.slice(1));
        return api;
      }
      if (/^Листинг \d+ –/.test(text)) {
        flushCode();
        flushSrc();
        const n = text.match(/^Листинг (\d+)/)[1];
        lang = n === "2" ? "cpp" : n === "3" ? "bash" : "python";
        blocks.push("**" + text + "**");
        return api;
      }
      for (const [re, tex, n] of formulas) {
        if (re.test(text)) {
          push("$$\n" + tex + " \\qquad (" + n + ")\n$$");
          return api;
        }
      }
      if (/^\d+\. /.test(text)) {
        src.push(text);
        return api;
      }
      if (text === "") return api;
      push(text);
      return api;
    },
    bullets(items) {
      if (!started) return api;
      flushCode();
      flushSrc();
      blocks.push(items.map((x) => "- " + x).join("\n"));
      return api;
    },
    table(rows) {
      if (!started) return api;
      flushCode();
      flushSrc();
      const head = rows[0];
      const sep = head.map(() => "---");
      blocks.push(
        [
          "| " + head.join(" | ") + " |",
          "| " + sep.join(" | ") + " |",
          ...rows.slice(1).map((r) => "| " + r.join(" | ") + " |"),
        ].join("\n"),
      );
      return api;
    },
    image(bytes) {
      if (!started) return api;
      flushCode();
      flushSrc();
      blocks.push("![](results/figures/" + bytes.name + ")");
      return api;
    },
    spacer() {
      return api;
    },
    pageBreak() {
      return api;
    },
    async save(file) {
      flushCode();
      flushSrc();
      fs.writeFileSync(file, blocks.join("\n\n") + "\n");
      console.log("wrote " + file);
    },
  };
  return api;
}

module.exports = { createDoc };
