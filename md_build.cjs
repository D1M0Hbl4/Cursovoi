const fs = require("fs");
let s = fs.readFileSync("otchet-1-2.build.cjs", "utf8");

const req = 'const H = require(path.join(SKILL, "helpers", "index.cjs"));';
if (!s.includes(req)) throw new Error("require not found");
s = s.replace(req, 'const H = require("./md_mock.cjs");');

const figOld = `function fig(name, w, h) {
  return fs.readFileSync(path.join("results", "figures", name));
}`;
const figNew = `function fig(name, w, h) {
  return { name, data: fs.readFileSync(path.join("results", "figures", name)) };
}`;
if (!s.includes(figOld)) throw new Error("fig not found");
s = s.replace(figOld, figNew);

s = s.replace('const OUT = "otchet-1-2.docx";', 'const OUT = "REPORT.md";');

fs.writeFileSync("_md_run.cjs", s);
require("./_md_run.cjs");
