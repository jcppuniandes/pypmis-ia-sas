"""Rasterize each delivered PDF page; assemble QA previews without changing deliverables."""
from PIL import Image,ImageOps,ImageDraw
import pypdfium2 as pdfium
from common import QA,OUT

def contact(pairs,key,cols,size):
    w,h=size
    sheet=Image.new("RGB",(cols*w,((len(pairs)+cols-1)//cols)*h),"#d8dee1")
    draw=ImageDraw.Draw(sheet)
    for i,(name,image) in enumerate(pairs):
        x,y=(i%cols)*w,(i//cols)*h
        tile=ImageOps.contain(image,(w-10,h-22))
        sheet.paste(tile,(x+5,y+16));draw.text((x+5,y+1),name,fill="black")
    sheet.save(QA/"release"/(key+".png"))

if __name__=="__main__":
    pdf=pdfium.PdfDocument(str(next(OUT.glob("*.pdf"))))
    pages=[]
    for n,p in enumerate(pdf,1):
        image=p.render(scale=1.4).to_pil().convert("RGB")
        image.save(QA/"release"/f"report-page-{n:02}.png")
        pages.append((str(n),image))
    contact(pages,"report-review",3,(270,355))
    contact([(p.stem,Image.open(p).convert("RGB")) for p in sorted((QA/"release/matrix-previews").glob("*.png"))],
            "matrix-review",3,(460,170))
    print(f"{len(pdf)} pages")
