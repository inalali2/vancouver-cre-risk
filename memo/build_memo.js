// Build the one page credit memo from the workbook's numbers.
// Usage: node memo/build_memo.js numbers.json narrative.json out.docx
const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, BorderStyle, LevelFormat,
} = require("docx");

const [numbersPath, narrativePath, outPath] = process.argv.slice(2);
const n = JSON.parse(fs.readFileSync(numbersPath, "utf8"));
const t = JSON.parse(fs.readFileSync(narrativePath, "utf8"));

const usd = (v) => "$" + Math.round(v).toLocaleString("en-US");
const pct = (v, d = 1) => (v * 100).toFixed(d) + "%";
const x = (v) => v.toFixed(2) + "x";

const FONT = "Arial";
const run = (text, opts = {}) => new TextRun({ text, font: FONT, size: 22, ...opts });
const para = (children, opts = {}) =>
  new Paragraph({ children: Array.isArray(children) ? children : [run(children)], spacing: { after: 60 }, ...opts });
const heading = (text) =>
  new Paragraph({
    children: [new TextRun({ text, font: FONT, size: 24, bold: true, color: "1F3864" })],
    spacing: { before: 120, after: 50 }, keepNext: true,
    border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: "BFBFBF", space: 1 } },
  });
const bullet = (text) =>
  new Paragraph({ children: [run(text)], numbering: { reference: "bullets", level: 0 }, spacing: { after: 30 } });

const W = 10800; // 7.5 inch text width at 0.5 inch margins
const cell = (text, w, opts = {}) =>
  new TableCell({
    width: { size: w, type: WidthType.DXA },
    shading: opts.fill ? { type: ShadingType.CLEAR, color: "auto", fill: opts.fill } : undefined,
    margins: { top: 30, bottom: 30, left: 80, right: 80 },
    children: [new Paragraph({
      alignment: opts.align || AlignmentType.LEFT,
      children: [new TextRun({ text, font: FONT, bold: !!opts.bold, size: 20, color: opts.color || "000000" })],
    })],
  });

function table(rows, widths, headerFill = "1F3864") {
  return new Table({
    width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA },
    columnWidths: widths,
    rows: rows.map((r, i) => new TableRow({
      children: r.map((v, j) => cell(String(v), widths[j], {
        fill: i === 0 ? headerFill : (i % 2 === 0 ? "F2F2F2" : undefined),
        bold: i === 0, color: i === 0 ? "FFFFFF" : "000000",
        align: j === 0 ? AlignmentType.LEFT : AlignmentType.RIGHT,
      })),
    })),
  });
}

const terms = [
  ["Loan terms", ""],
  ["Recommended loan", usd(n.loan)],
  ["Requested loan", usd(n.requested)],
  ["Rate (GoC 5 year + spread)", pct(n.rate, 2)],
  ["Term / amortization", `${n.term} / ${n.amort} years`],
  ["Lender IRR incl. fee", pct(n.lender_irr, 2)],
  ["Balance at maturity", usd(n.balance)],
];
const metrics = [
  ["Credit metrics", "Result", "Policy"],
  ["NOI (year 1)", usd(n.noi), ""],
  ["Underwriting value", usd(n.uw_value), ""],
  ["LTV", pct(n.ltv), "max " + pct(n.max_ltv, 0)],
  ["DSCR", x(n.dscr), "min " + x(n.min_dscr)],
  ["Debt yield", pct(n.debt_yield, 2), "min " + pct(n.min_dy, 1)],
  ["Refi DSCR (+1.5 pts)", x(n.refi_dscr), "min " + x(n.min_dscr)],
];
const stress = [["Stress scenario", "DSCR", "LTV", "Result"]].concat(
  n.stress.map((s) => [s.name, x(s.dscr), pct(s.ltv), s.result]));

const doc = new Document({
  numbering: { config: [{ reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•",
    alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 300, hanging: 200 } } } }] }] },
  styles: { default: { document: { run: { font: FONT, size: 22 } } } },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 720, bottom: 720, left: 720, right: 720 } } },
    children: [
      new Paragraph({ children: [new TextRun({ text: "Credit Memo: Vancouver Apartment Mortgage", font: FONT, size: 30, bold: true })],
        spacing: { after: 40 } }),
      para([run(`${n.property}  |  Segment ${n.segment}  |  Prepared by Inal Ali  |  Illustrative exercise`,
        { size: 16, color: "666666", italics: true })]),
      heading("Recommendation"),
      para([run(n.recommendation + ". ", { bold: true }), run(t.recommendation)]),
      new Table({
        width: { size: W, type: WidthType.DXA }, columnWidths: [5300, 200, 5300],
        borders: { top: { style: BorderStyle.NONE }, bottom: { style: BorderStyle.NONE }, left: { style: BorderStyle.NONE },
          right: { style: BorderStyle.NONE }, insideHorizontal: { style: BorderStyle.NONE }, insideVertical: { style: BorderStyle.NONE } },
        rows: [new TableRow({ children: [
          new TableCell({ width: { size: 5300, type: WidthType.DXA }, children: [table(terms, [2900, 2100])] }),
          new TableCell({ width: { size: 200, type: WidthType.DXA }, children: [new Paragraph("")] }),
          new TableCell({ width: { size: 5300, type: WidthType.DXA }, children: [table(metrics, [2150, 1700, 1250])] }),
        ] })],
      }),
      heading("Loan sizing"),
      para(`The loan is limited by ${n.binding}. Maximum loan by LTV is ${usd(n.max_ltv_loan)}, by DSCR ${usd(n.max_dscr_loan)} ` +
        `and by debt yield ${usd(n.max_dy_loan)}. ` + t.sizing),
      heading("AI value risk model"),
      para(t.model),
      heading("Stress test"),
      table(stress, [5400, 1800, 1800, 1800]),
      para([run(t.stress)], { spacing: { before: 60, after: 60 } }),
      heading("Key risks and mitigants"),
      ...t.risks.map(bullet),
      para([run("Sources: " + t.sources, { size: 15, color: "666666" })], { spacing: { before: 80 } }),
    ],
  }],
});

Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(outPath, buf); console.log("saved", outPath); });
