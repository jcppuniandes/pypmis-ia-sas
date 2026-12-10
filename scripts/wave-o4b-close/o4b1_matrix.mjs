import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {FileBlob, SpreadsheetFile} from '@oai/artifact-tool';
const root=path.resolve(import.meta.dirname,'../../outputs');
const qa=path.join(root,'.qa/o4b1-1210');
const w=await SpreadsheetFile.importXlsx(await FileBlob.load(path.join(root,'wave-o4b-revalidation-20261210/P&Pmis_Wave_O4B_Maintenance_Work_Management_Traceability.xlsx')));
const sheet=n=>w.worksheets.getItem(n);
function append(n,rows){
  const last=sheet(n).getRange('B1:B500').values.findLastIndex(row=>row[0]!=null&&row[0]!=='')+1;
  const range=sheet(n).getRangeByIndexes(last,1,rows.length,rows[0].length);
  range.values=rows;range.format.wrapText=true;range.format.autofitRows();return last+1;
}
append('README',[['Corte O4B.1','10 diciembre 2026. No se recomienda el cierre. Los resultados precedentes corresponden a O4B.CLOSE.']]);
const decision=JSON.parse(await fs.readFile(path.join(qa,'decision.json'),'utf8'));
const test=decision.junit['final-pg.xml']?'final-pg.xml':'run4.xml';
const status=decision.junit[test].failed?'FAIL':'PASS';
append('REQUIREMENTS',[
 ['O4B1-CAL','Calendario','Revisión','Calendario, aprobación y vencimiento explícito','API',status,test],
 ['O4B1-OT','Orden','Linaje','Preparación explícita y ausencia de duplicados secuenciales','API',status,test],
 ['O4B1-FAIL','Tarea','Recuperación','Conservar FAIL; autorización y sucesor','API',status,test],
 ['O4B1-CTR','Contador','Continuidad','Probar reemplazo real y cruces múltiples con SQL','API/UI','PENDIENTE','decision.json'],
 ['O4B1-KPI','Cumplimiento','Obligaciones','Contrastar indicadores mixtos con datos persistidos','SQL/UI','PENDIENTE','decision.json']]);
append('TESTS',Object.entries(decision.junit).map(([n,s])=>['O4B.1',s.tests+' casos; '+s.skipped+' omitidos',s.failed?'FAIL':'PASS',n]));
const r=append('RELEASE_CRITERIA',[['O4B.1','NO CERRAR','Sin prueba completa en navegador, concurrencia ni aceptación del contador.','decision.json']]);
const dest=path.join(root,'wave-o4b1-20261210/Matriz_O4B1.xlsx');
await(await SpreadsheetFile.exportXlsx(w)).save(dest);
const saved=await SpreadsheetFile.importXlsx(await FileBlob.load(dest));
assert.equal(saved.worksheets.items.length,15);
assert.equal(saved.worksheets.getItem('RELEASE_CRITERIA').getRange('C'+r).values[0][0],'NO CERRAR');
const img=await w.render({sheetName:'RELEASE_CRITERIA',range:'B'+r+':E'+r,scale:1,format:'png'});
await fs.writeFile(path.join(qa,'matrix.png'),new Uint8Array(await img.arrayBuffer()));
