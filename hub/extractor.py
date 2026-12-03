"""Static document extraction in a bounded child with no inherited application secrets."""
import io
import json
import os
import sys
import zipfile
import xml.etree.ElementTree as ET

def extract(data,ext):
    if ext in {"txt","md","json"}:
        text=data.decode("utf-8-sig")
        if "\x00" in text:raise ValueError("binary_text")
        if ext=="json":
            parsed=json.loads(text)
            def depth(value,n=0):
                if n>15:raise ValueError("json_depth")
                if isinstance(value,dict):
                    if len(value)>1000:raise ValueError("json_size")
                    for v in value.values():depth(v,n+1)
                if isinstance(value,list):
                    if len(value)>1000:raise ValueError("json_size")
                    for v in value:depth(v,n+1)
            depth(parsed)
    elif ext=="docx":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members=archive.infolist()
            if len(members)>200 or sum(x.file_size for x in members)>8*1024*1024:raise ValueError("archive_limit")
            for part in members:
                if part.filename.startswith("/") or ".." in part.filename.split("/") or any(x in part.filename.lower() for x in ["vbaproject","embeddings/","activex/"]):raise ValueError("active_document")
                if part.file_size>max(1,part.compress_size)*100:raise ValueError("archive_ratio")
                if part.filename.endswith((".xml",".rels")):
                    raw=archive.read(part)
                    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("xml_entity")
                    node=ET.fromstring(raw)
                    if any(str(x.attrib.get("TargetMode","")).lower()=="external" for x in node.iter()):raise ValueError("external_relationship")
            node=ET.fromstring(archive.read("word/document.xml"))
            text="\n".join("".join(p.itertext()) for p in node.iter() if p.tag.endswith("}p"))
    elif ext=="pdf":
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data),strict=True)
        if reader.is_encrypted or len(reader.pages)>30:raise ValueError("pdf_limit")
        seen=set()
        def inspect(value,depth=0):
            if depth>20 or len(seen)>15000:raise ValueError("pdf_structure")
            if hasattr(value,"get_object"):value=value.get_object()
            if id(value) in seen:return
            seen.add(id(value))
            if isinstance(value,dict):
                if set(map(str,value)) & {"/JS","/JavaScript","/OpenAction","/AA","/Launch","/EmbeddedFiles","/XFA"}:raise ValueError("active_pdf")
                for val in value.values():inspect(val,depth+1)
            elif isinstance(value,list):
                for val in value:inspect(val,depth+1)
        inspect(reader.trailer)
        text="\n".join(page.extract_text() or "" for page in reader.pages)
    else:raise ValueError("unsupported_type")
    if len(text)>120000 or not text.strip():raise ValueError("text_limit")
    return text

if __name__=="__main__":
    if os.name=="posix":
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(128*1024*1024,128*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU,(3,3))
        resource.setrlimit(resource.RLIMIT_FSIZE,(1024*1024,1024*1024))
    data=sys.stdin.buffer.read(2*1024*1024+1)
    try:
        if len(data)>2*1024*1024:raise ValueError("file_limit")
        print(json.dumps({"text":extract(data,sys.argv[1])},ensure_ascii=False))
    except Exception:
        print(json.dumps({"error":"quarantine"}));sys.exit(1)
