// Добавляет поле оглавления на место маркера "СОДЕРЖАНИЕ" и нумерацию страниц
// (титульный лист без номера). Запуск:
//   multitool-node toc_footer.cjs otchet-1-1.docx

const os = require("os");
const path = require("path");
const fs = require("fs");

const CFG = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), ".config");
const SKILL = path.join(CFG, "gigatool", "skills", "word");
const JSZip = require(path.join(SKILL, "vendor", "jszip.bundle.cjs"));
const { ensureUpdateFields } = require(path.join(SKILL, "helpers", "ooxml-patch.cjs"));

const file = process.argv[2];
if (!file) throw new Error("укажите .docx");

const NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
const NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";

function footerXml(withNumber) {
  const body = withNumber
    ? "<w:r><w:fldChar w:fldCharType=\"begin\"/></w:r>" +
      "<w:r><w:instrText xml:space=\"preserve\"> PAGE </w:instrText></w:r>" +
      "<w:r><w:fldChar w:fldCharType=\"separate\"/></w:r>" +
      "<w:r><w:t>2</w:t></w:r>" +
      "<w:r><w:fldChar w:fldCharType=\"end\"/></w:r>"
    : "";
  return (
    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>" +
    `<w:ftr xmlns:w="${NS_W}" xmlns:r="${NS_R}">` +
    `<w:p><w:pPr><w:jc w:val="center"/></w:pPr>${body}</w:p>` +
    "</w:ftr>"
  );
}

(async () => {
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  let doc = await zip.file("word/document.xml").async("string");

  const relsPath = "word/_rels/document.xml.rels";
  let rels = await zip.file(relsPath).async("string");
  const ids = [...rels.matchAll(/Id="rId(\d+)"/g)].map((m) => Number(m[1]));
  const nextId = (ids.length ? Math.max(...ids) : 0) + 1;
  const idDefault = `rId${nextId}`;
  const idFirst = `rId${nextId + 1}`;
  const relType = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer";
  rels = rels.replace(
    "</Relationships>",
    `<Relationship Id="${idDefault}" Type="${relType}" Target="footer1.xml"/>` +
      `<Relationship Id="${idFirst}" Type="${relType}" Target="footer2.xml"/></Relationships>`,
  );

  doc = doc.replace(
    /<w:sectPr\b([^>]*)>/,
    `<w:sectPr$1><w:footerReference w:type="default" r:id="${idDefault}"/>` +
      `<w:footerReference w:type="first" r:id="${idFirst}"/><w:titlePg/>`,
  );

  let types = await zip.file("[Content_Types].xml").async("string");
  const footerType =
    "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml";
  types = types.replace(
    "</Types>",
    `<Override PartName="/word/footer1.xml" ContentType="${footerType}"/>` +
      `<Override PartName="/word/footer2.xml" ContentType="${footerType}"/></Types>`,
  );

  // --- ГОСТ 7.32: чёрные заголовки и рамки, отступы и центрирование заголовков
  let styles = await zip.file("word/styles.xml").async("string");
  styles = styles.split('w:color w:val="1F3552"').join('w:color w:val="000000"');
  zip.file("word/styles.xml", styles);

  doc = doc.split('w:color="CCCCCC"').join('w:color="000000"');
  doc = doc.replace(/<w:shd w:fill="EDF1F5"[^/]*\/>/g, "");

  doc = doc.replace(
    /<w:p>(?:(?!<\/w:p>).)*?<w:pStyle w:val="Heading[12]"\/>(?:(?!<\/w:p>).)*?<\/w:p>/gs,
    (p) => {
      const text = [...p.matchAll(/<w:t[^>]*>([\s\S]*?)<\/w:t>/g)].map((m) => m[1]).join("");
      const structural = /^(СОДЕРЖАНИЕ|ВВЕДЕНИЕ|ЗАКЛЮЧЕНИЕ|СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ|ПРИЛОЖЕНИЕ)/.test(text);
      const h2 = /Heading2/.test(p);
      const ppr = h2
        ? '<w:pPr><w:pStyle w:val="Heading2"/><w:keepNext/><w:spacing w:before="240" w:after="120" w:line="240" w:lineRule="auto"/><w:ind w:firstLine="709"/><w:jc w:val="left"/></w:pPr>'
        : '<w:pPr><w:pStyle w:val="Heading1"/><w:keepNext/><w:spacing w:before="0" w:after="240" w:line="240" w:lineRule="auto"/><w:ind w:firstLine="' +
          (structural ? "0" : "709") + '"/><w:jc w:val="' + (structural ? "center" : "left") + '"/></w:pPr>';
      return p.replace(/<w:pPr>[\s\S]*?<\/w:pPr>/, ppr);
    },
  );

  // --- ГОСТ 7.32: нумерация формул у правого края
  const formulas = [
    ["ν = z − H x⁻", "1"],
    ["σ²(τ) = 1 / (2 m²", "2"],
    ["NIS ≤ χ²(m, 1 − α)", "3"],
    ["R(k) = (1 − β) R(k−1)", "4"],
    ["NEES = eᵀ P⁻¹ e", "5"],
  ];
  doc = doc.replace(/<w:p>[\s\S]*?<\/w:p>/g, (p) => {
    const text = [...p.matchAll(/<w:t[^>]*>([\s\S]*?)<\/w:t>/g)].map((m) => m[1]).join("");
    const f = formulas.find(([prefix]) => text.startsWith(prefix));
    if (!f) return p;
    const ppr =
      '<w:pPr><w:tabs><w:tab w:val="right" w:pos="9354"/></w:tabs>' +
      '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:firstLine="0"/><w:jc w:val="left"/></w:pPr>';
    let q = p.replace(/<w:pPr>[\s\S]*?<\/w:pPr>/, ppr);
    q = q.replace(/<\/w:p>$/, `<w:r><w:tab/></w:r><w:r><w:t>(${f[1]})</w:t></w:r></w:p>`);
    return q;
  });

  // Перенос длинной формулы (2) на две строки
  const f2old = '<w:t xml:space="preserve">σ²(τ) = 1 / (2 m² (N − 2m + 1)) · Σ [ S(i+2m) − 2 S(i+m) + S(i) ]²,   τ = m τ₀,</w:t></w:r>';
  const f2new =
    '<w:t xml:space="preserve">σ²(τ) = 1 / (2 m² (N − 2m + 1)) ·</w:t></w:r>' +
    '<w:r><w:br/></w:r>' +
    '<w:r><w:rPr><w:i/><w:iCs/></w:rPr>' +
    '<w:t xml:space="preserve">Σ [ S(i+2m) − 2 S(i+m) + S(i) ]²,   τ = m τ₀,</w:t></w:r>';
  if (!doc.includes(f2old)) throw new Error("формула (2) не найдена");
  doc = doc.replace(f2old, f2new);

  zip.file("word/document.xml", doc);
  zip.file(relsPath, rels);
  zip.file("[Content_Types].xml", types);
  zip.file("word/footer1.xml", footerXml(true));
  zip.file("word/footer2.xml", footerXml(false));
  await ensureUpdateFields(zip);

  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("оглавление и нумерация добавлены: " + file);
})();
