#!/usr/bin/env python3
"""Compare rc3 and rc4 exports (including all localized strings and row order)."""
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
    suffix3 = f"-1965-2025-v1.3-rc3-{lang}"
    suffix4 = suffix3.replace("-rc3-","-rc4-")
    cat = "cataleg" if ca else "catalogo"
    cs = "conjunts" if ca else "conjuntos"
    keys = "camps" if ca else "campos"
    doc = "documentacio" if ca else "documentacion"
    r3 = json.loads((old/(cat+suffix3+".json")).read_text())
    r4 = json.loads((new/(cat+suffix4+".json")).read_text())
    assert len(r3[cs]) == len(r4[cs]) == 30
    removed = rows = checked = 0
    with ZipFile(new/("publiciprestigi-dades"+suffix4+".zip")) as z:
        prefix = "publiciprestigi-dades"+suffix4+"/"
        assert z.testzip() is None and len(z.namelist()) == 64
        sums = z.read(prefix+"SHA256SUMS"+suffix4+".txt").decode().splitlines()
        assert len(sums)==63
        for line in sums:
            sha, name = line.split("  ",1)
            assert hashlib.sha256(z.read(prefix+name)).hexdigest()==sha
            assert z.read(prefix+name)==(new/Path(name).name).read_bytes()
        for d3,d4 in zip(r3[cs],r4[cs]):
            assert d3["id"]==d4["id"]
            assert prefix+d4[doc] in z.namelist()
            a=json.loads((old/Path(d3["json"]).name).read_text())
            b=json.loads((new/Path(d4["json"]).name).read_text())
            assert len(a)==len(b)
            expected_drop={"projecte","revisio_exportacio","idioma"} if ca else {"proyecto","revision_exportacion","idioma"}
            stem=d3["id"].split("/")[1]
            if stem in ("top100","rankings-decada") or stem.startswith("ranking-"):
                expected_drop |= {"mercat_estimat","quota_estimat","penetracio_estimat"} if ca else {"mercado_estimado","cuota_estimada","penetracion_estimada"}
            assert set(d3[keys])-set(d4[keys])==expected_drop,d3["id"]
            ukey="url_estudi" if ca else "url_estudio"
            assert [k for k in d3[keys] if k not in expected_drop]+[ukey]==d4[keys]
            assert d4[ukey].startswith(r4["url_edicio" if ca else "url_edicion"])
            assert ".html#" in d4[ukey]
            vkey="versio_estudi" if ca else "version_estudio"
            for x,y in zip(a,b):
                assert list(y)==d4[keys]
                assert y[vkey]=="v1.3-rc4"
                assert y[ukey]==d4[ukey]
                assert all(x[k]==v for k,v in y.items() if k not in (vkey,ukey)), d3["id"]
                checked+=len(y)-2
                rows+=1
                removed+=len(expected_drop)
            csvrows=list(csv.reader(io.StringIO((new/Path(d4["csv"]).name).read_text(encoding="utf-8-sig"),newline="")))
            assert csvrows==[d4[keys]]+[[cell(x[k]) for k in d4[keys]] for x in b]
    print(lang, "rows",rows,"removed cells",removed,"retained unchanged cells",checked,"datasets",len(r4[cs]))
