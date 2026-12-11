from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from hashlib import sha256
import json,sys,datetime
from docx import Document
from openpyxl import load_workbook

q=Path(__file__).resolve().parent
dest=q.parents[2]/"O4B1-auditoria-operativa-1210"
book="PPmis_Control_57_Codigos_Piloto.xlsx"
word="Informe_tecnico_consolidado.docx"
archive="Piloto_Alcance_evidencia.zip"
hasher=lambda p:sha256(p.read_bytes()).hexdigest().upper()
read=lambda f:json.loads(f.read_text(encoding="utf-8-sig"))
b=read(q/"browser.json"); end=read(q/"sql-after.json"); start=read(q/"sql-before.json")
assert {c["control"] for c in b["checks"]}=={"scope-persistence","plan-persistence","scope-reader-edit"}
assert b["checks"][-1]["http"]==403 and end["unchanged"] and end["reader_disabled"] and start==end["after"]
for c in b["checks"][:2]:assert c["initial"]==c["after_reload"]==c["after_menu"]
manifest=read(dest/"Manifiesto.json")
for m in manifest:assert hasher(dest/m["Archivo"])==m["Hash"]
if sys.argv[1]=="build":
    d=Document(dest/word)
    p=next(p for p in d.paragraphs if p.text.startswith("Plantilla de 57 códigos conciliada"))
    assert len(p.runs)==1
    p.runs[0].text="Cierre del piloto: los nueve controles de Scope Items y Plan Items pasaron en el clon. Tras recargar y reabrir por menú, ALC-100 conservó sus 100 m, revisión 1 y línea base 21; los planes 72 y 73 conservaron 60 y 40 m, publicados en versión 2. El lector intentó cambiar la partida a 101 m: la API respondió 403. PostgreSQL confirmó que la partida, la línea base y las asignaciones no cambiaron. Evidencia: carpeta Cierre del ZIP y hoja Ejecuciones. Los otros 55 códigos quedan fuera del piloto."
    d.save(q/word)
    with ZipFile(dest/archive) as src,ZipFile(q/archive,'w',ZIP_DEFLATED) as new:
        idx=json.loads(src.read('indice.json'))
        for rec in idx:
            raw=src.read(rec['ruta']);assert sha256(raw).hexdigest()==rec["sha256"]
            new.writestr(rec['ruta'],raw)
        assert {r['ruta'] for r in idx}==set(src.namelist())-{'indice.json'}
        for fn in ('browser.json','sql-before.json','sql-after.json','scope.png','plan.png','close_scope_checks.cjs'):
            srcfile=(q/fn) if fn!='close_scope_checks.cjs' else q.parent/'checkout/frontend'/fn
            raw=srcfile.read_bytes();name='Cierre/'+fn
            idx.append(dict(id=f'P{len(idx)+1:02}',ruta=name,utc=datetime.datetime.fromtimestamp(srcfile.stat().st_mtime,datetime.timezone.utc).isoformat(),bytes=len(raw),sha256=sha256(raw).hexdigest()))
            new.writestr(name,raw)
        new.writestr('indice.json',json.dumps(idx,ensure_ascii=False,indent=2))
elif sys.argv[1]=='verify':
    old=load_workbook(dest/book);new=load_workbook(q/book)
    assert old.sheetnames==new.sheetnames
    for ori in old:
        nxt=new[ori.title]
        assert ori.freeze_panes==nxt.freeze_panes and ori.data_validations==nxt.data_validations
        for row in ori:
            for cell in row:
                changed=(ori.title=="Pruebas" and cell.coordinate in ("F20","F22")) or (ori.title=="Piloto" and cell.row in (10,11,15) and cell.column in (6,7))
                if not changed: assert cell.value==nxt[cell.coordinate].value,(ori.title,cell.coordinate)
    assert all(new['Piloto'][f'F{i}'].value=='Aprobada' for i in range(8,17))
    assert len({new['Pruebas'][f'B{i}'].value for i in range(8,65)})==57
    assert all(new['Ejecuciones'][f'H{i}'].value.startswith('Cierre/') for i in range(36,40))
    with ZipFile(q/archive) as z:
        assert z.testzip() is None
        for r in json.loads(z.read('indice.json')):assert sha256(z.read(r['ruta'])).hexdigest()==r['sha256']
    for m in manifest:
        if (q/m['Archivo']).is_file():m['Hash']=hasher(q/m['Archivo'])
    (q/'Manifiesto.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf-8')
    print('57 códigos, 9/9 controles, fuentes y validaciones verificadas.')
