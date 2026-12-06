// Статическое оглавление по ГОСТ: точки-заполнители и номера страниц.
// Запуск после otchet-1-1.build.cjs и toc_footer.cjs:
//   multitool-node toc_build.cjs otchet-1-1.docx

const os = require("os");
const path = require("path");
const fs = require("fs");
const { spawnSync } = require("child_process");
const { pathToFileURL } = require("url");

const CFG = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), ".config");
const SKILL = path.join(CFG, "gigatool", "skills", "word");
const JSZip = require(path.join(SKILL, "vendor", "jszip.bundle.cjs"));

const file = process.argv[2] || "otchet-1-1.docx";

const items = [
  ["ВВЕДЕНИЕ", 0],
  ["1 МАТЕМАТИЧЕСКАЯ ПОСТАНОВКА", 0],
  ["1.1 Модель оценивания и роль шумов IMU в EKF2", 1],
  ["1.2 Дисперсия Аллана и коэффициенты шума", 1],
  ["1.3 Инновации, NIS и критерий хи-квадрат", 1],
  ["1.4 Адаптация матрицы шума измерений", 1],
  ["1.5 Состоятельность фильтра как доказательная база", 1],
  ["2 РЕАЛИЗАЦИЯ", 0],
  ["2.1 Расчётный модуль на Python", 1],
  ["2.2 Модуль на C++", 1],
  ["2.3 Интеграция в PX4 EKF2", 1],
  ["3 ЭКСПЕРИМЕНТЫ", 0],
  ["3.1 Валидация оценщика на синтетических данных", 1],
  ["3.2 Реальная запись EuRoC", 1],
  ["3.3 Гейтирование инноваций", 1],
  ["3.4 Сравнение с baseline в SITL", 1],
  ["ЗАКЛЮЧЕНИЕ", 0],
  ["СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ", 0],
  ["ПРИЛОЖЕНИЕ А. Состав комплекта и порядок запуска", 0],
];

function esc(t) {
  return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function entry(text, level, num) {
  const ind = level ? '<w:ind w:left="709" w:firstLine="0"/>' : '<w:ind w:left="0" w:firstLine="0"/>';
  return (
    `<w:p><w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9354"/></w:tabs>` +
    `<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>${ind}<w:jc w:val="left"/></w:pPr>` +
    `<w:r><w:t xml:space="preserve">${esc(text)}</w:t></w:r>` +
    `<w:r><w:tab/></w:r><w:r><w:t>${num}</w:t></w:r></w:p>`
  );
}

const FIELD_BEGIN =
  '<w:r><w:fldChar w:fldCharType="begin"/></w:r>' +
  '<w:r><w:instrText xml:space="preserve"> TOC \\o "1-3" \\h \\z \\u </w:instrText></w:r>' +
  '<w:r><w:fldChar w:fldCharType="separate"/></w:r>';
const FIELD_END = '<w:r><w:fldChar w:fldCharType="end"/></w:r>';

function block(nums) {
  return items
    .map(([t, l], i) => {
      let e = entry(t, l, nums ? String(nums[t]) : "0");
      if (i === 0) e = e.replace("</w:pPr>", "</w:pPr>" + FIELD_BEGIN);
      if (i === items.length - 1) e = e.replace("</w:p>", FIELD_END + "</w:p>");
      return e;
    })
    .join("");
}

async function readDoc() {
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  return { zip, doc: await zip.file("word/document.xml").async("string") };
}

async function writeDoc(zip, doc) {
  zip.file("word/document.xml", doc);
  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

function pdfPages() {
  const outdir = fs.mkdtempSync(path.join(os.tmpdir(), "toc-pdf-"));
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "toc-lo-"));
  spawnSync(
    "soffice",
    ["--headless", `-env:UserInstallation=${pathToFileURL(profile).href}`, "--convert-to", "pdf", "--outdir", outdir, path.resolve(file)],
    { env: { ...process.env, HOME: profile }, stdio: "ignore", timeout: 180000 },
  );
  const pdf = path.join(outdir, path.basename(file).replace(/\.[^.]+$/, ".pdf"));
  if (!fs.existsSync(pdf)) throw new Error("PDF не создан");
  const r = spawnSync("pdftotext", ["-layout", pdf, "-"], { encoding: "utf8", maxBuffer: 32 * 1024 * 1024 });
  if (r.status !== 0) throw new Error("pdftotext: " + r.stderr);
  return r.stdout.split("\f");
}

function findPages(pages) {
  const res = {};
  for (const [t] of items) {
    let found = 0;
    for (let i = 0; i < pages.length; i++) {
      const lines = pages[i].split("\n").map((x) => x.trim());
      if (lines.includes(t)) {
        found = i + 1;
        break;
      }
    }
    if (!found) throw new Error("Заголовок не найден в PDF: " + t);
    res[t] = found;
  }
  return res;
}

(async () => {
  let { zip, doc } = await readDoc();
  items.length = 0;
  for (const p of doc.matchAll(/<w:p>([\s\S]*?)<\/w:p>/g)) {
    const seg = p[1];
    const level = /w:pStyle w:val="Heading1"/.test(seg)
      ? 0
      : /w:pStyle w:val="Heading2"/.test(seg)
        ? 1
        : null;
    if (level === null) continue;
    const text = [...seg.matchAll(/<w:t(?:\s[^>]*)?>([\s\S]*?)<\/w:t>/g)]
      .map((m) => m[1])
      .join("");
    if (!text || text === "СОДЕРЖАНИЕ") continue;
    items.push([text, level]);
  }
  if (doc.includes('w:leader="dot"')) {
    throw new Error("оглавление уже вставлено — пересоберите документ с нуля");
  }
  const marker = /<w:p>(?:(?!<\/w:p>).)*?СОДЕРЖАНИЕ(?:(?!<\/w:p>).)*?<\/w:p>/s;
  const m = doc.match(marker);
  if (!m) throw new Error("абзац СОДЕРЖАНИЕ не найден");

  const b0 = block(null);
  doc = doc.replace(marker, m[0] + b0);
  await writeDoc(zip, doc);

  const nums1 = findPages(pdfPages());
  const b1 = block(nums1);
  let r2 = await readDoc();
  if (!r2.doc.includes(b0)) throw new Error("блок оглавления не найден при подстановке номеров");
  r2.doc = r2.doc.replace(b0, b1);
  await writeDoc(r2.zip, r2.doc);

  const nums2 = findPages(pdfPages());
  if (JSON.stringify(nums1) !== JSON.stringify(nums2)) {
    const b2 = block(nums2);
    let r3 = await readDoc();
    r3.doc = r3.doc.replace(b1, b2);
    await writeDoc(r3.zip, r3.doc);
    const nums3 = findPages(pdfPages());
    console.log("toc (3-й проход):", JSON.stringify(nums3));
  }
  console.log("toc:", JSON.stringify(nums2));
})();
