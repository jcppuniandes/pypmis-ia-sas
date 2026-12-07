import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {Workbook,SpreadsheetFile,FileBlob} from '@oai/artifact-tool';
const root=path.resolve(import.meta.dirname,'../..'), qa=path.join(root,'outputs/.qa/wave-o4b-close-20261204/release');
const data=JSON.parse(await fs.readFile(path.join(qa,'matrix-close.json'),'utf8'));
assert.equal(Object.keys(data).length,15);
const w=Workbook.create(), previews=path.join(qa,'matrix-previews');
await fs.mkdir(previews,{recursive:true});
for(const [name,{headers,rows}] of Object.entries(data)){
  const s=w.worksheets.add(name),last=String.fromCharCode(65+headers.length),end=6+rows.length;
  s.showGridLines=false;
  s.getRange('A:A').format.columnWidth=2;
  s.getRange('B2').values=[['Mantenimiento · Cierre técnico O4B']];
  s.getRange('B3').values=[[name]];
  s.getRange('B2:'+last+end).format.font={name:'Arial',size:10,color:'#18364A'};
  s.getRange('B2').format.font={name:'Arial',size:14,bold:true};
  s.getRange('B2:'+last+'2').format.borders={bottom:{style:'thin',color:'#A0B4BE'}};
  s.getRange('B6:'+last+'6').values=[headers];
  s.getRange('B7:'+last+end).values=rows;
  const range=s.getRange('B6:'+last+end); range.format.wrapText=true;range.format.verticalAlignment='center';
  for(let i=0;i<headers.length;i++){
    const l=String.fromCharCode(66+i);
    const length=Math.max(headers[i].length,...rows.map(r=>String(r[i]??'').length));
    s.getRange(l+':'+l).format.columnWidth=Math.min(74,Math.max(i===0?34:15,length+3));
  }
  const h=s.getRange('B6:'+last+'6');h.format.fill='#DCE8EF';h.format.font={name:'Arial',size:10,bold:true,color:'#173B50'};
  range.format.autofitRows();s.freezePanes.freezeRows(6);
  if(name==='README')s.getRange('C15').formulas=[['=COUNTIF(REQUIREMENTS!F7:F100,"IMPLEMENTED")']];
}
w.recalculate();
const probe=w.worksheets.getItem('REQUIREMENTS').getRange('F7'), count=w.worksheets.getItem('README').getRange('C15');
assert.equal(count.values[0][0],12);
probe.values=[['PARTIAL']];w.recalculate();assert.equal(count.values[0][0],11);
probe.values=[['IMPLEMENTED']];w.recalculate();assert.equal(count.values[0][0],12);
const file=path.join(root,'outputs/wave-o4b-close-20261204/P&Pmis_Wave_O4B_Maintenance_Work_Management_Traceability.xlsx');
await (await SpreadsheetFile.exportXlsx(w)).save(file);
try {await fs.rename(file+'.inspect.ndjson',path.join(qa,'spreadsheet-export.inspect.ndjson'))} catch(e){if(e.code!=='ENOENT')throw e}
const again=await SpreadsheetFile.importXlsx(await FileBlob.load(file));
assert.equal(again.worksheets.items.length,15);
for(const [name,{headers,rows}] of Object.entries(data)){
  assert.equal(again.worksheets.getItem(name).getRange('B7').values[0][0],rows[0][0]);
  const image=await w.render({sheetName:name,range:'A1:'+String.fromCharCode(65+headers.length)+Math.min(10,rows.length+6),scale:.75,format:'png'});
  await fs.writeFile(path.join(previews,name+'.png'),new Uint8Array(await image.arrayBuffer()));
}
