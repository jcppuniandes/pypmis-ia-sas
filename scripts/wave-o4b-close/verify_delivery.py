"""Cross-check the delivered Office files and emit an external hash manifest."""
import json
from datetime import datetime, UTC
from zipfile import ZipFile
from lxml import etree
from openpyxl import load_workbook
from pypdf import PdfReader
from common import OUT,QA,ROOT,assert_freeze,sha,protected

def main():
    candidate=QA/"release/pagination-1206/freeze.json"
    assert_freeze(candidate)
    xlsx=next(OUT.glob("*.xlsx")); docx=next(OUT.glob("*.docx")); pdf=next(OUT.glob("*.pdf"))
    source=next((ROOT/"outputs/wave-o4b-maintenance-management-20261129").glob("*.docx"))
    ns={"w":"http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    def paragraphs(p):
        with ZipFile(p) as ar:
            el=etree.fromstring(ar.read("word/document.xml"))
            return ["".join(x.itertext()) for x in el.xpath("//w:body//w:t",namespaces=ns)]
    history=paragraphs(source); current=paragraphs(docx)
    assert current[:len(history)]==history
    assert any("WAVE_O4B_RELEASE_BLOCKED" in p for p in current[len(history):])
    data=json.loads((QA/"release/matrix-close.json").read_text("utf-8"))
    wb=load_workbook(xlsx,read_only=True,data_only=True)
    assert wb.sheetnames==list(data) and len(data)==15
    for name,s in data.items():
        sheet=wb[name]
        actual=list(sheet.iter_rows(min_row=7,max_row=6+len(s["rows"]),min_col=2,max_col=1+len(s["headers"]),values_only=True))
        for i,(row,expected) in enumerate(zip(actual,s["rows"],strict=True)):
            if name=="README" and i==8:
                assert row[1]==12,row
            else:
                assert list(row)==expected,(name,i,row,expected)
    assert any("WAVE_O4B_RELEASE_BLOCKED" in p.extract_text() for p in PdfReader(pdf).pages)
    release={"decision":"WAVE_O4B_RELEASE_BLOCKED","generated_utc":datetime.now(UTC).isoformat(),
             "deliverables":{p.name:sha(p) for p in (docx,pdf,xlsx)},
             "original_text_verified":True,"original_docx_sha256":sha(source),"protected_deltas":protected(),
             "freeze_sha256":sha(candidate),"validated_sheet_count":len(data),
             "tools_at_delivery":{p.name:sha(p) for p in sorted((ROOT/"scripts/wave-o4b-close").iterdir()) if p.is_file()},
             "evidence_files":len(data["EVIDENCE_MANIFEST"]["rows"])}
    (QA/"release/delivery-verification.json").write_text(json.dumps(release,indent=2),encoding="utf-8")
    print(json.dumps(release["deliverables"],indent=2))

if __name__=="__main__":
    main()
