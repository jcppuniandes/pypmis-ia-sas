import fs from 'node:fs/promises';
import path from 'node:path';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';
import assert from 'node:assert/strict';
const root=path.resolve(import.meta.dirname,'../../outputs'),qa=path.join(root,'.qa/o4b1-revision-1210');
const w=await SpreadsheetFile.importXlsx(await FileBlob.load(path.join(root,'wave-o4b1-20261210/Matriz_O4B1.xlsx')));
const ws=n=>w.worksheets.getItem(n);
const s=ws('REQUIREMENTS');
const originals=s.getRange('B41:H45').values;
if(!originals.every(x=>String(x[0]).startsWith('O4B1-')))throw Error('Unexpected source');
const d=JSON.parse(await fs.readFile(path.join(qa,'index.json'),'utf8'));
const append=(n,rows)=>{
  const sh=ws(n),last=sh.getRange('B1:B600').values.findLastIndex(x=>x[0]!=null&&x[0]!=='')+1;
  const target=sh.getRangeByIndexes(last,1,rows.length,rows[0].length);target.values=rows;target.format.wrapText=true;target.format.autofitRows();
};
s.getRange('H6:J6').values=[['Canal','Corte','Criterio']];
s.getRange('H6:H45').format.columnWidth=15;s.getRange('I6:I45').format.columnWidth=21;s.getRange('J6:J45').format.columnWidth=52;
s.getRange('B41:J45').values=originals.map(([id,proc,scope,criterion,channel,status,file],i)=>[id,proc,scope,'Prompt de revalidación § '+[2,2,2,3,4][i],status,'inicial/'+file,channel,'O4B.1 inicial',criterion]);
s.getRange('B41:J45').format.wrapText=true;s.getRange('B41:J45').format.autofitRows();
append('README',[['Revalidación local','NO CERRAR. C8 y los 12 procesos de C15 corresponden a O4B.CLOSE. C16 corresponde a la primera entrega O4B.1.']]);
append('TESTS',d.cases.map(t=>[t.control,t.name,t.state,t.file]));
append('RELEASE_CRITERIA',d.controls.map(x=>[x[0],x[1],x[2],x[3],'Revalidación 1210']));
ws('RELEASE_CRITERIA').getRange('F6').values=[['Corte']];
ws('EVIDENCE_MANIFEST').getRange('E6:H6').values=[['Ejecución','Corte UTC','Control','Localizador']];
append('EVIDENCE_MANIFEST',d.entries.map(e=>[e.file,e.bytes,e.sha256,e.run,e.utc,e.control,e.file]));
for(const sh of w.worksheets.items){
 if(!['README','TESTS','REQUIREMENTS','EVIDENCE_MANIFEST','RELEASE_CRITERIA'].includes(sh.name))
 append(sh.name,[['Revalidación 1210','Sin modificación de la definición histórica. El dictamen y las pruebas nuevas se registran en RELEASE_CRITERIA y TESTS.']]);
}
w.recalculate();assert.equal(ws('README').getRange('C15').values[0][0],12);
const dest=path.join(root,'o4b1-revalidacion-1210/Matriz_revalidada.xlsx');
await(await SpreadsheetFile.exportXlsx(w)).save(dest);
const saved=await SpreadsheetFile.importXlsx(await FileBlob.load(dest));assert.equal(saved.worksheets.items.length,15);
assert.deepEqual(saved.worksheets.getItem('REQUIREMENTS').getRange('F41:F45').values.map(x=>x[0]),originals.map(x=>x[5]));
const png=await w.render({sheetName:'REQUIREMENTS',range:'E41:J45',format:'png',scale:.75});await fs.writeFile(path.join(qa,'matrix.png'),new Uint8Array(await png.arrayBuffer()));
