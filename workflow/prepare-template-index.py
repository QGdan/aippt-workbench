"""Prepare a streaming template/preview manifest on a workstation or cloud processing node."""
from pathlib import Path
import argparse,base64,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.template_inventory import local_inventory,quark_inventory,pair_inventory


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True);source.add_argument('--directory');source.add_argument('--quark-artifact')
    parser.add_argument('--out',required=True);parser.add_argument('--embed-previews',action='store_true',help='Embed compressed previews when exporting from a cloud node; never embeds PPT files')
    args=parser.parse_args()
    if args.directory:items=local_inventory(args.directory)
    else:
        with Path(args.quark_artifact).open(encoding='utf-8-sig') as file:rows=[json.loads(line) for line in file if line.strip()]
        items=quark_inventory(rows)
    output=Path(args.out);output.parent.mkdir(parents=True,exist_ok=True);count=matched=0
    with output.open('w',encoding='utf-8',newline='\n') as destination:
        for record in pair_inventory(items):
            if args.embed_previews and record.get('previewFile'):
                from io import BytesIO
                from PIL import Image,ImageOps
                with Image.open(record.pop('previewFile')) as image:
                    image=ImageOps.exif_transpose(image).convert('RGB');image.thumbnail((1600,1600));buffer=BytesIO();image.save(buffer,'JPEG',quality=84)
                record['previewData']=base64.b64encode(buffer.getvalue()).decode()
            destination.write(json.dumps(record,ensure_ascii=False)+'\n');count+=1;matched+=bool(record['pptRef'])
    print(json.dumps(dict(status='prepared',records=count,matched=matched,unmatched=count-matched,output=str(output),pptFilesRead=0),ensure_ascii=False))


if __name__=='__main__':main()
