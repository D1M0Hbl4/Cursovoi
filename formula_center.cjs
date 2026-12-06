// Центрирование формул по ГОСТ 7.32: текст по центру, номер — у правого края.
// Запуск: multitool-node formula_center.cjs file.docx

const os = require("os");
const path = require("path");
const fs = require("fs");

const CFG = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), ".config");
const SKILL = path.join(CFG, "gigatool", "skills", "word");
const JSZip = require(path.join(SKILL, "vendor", "jszip.bundle.cjs"));

const file = process.argv[2];
if (!file) throw new Error("укажите .docx");

const prefixes = [
  "ν = z",
  "σ²(τ) = 1",
  "NIS ≤ χ²",
  "R(k) =",
  "NEES = e",
];

const PPR =
  '<w:pPr><w:tabs><w:tab w:val="center" w:pos="4677"/><w:tab w:val="right" w:pos="9354"/></w:tabs>' +
  '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:firstLine="0"/><w:jc w:val="left"/></w:pPr>';

(async () => {
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  let doc = await zip.file("word/document.xml").async("string");

  let count = 0;
  doc = doc.replace(/<w:p>[\s\S]*?<\/w:p>/g, (p) => {
    const text = [...p.matchAll(/<w:t(?:\s[^>]*)?>([\s\S]*?)<\/w:t>/g)].map((m) => m[1]).join("");
    if (!prefixes.some((x) => text.startsWith(x))) return p;
    count++;
    let q = p.replace(/<w:pPr>[\s\S]*?<\/w:pPr>/, PPR);
    q = q.replace("</w:pPr>", "</w:pPr><w:r><w:tab/></w:r>");
    if (q.includes("<w:br/>")) {
      q = q.replace("<w:r><w:br/></w:r>", "<w:r><w:br/></w:r><w:r><w:tab/></w:r>");
    }
    return q;
  });

  zip.file("word/document.xml", doc);
  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log(`формулы отцентрированы: ${count}`);
})();
