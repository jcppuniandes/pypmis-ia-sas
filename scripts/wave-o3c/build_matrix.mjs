import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = path.resolve(import.meta.dirname, "../..");
const qa = path.join(root, "outputs/.qa/wave-o3c-20261122");
const out = path.join(root, "outputs/wave-o3c-systems-completion-20261124");
const runtime = createRequire(path.join(qa, "artifact-runtime/entry.mjs"));
const { FileBlob, SpreadsheetFile, Workbook } = await import(pathToFileURL(runtime.resolve("@oai/artifact-tool")).href);
const data = JSON.parse(await fs.readFile(path.join(qa, "matrix-data.json"), "utf8"));
const cut = process.argv[2] || "matrix-render-v1";
assert.match(cut, /^[A-Za-z0-9-]+$/);
const renderDirectory = path.join(qa, cut);
await fs.mkdir(renderDirectory);
const previousCut = process.argv[3];
if (previousCut) assert.match(previousCut, /^[A-Za-z0-9-]+$/);
const previousDirectory = previousCut ? path.join(qa, previousCut) : null;
const previousData = previousDirectory
  ? JSON.parse(await fs.readFile(path.join(previousDirectory, "data.json"), "utf8"))
  : {};
const generatorSha = createHash("sha256").update(await fs.readFile(import.meta.filename)).digest("hex");
const previousProof = previousDirectory
  ? JSON.parse(await fs.readFile(path.join(previousDirectory, "export-proof.json"), "utf8"))
  : {};
await fs.writeFile(path.join(renderDirectory, "data.json"), JSON.stringify(data, null, 2));
const workbook = Workbook.create();
assert.equal(Object.keys(data).length, 21);
const widths = [29, 62, 44, 38, 42, 20, 48];
for (const [name, { title, headers, rows }] of Object.entries(data)) {
  assert.equal(headers.length, 7);
  assert(rows.length > 0 && rows.every((row) => row.length === 7));
  const sheet = workbook.worksheets.add(name);
  sheet.showGridLines = false;
  const last = rows.length + 4;
  sheet.getRange(`A1:G${last}`).format.font = { name: "Arial", size: 11, color: "#172E42" };
  sheet.getRange("A2").values = [[title]];
  sheet.getRange("A2").format.font = { name: "Arial", size: 16, bold: true, color: "#000000" };
  sheet.getRange("A2").format.rowHeight = 32;
  sheet.getRange("A3").values = [["P&Pmis Construction AI. Corte 24 de noviembre de 2026"]];
  sheet.getRange("A4:G4").values = [headers];
  sheet.getRange(`A5:G${last}`).values = rows;
  const table = sheet.tables.add(`A4:G${last}`, true, `O3C_${name.slice(0, 2)}`);
  table.style = "TableStyleMedium2";
  for (let index = 0; index < widths.length; index++) {
    const column = String.fromCharCode(65 + index);
    sheet.getRange(`${column}:${column}`).format.columnWidth = widths[index];
  }
  const used = sheet.getRange(`A4:G${last}`);
  used.format.wrapText = true;
  used.format.verticalAlignment = "center";
  sheet.getRange("A4:G4").format.font = { name: "Arial", size: 11, bold: true, color: "#FFFFFF" };
  sheet.getRange("A4:G4").format.horizontalAlignment = "center";
  used.format.autofitRows();
  for (let rowNumber = 4; rowNumber <= last; rowNumber++) {
    const row = sheet.getRange(`A${rowNumber}:G${rowNumber}`);
    row.format.rowHeightPx = Math.max(28, row.format.rowHeightPx + 8);
  }
  sheet.getRange(`F5:F${last}`).conditionalFormats.add("containsText", {
    text: "PENDIENTE", format: { fill: "#FFF2CC", font: { color: "#7F6000", bold: true } },
  });
  sheet.getRange(`F5:F${last}`).conditionalFormats.add("containsText", {
    text: "OPEN", format: { fill: "#FFF2CC", font: { color: "#7F6000" } },
  });
  if (rows.length > 8) sheet.freezePanes.freezeRows(4);
  sheet.freezePanes.freezeColumns(1);
}
workbook.recalculate();
const scan = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#SPILL!", options: { useRegex: true, maxResults: 30 } });
await fs.writeFile(path.join(renderDirectory, "inspection.ndjson"), scan.ndjson);
const previews = [];
const reusedSheets = [];
for (const [name, { rows }] of Object.entries(data)) {
  const unchanged = previousDirectory && previousProof.generator_sha256 === generatorSha
    && JSON.stringify(previousData[name]) === JSON.stringify(data[name]);
  if (unchanged) reusedSheets.push(name);
  for (let start = 1; start <= rows.length + 4; start += 15) {
    const end = Math.min(rows.length + 5, start + 15);
    const filename = `${name}-${String(start).padStart(3, "0")}.png`;
    if (unchanged) {
      await fs.copyFile(path.join(previousDirectory, filename), path.join(renderDirectory, filename));
    } else {
      const preview = await workbook.render({ sheetName: name, range: `A${start}:G${end}`, scale: 1, format: "png" });
      await fs.writeFile(path.join(renderDirectory, filename), new Uint8Array(await preview.arrayBuffer()));
    }
    previews.push(filename);
  }
}
await fs.mkdir(out, { recursive: true });
const target = path.join(out, "P&Pmis_Wave_O3C_Systems_Completion_Commissioning_Turnover_Traceability.xlsx");
await (await SpreadsheetFile.exportXlsx(workbook)).save(target);
const saved = await SpreadsheetFile.importXlsx(await FileBlob.load(target));
for (const [name, { rows }] of Object.entries(data)) {
  assert.deepEqual(saved.worksheets.getItem(name).getRange(`A5:G${rows.length + 4}`).values, rows);
}
await fs.writeFile(path.join(renderDirectory, "export-proof.json"), JSON.stringify({ status: "PASS", generator_sha256: generatorSha, sheets: 21, rows: Object.values(data).reduce((sum, value) => sum + value.rows.length, 0), recalculated: true, reimported_values_equal: true, previews, reused_sheets_with_unchanged_data_and_layout: reusedSheets }, null, 2));
console.log(JSON.stringify({ sheets: 21, previews: previews.length, exported: true, reimported_values_equal: true }));
