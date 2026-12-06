// Оформление листингов: строки, помеченные U+200B, собираются в один абзац
// с разрывами строк, Courier New 9 pt, серая подложка.
// Запуск: multitool-node code_style.cjs file.docx

const os = require("os");
const path = require("path");
const fs = require("fs");

const CFG = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), ".config");
const SKILL = path.join(CFG, "gigatool", "skills", "word");
const JSZip = require(path.join(SKILL, "vendor", "jszip.bundle.cjs"));

const file = process.argv[2];
if (!file) throw new Error("укажите .docx");

const RPR =
  '<w:rPr><w:rFonts w:ascii="Courier New" w:hAnsi="Courier New" w:cs="Courier New"/>' +
  '<w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr>';
const PPR =
  '<w:pPr><w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/>' +
  '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>' +
  '<w:ind w:firstLine="0" w:left="0"/><w:jc w:val="left"/></w:pPr>';

(async () => {
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  let doc = await zip.file("word/document.xml").async("string");

  let blocks = 0;
  doc = doc.replace(
    /(?:<w:p>(?:(?!<\/w:p>)[\s\S])*?\u200B(?:(?!<\/w:p>)[\s\S])*?<\/w:p>)+/g,
    (block) => {
      const paras = [...block.matchAll(/<w:p>([\s\S]*?)<\/w:p>/g)].map((m) => m[1]);
      let body = paras
        .map((inner) => {
          const noPpr = inner.replace(/<w:pPr>[\s\S]*?<\/w:pPr>/, "");
          return noPpr.split("\u200B").join("");
        })
        .join("<w:r><w:br/></w:r>");
      body = body.replace(/<w:rPr>[\s\S]*?<\/w:rPr>/g, RPR);
      body = body.replace(/<w:r>(?!<w:rPr>)/g, "<w:r>" + RPR);
      blocks++;
      return "<w:p>" + PPR + body + "</w:p>";
    },
  );

  zip.file("word/document.xml", doc);
  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log(`листинги оформлены: ${blocks} блоков`);
})();
