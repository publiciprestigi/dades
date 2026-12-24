#!/usr/bin/env python3
"""Check that rc5 preserves rc4 data, order and URLs without repeating the URLs in rows."""
import csv, hashlib, io, json, sys
from pathlib import Path
from zipfile import ZipFile

old, new = map(Path, sys.argv[1:3])
def cell(v):
    if v is None: return ""
    if isinstance(v, (bool, list,dict)): return json.dumps(v,ensure_ascii=False,separators=(",",":"))
    return str(v)
for lang in ("ca","es"):
    ca = lang == "ca"
    s4 = f"-1965-2025-v1.3-rc4-{lang}"
    s5 = s4.replace("-rc4-","-rc5-")
    cat = "cataleg" if ca else "catalogo"
    cs = "conjunts" if ca else "conjuntos"
    keys = "camps" if ca else "campos"
    doc = "documentacio" if ca else "documentacion"
    ukey = "url_estudi" if ca else "url_estudio"
    vkey = "versio_estudi" if ca else "version_estudio"
    r4 = json.loads((old/(cat+s4+".json")).read_text())
    r5 = json.loads((new/(cat+s5+".json")).read_text())
    assert len(r4[cs]) == len(r5[cs]) == 30
    rows = checked = 0
    with ZipFile(new/("publiciprestigi-dades"+s5+".zip")) as z:
        prefix = "publiciprestigi-dades"+s5+"/"
        assert z.testzip() is None and len(z.namelist()) == 64
        sums = z.read(prefix+"SHA256SUMS"+s5+".txt").decode().splitlines()
        assert len(sums)==63
        for line in sums:
            sha, name = line.split("  ",1)
            assert hashlib.sha256(z.read(prefix+name)).hexdigest()==sha
            assert z.read(prefix+name)==(new/Path(name).name).read_bytes()
        for d4,d5 in zip(r4[cs],r5[cs]):
            assert d4["id"]==d5["id"] and d4[ukey]==d5[ukey]
            assert [k for k in d4[keys] if k!=ukey]==d5[keys]
            assert prefix+d5[doc] in z.namelist()
            dictionary = z.read(prefix+d5[doc]).decode()
            stem = Path(d5["csv"]).name.removesuffix(s5+".csv")
            assert dictionary.count(f"{stem} — {d5[ukey]}")==1
            a=json.loads((old/Path(d4["json"]).name).read_text())
            b=json.loads((new/Path(d5["json"]).name).read_text())
            assert len(a)==len(b)
            for x,y in zip(a,b):
                assert list(y)==d5[keys] and ukey not in y
                assert y[vkey]=="v1.3-rc5"
                assert all(x[k]==v for k,v in y.items() if k!=vkey), d5["id"]
                checked+=len(y)-1
                rows+=1
            csvrows=list(csv.reader(io.StringIO((new/Path(d5["csv"]).name).read_text(encoding="utf-8-sig"),newline="")))
            assert csvrows==[d5[keys]]+[[cell(x[k]) for k in d5[keys]] for x in b]
    print(lang, "rows",rows,"removed repeated URLs",rows,"retained unchanged cells",checked,"datasets",len(r5[cs]))
