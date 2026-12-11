import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {FileBlob, SpreadsheetFile} from '@oai/artifact-tool';
const q=path.dirname(fileURLToPath(import.meta.url)),dest=path.resolve(q,'../../../O4B1-auditoria-operativa-1210'),b=JSON.parse(await fs.readFile(path.join(q,'browser.json'))),s=JSON.parse(await fs.readFile(path.join(q,'sql-after.json')));
const [scope,plan,denial]=b.checks;assert.equal(denial.http,403);assert.equal(s.unchanged,true);assert.equal(s.reader_disabled,true);assert.equal(scope.initial.id,69);assert.deepEqual(plan.initial.map(x=>x.id),[72,73]);
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(path.join(dest,'PPmis_Control_57_Codigos_Piloto.xlsx')));
const edit=(s,r,v)=>wb.worksheets.getItem(s).getRange(r).values=v,shot=async(s,r,f)=>fs.writeFile(path.join(q,f+'.png'),new Uint8Array(await (await wb.render({sheetName:s,range:r,scale:1,format:'png'})).arrayBuffer()));
await shot('Piloto','F8:G16','original');
const ok='Aprobada';
edit('Piloto','F10:G11',[[ok,'ALC-100 conservó 100 m, revisión 1 y línea base 21 tras recargar y reabrir por menú. Cierre/browser.json.'],[ok,'El lector intentó cambiar 100 a 101 m. HTTP 403. SQL no registró cambios. Cierre/sql-after.json.']]);
edit('Piloto','F15:G15',[[ok,'Tras recargar y reabrir por menú: IDs 72 y 73 publicados, versión 2, con 60 y 40 m. Cierre/browser.json.']]);
edit('Pruebas','F20:F20',[['Clon, 10 dic. 2026. Cuatro controles aprobados: acceso, fuente y revisión, persistencia y permiso de lectura. Ver Piloto, filas 8 a 11.']]);
edit('Pruebas','F22:F22',[['Clon, 10 dic. 2026. Cinco controles aprobados. Las dos asignaciones publicadas conservan 60 y 40 m. Ver Piloto, filas 12 a 16.']]);
const log=wb.worksheets.getItem('Ejecuciones');assert.equal(log.getRange('B36').values[0][0],null);
const time=c=>c.utc.slice(0,19).replace('T',' ');
edit('Ejecuciones','B36:H39',[
[time(scope),'SCM-002','Lector','Chromium','Cierre','Recarga y menú: partida 69, 100 m, revisión 1 y línea base 21.','Cierre/browser.json'],
[time(plan),'SCM-004','Lector','Chromium','Cierre','Recarga y menú: 72 y 73, publicados en versión 2, con 60 y 40 m.','Cierre/browser.json'],
[time(denial),'SCM-002','Lector','API','Cierre','Cambio a 101 m rechazado: HTTP 403.','Cierre/browser.json'],
[s.utc.slice(0,19).replace('T',' '),'Ambos','Consulta','PostgreSQL','Cierre','Sin cambios en partida, línea base, planes ni asignaciones.','Cierre/sql-after.json']]);
log.getRange('B36:H39').format.wrapText=true;log.getRange('B36:H39').format.rowHeight=40;
wb.recalculate();for(const [s,r,f] of [['Piloto','F8:G16','pilot-final'],['Pruebas','E20:F22','test-final'],['Ejecuciones','B36:H39','runs-final']])await shot(s,r,f);
await (await SpreadsheetFile.exportXlsx(wb)).save(path.join(q,'updated.xlsx'));
