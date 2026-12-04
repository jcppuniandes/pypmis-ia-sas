import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs/promises";
import path from "node:path";
import { FileBlob, SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const root = path.resolve(import.meta.dirname, "../..");
const qa = path.join(root, "outputs/.qa/wave-o4a-20261124");
const out = path.join(root, "outputs/wave-o4a-asset-information-20261127");
const rawData = JSON.parse(await fs.readFile(path.join(qa, "matrix-data.json"), "utf8"));
// An empty Excel cell round-trips as null, not the JSON empty string. Author
// that canonical blank explicitly so reimport equality remains exact.
const data = Object.fromEntries(Object.entries(rawData).map(([name, sheet]) => [name, {
  ...sheet, rows: sheet.rows.map((row) => row.map((value) => value === "" ? null : value)),
}]));
const cutDate = data["00_README"].rows.find((row) => row[0] === "Fecha")?.[1];
assert.equal(typeof cutDate, "string");
assert(cutDate.trim(), "The context must provide the report date");
const cut = process.argv[2];
assert.match(cut ?? "", /^[A-Za-z0-9-]+$/);
const directory = path.join(qa, cut);
await fs.mkdir(directory);
const priorCut = process.argv[3];
if (priorCut) assert.match(priorCut, /^[A-Za-z0-9-]+$/);
const priorDirectory = priorCut ? path.join(qa, priorCut) : null;
const priorData = priorDirectory ? JSON.parse(await fs.readFile(path.join(priorDirectory, "data.json"), "utf8")) : {};
const priorProof = priorDirectory ? JSON.parse(await fs.readFile(path.join(priorDirectory, "export-proof.json"), "utf8")) : {};
const generatorSha = createHash("sha256").update(await fs.readFile(import.meta.filename)).digest("hex");
await fs.writeFile(path.join(directory, "data.json"), JSON.stringify(data, null, 2));
assert.equal(Object.keys(data).length, 23);
const workbook = Workbook.create();
const widths = [29, 62, 43, 41, 42, 24, 49];
for (const [name, { title, headers, rows }] of Object.entries(data)) {
  assert.equal(headers.length, 7);
  assert(rows.length && rows.every((row) => row.length === 7));
  const sheet = workbook.worksheets.add(name);
  sheet.showGridLines = false;
  const end = rows.length + 6;
  sheet.getRange(`A2:G${end}`).format.font = { name: "Arial", size: 10, color: "#152D42" };
  sheet.getRange("A2").values = [[title]];
  sheet.getRange("A2").format.font = { name: "Arial", size: 14, bold: true, color: "#000000" };
  sheet.getRange("A2").format.rowHeight = 27;
  sheet.getRange("A3:G3").format.borders = { bottom: { style: "thin", color: "#BFCAD3" } };
  sheet.getRange("A4").values = [[`P&Pmis Construction AI   O4A   Corte ${cutDate}`]];
  sheet.getRange("A6:G6").values = [headers];
  sheet.getRange(`A7:G${end}`).values = rows;
  const table = sheet.tables.add(`A6:G${end}`, true, `O4A_${name.slice(0, 2)}`);
  table.style = "TableStyleMedium2";
  for (let index = 0; index < widths.length; index++) {
    const letter = String.fromCharCode(65 + index);
    sheet.getRange(`${letter}:${letter}`).format.columnWidth = name === "18_API" && index === 1 ? 90 : widths[index];
  }
  const used = sheet.getRange(`A6:G${end}`);
  used.format.wrapText = true;
  used.format.verticalAlignment = "center";
  sheet.getRange("A6:G6").format.font = { name: "Arial", size: 10, bold: true, color: "#FFFFFF" };
  sheet.getRange("A6:G6").format.horizontalAlignment = "center";
  used.format.autofitRows();
  for (let rowNumber = 6; rowNumber <= end; rowNumber++) {
    const row = sheet.getRange(`A${rowNumber}:G${rowNumber}`);
    row.format.rowHeightPx = Math.max(29, row.format.rowHeightPx + 9);
  }
  for (let index = 0; index < headers.length; index++) {
    if (!/Estado|Validación|Resultado/.test(headers[index])) continue;
    const column = String.fromCharCode(65 + index);
    const range = sheet.getRange(`${column}7:${column}${end}`);
    for (const text of ["PENDIENTE", "ABIERTA", "PARTIALLY_READY"])
      range.conditionalFormats.add("containsText", { text, format: { fill: "#FFF2CC", font: { color: "#7F6000" } } });
    for (const text of ["FAIL", "NOT_READY", "BROKEN_REFERENCE", "STALE"])
      range.conditionalFormats.add("containsText", { text, format: { fill: "#FCE4D6", font: { color: "#9C0006", bold: true } } });
  }
  if (rows.length > 8) sheet.freezePanes.freezeRows(6);
  sheet.freezePanes.freezeColumns(1);
}
workbook.recalculate();
const inspection = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!",
  options: { useRegex: true, maxResults: 50 }, summary: "Final formula error scan" });
await fs.writeFile(path.join(directory, "inspection.ndjson"), inspection.ndjson);
const previews = [], reused = [];
for (const [name, { rows }] of Object.entries(data)) {
  const unchanged = priorDirectory && priorProof.generator_sha256 === generatorSha &&
    JSON.stringify(priorData[name]) === JSON.stringify(data[name]);
  if (unchanged) reused.push(name);
  for (let start = 1; start <= rows.length + 6; start += 15) {
    const end = Math.min(rows.length + 7, start + 15);
    const filename = `${name}-${String(start).padStart(3, "0")}.png`;
    if (unchanged) await fs.copyFile(path.join(priorDirectory, filename), path.join(directory, filename));
    else {
      const preview = await workbook.render({ sheetName: name, range: `A${start}:G${end}`, scale: 1, format: "png" });
      await fs.writeFile(path.join(directory, filename), new Uint8Array(await preview.arrayBuffer()));
    }
    previews.push(filename);
  }
}
await fs.mkdir(out, { recursive: true });
const target = path.join(out, "P&Pmis_Wave_O4A_Asset_Information_Operations_Readiness_CMMS_Handover_Traceability.xlsx");
await (await SpreadsheetFile.exportXlsx(workbook)).save(target);
const saved = await SpreadsheetFile.importXlsx(await FileBlob.load(target));
for (const [name, { rows }] of Object.entries(data))
  assert.deepEqual(saved.worksheets.getItem(name).getRange(`A7:G${rows.length + 6}`).values, rows);
await fs.writeFile(path.join(directory, "export-proof.json"), JSON.stringify({ status: "PASS", generator_sha256: generatorSha,
  sheets: 23, rows: Object.values(data).reduce((sum, value) => sum + value.rows.length, 0), recalculated: true,
  reimported_values_equal: true, previews, reused_sheets_with_unchanged_data_and_layout: reused }, null, 2));
console.log(JSON.stringify({ sheets: 23, previews: previews.length, exported: true, reimported_values_equal: true }));
