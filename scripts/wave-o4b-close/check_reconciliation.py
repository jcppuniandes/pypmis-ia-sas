"""Validate the saved, versioned handoff independently from its authors."""
import json
from datetime import UTC, datetime
from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader
from reconciliation import DELIVERY, FREEZE, OUT, QA, read, sha


def main():
    decision=read(FREEZE/"decision.json")
    paths=list(DELIVERY.glob("*"))
    word, excel, pdf=(next(p for p in paths if p.suffix==ext) for ext in (".docx",".xlsx",".pdf"))
    assert decision["decision"] in " ".join(p.text for p in Document(word).paragraphs)
    pdf_text="".join(p.extract_text() for p in PdfReader(pdf).pages)
    assert decision["decision"] in "".join(pdf_text.split())
    old=load_workbook(next(OUT.glob("*.xlsx")),read_only=True)
    new=load_workbook(excel,read_only=True)
    assert new.sheetnames==old.sheetnames and len(old.sheetnames)==15
    impacted={"README","REQUIREMENTS","RELEASE_CRITERIA","DEFECTS","TESTS","EVIDENCE_MANIFEST"}
    for tab in set(old.sheetnames)-impacted:
        assert list(old[tab].values)==list(new[tab].values),tab
    for tab in ("TESTS","EVIDENCE_MANIFEST"):
        original=list(old[tab].values)
        assert list(new[tab].values)[:len(original)]==original,tab
    cached=load_workbook(excel,read_only=True,data_only=True)
    assert cached["README"]["C8"].value==decision["decision"]
    assert cached["README"]["C15"].value==12
    assert new["README"]["C15"].value==old["README"]["C15"].value
    if decision["resolved"]:
        assert all(cached["RELEASE_CRITERIA"][f"C{n}"].value=="PASS" for n in range(7,13))
    proof={"checked_utc":datetime.now(UTC).isoformat(),"decision":decision["decision"],
           "docx_pages_via_pdf":len(PdfReader(pdf).pages),"sheets":len(new.sheetnames),
           "files":{p.name:sha(p) for p in (word,excel,pdf)}}
    (FREEZE/"delivery.json").write_text(json.dumps(proof,indent=2),encoding="utf8")
    print(json.dumps(proof,indent=2))


if __name__=="__main__":
    main()
