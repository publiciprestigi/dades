#!/usr/bin/env python3
"""Export localized, edition-stamped CSV, JSON, catalogues and ZIPs from one validated source."""
import argparse
import csv
import hashlib
import io
import json
import re
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from collections import Counter

KEY_ES = dict(
    any="anio", any_edicio="anio_edicion", any_estrena="anio_estreno",
    any_estrena_es="anio_estreno_es", any_referencia="anio_referencia",
    centenari="centenario", decada_edicio="decada_edicion", decada_estrena="decada_estreno",
    direccio="direccion", edicio_provisional="edicion_provisional",
    espectadors="espectadores", espectadors_addicionals="espectadores_adicionales",
    espectadors_anuals_sgae="espectadores_anuales_sgae", espectadors_es="espectadores_es",
    espectadors_tancament="espectadores_cierre", espectadors_top100="espectadores_top100",
    espectadors_total="espectadores_total", estat_poblacio="estado_poblacion",
    films_addicionals="peliculas_adicionales", films_premiats="peliculas_premiadas",
    films_top100="peliculas_top100", filtre="filtro", font="fuente",
    font_espectadors="fuente_espectadores", font_mercat="fuente_mercado",
    font_ordenacio="fuente_ordenacion", font_poblacio="fuente_poblacion",
    institucio="institucion", llargmetratges="largometrajes",
    mercat_estimat="mercado_estimado", mercat_milions="mercado_millones",
    n_films_top100="n_peliculas_top100", n_films_total="n_peliculas_total",
    penetracio="penetracion", penetracio_estimat="penetracion_estimada",
    periode_fi="periodo_fin", periode_inici="periodo_inicio",
    persona_ids_professional="persona_ids_profesional", poblacio_milions="poblacion_millones",
    posicio="posicion", posicio_babelia="posicion_babelia", posicio_caiman="posicion_caiman",
    posicio_decada="posicion_decada", posicio_historica="posicion_historica",
    posicio_top100="posicion_top100", posicio_total="posicion_total",
    premi="premio", premiat="premiado", presencies="presencias", professional="profesional",
    quota="cuota", quota_estimat="cuota_estimada",
    reconeixement="reconocimiento", reconeixement_detall="reconocimiento_detalle",
    referencia_professional_id="referencia_profesional_id", seccio="seccion",
    tipus="tipo", titol="titulo"
)
for institute in ("oscar", "cannes", "venecia", "berlin", "sant_sebastia"):
    es = "san_sebastian" if institute == "sant_sebastia" else institute
    for ca, es_suffix in (("film_ids","film_ids"), ("premiats","premiados"), ("presencies","presencias")):
        KEY_ES[f"{institute}_{ca}"] = f"{es}_{es_suffix}"
for same in ("babelia", "caiman", "corpus_principal", "decada", "festival",
             "film_id", "iic", "nota", "origen", "persona_ids", "procedencia",
             "provisional", "ranking", "top100", "zona"):
    KEY_ES[same] = same

PAIRED = {"premi", "nota", "reconeixement", "reconeixement_detall"}
PAIRED_ES = {x + "_es" for x in PAIRED}
CATEGORIES = {
    "estat_poblacio": {"DOCUMENTAT_INE":"DOCUMENTADO_INE",
                        "RECONSTRUCCIO_ACADEMICA_HOMOGENIA":"RECONSTRUCCION_ACADEMICA_HOMOGENEA"},
    "festival": {"Berlín":"Berlín", "Cannes":"Cannes", "Sant Sebastià":"San Sebastián", "Venècia":"Venecia"},
    "ranking": {"mes_premiats":"mas_premiados", "mes_seleccionats":"mas_seleccionados"},
    "filtre": {"berlin":"berlin", "cannes":"cannes", "cannes_venecia_berlin":"cannes_venecia_berlin",
               "festivals":"festivales", "oscar":"oscar", "oscar_festivals":"oscar_festivales",
               "sant_sebastia":"san_sebastian", "tots":"todos", "venecia":"venecia"},
    "seccio": {"competicio_oficial":"competicion_oficial", "edicio_sense_competicio":"edicion_sin_competicion",
               "fora_competicio":"fuera_competicion"},
    "tipus": {"film":"pelicula", "premi_public":"premio_publico", "professional":"profesional", "trajectoria":"trayectoria"},
    "zona": {"autor_industrial":"autor_industrial", "generacio_actual":"generacion_actual",
             "nucli_central":"nucleo_central", "popular":"popular", "radical":"radical"},
    "procedencia": {"Recerca complementària provisional":"Investigación complementaria provisional",
                    "Top 20 per dècada":"Top 20 por década"},
    "font_ordenacio": {"ICAA, acumulats disponibles":"ICAA, acumulados disponibles",
                      "SGAE 2021–2026, sumes observades":"SGAE 2021–2026, sumas observadas"},
}
for key in ("centenari", "caiman", "babelia"):
    CATEGORIES[key] = {"absent":"ausente", "fora_abast":"fuera_alcance", "present":"presente"}

STEMS_ES = {
    "mercat-poblacio":"mercado-poblacion", "rankings-decada":"rankings-decada",
    "directors-espectadors":"directores-espectadores", "espanyol-estranger":"espanol-extranjero",
    "liders-any-estrena":"lideres-anio-estreno", "festivals":"festivales", "sant-sebastia":"san-sebastian",
    "premiats-decada":"premiados-decada", "academies":"academias",
    "directors-reconeixements":"directores-reconocimientos", "produccio":"produccion",
    "generacio-actual":"generacion-actual", "mercat-poblacio-franca":"mercado-poblacion-francia",
    "top100":"top100", "cannes":"cannes", "venecia":"venecia", "berlin":"berlin",
    "oscar":"oscar", "efa":"efa", "autor-industrial":"autor-industrial",
    "bunuel-berlanga-bardem":"bunuel-berlanga-bardem", "mapa-canon":"mapa-canon",
    "saura-almodovar":"saura-almodovar",
}
for decade in ("60s","70s","80s","90s","2000s","2010s","2020s"):
    STEMS_ES["ranking-" + decade] = "ranking-" + decade
FOLDER_ES = {"I-public":"I-publico", "II-prestigi":"II-prestigio", "III-analisi":"III-analisis"}

# Documentary reference wording can be localized, while source codes, numbers,
# URLs, the official names of sources and original film/person identifiers remain intact.
FONT_WORDS = {
    "Anuaris":"Anuarios", "Anuari":"Anuario", "taules":"tablas", "taula":"tabla",
    "nacionals":"nacionales", "major recaptació":"mayor recaudación",
    "Catàleg":"Catálogo", "primera estrena":"primer estreno", "fitxa":"ficha", "Fitxa":"Ficha",
    "amb data de reestrena":"con fecha de reestreno", "expedient":"expediente",
    "resultat indexat":"resultado indexado", "posició":"posición", "també":"también",
    "acumulat":"acumulado", "no utilitzat":"no utilizado",
    "Suma de treball dels expedients":"Suma de trabajo de los expedientes", " i ":" y ",
}
ANALYSIS_RECOGNITION = {
    "Berlín":"Berlín", "Cannes":"Cannes", "Cannes ★":"Cannes ★", "EFA":"EFA", "EFA ★":"EFA ★",
    "Oscar · EFA":"Oscar · EFA", "Oscar · EFA ★ · Venècia (clausura)":"Oscar · EFA ★ · Venecia (clausura)",
    "Oscar ★":"Oscar ★", "Sant Sebastià":"San Sebastián",
    "Sant Sebastià (inauguració, fora de concurs)":"San Sebastián (inauguración, fuera de concurso)",
    "Sant Sebastià ★":"San Sebastián ★", "Venècia":"Venecia", "Venècia ★":"Venecia ★",
    "Venècia ★ · Oscar ★ · EFA ★":"Venecia ★ · Oscar ★ · EFA ★",
}

def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")

def sha(b):
    return hashlib.sha256(b).hexdigest()

def localized_font(v):
    if v.startswith("produccio-es-"):
        return v
    # Longest first avoids replacing the stem of "expedients".
    for a, b in sorted(FONT_WORDS.items(), key=lambda ab: -len(ab[0])):
        v = v.replace(a, b)
    return v

def row_localized(row, lang, metadata):
    out = {}
    for key, value in row.items():
        if key in PAIRED_ES:
            assert key[:-3] in row
            continue
        if lang == "es":
            newkey = KEY_ES[key]  # unknown schema fails rather than silently mixing languages
            if key + "_es" in row and key in PAIRED:
                translated = row[key + "_es"]
                assert (value is None) == (translated is None), (key, value, translated)
                value = translated
            elif value is not None and key in CATEGORIES:
                value = CATEGORIES[key][value]
            elif value is not None and key == "font":
                value = localized_font(value)
            elif value is not None and key == "reconeixement":
                value = ANALYSIS_RECOGNITION[value]
        else:
            newkey = key
        assert newkey not in out
        out[newkey] = value
    assert not set(out) & set(metadata)
    out.update(metadata)
    return out

def cell(v):
    if v is None:
        return ""
    if isinstance(v, (bool, list, dict)):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return str(v)

def csv_bytes(rows):
    fields = list(rows[0])
    assert all(list(row) == fields for row in rows)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(fields)
    writer.writerows([cell(row[key]) for key in fields] for row in rows)
    data = buffer.getvalue().encode("utf-8-sig")
    assert list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""))) == [fields] + [
        [cell(row[k]) for k in fields] for row in rows]
    return data

def translate_identifiers(text):
    # Docs use identifiers in table cells and inline prose. Avoid substitutions
    # inside source codes/URLs or operational filenames.
    mapping = {k:v for k,v in KEY_ES.items() if k != v}
    mapping.update({k:v for values in CATEGORIES.values() for k,v in values.items()
                    if k != v and " " not in k and k not in ("film", "professional")})
    mapping.update(STEMS_ES)
    mapping.update(FOLDER_ES)
    mapping.update({"_presencies":"_presencias", "_premiats":"_premiados", "_film_ids":"_film_ids",
                    "produccio":"produccion"})
    # Match longer tokens first; source identifiers containing a hyphen are preserved.
    pattern = re.compile(r"(?<![\w/.-])(" + "|".join(re.escape(k) for k in sorted(mapping,key=len,reverse=True)) + r")(?![\w/-])")
    text = pattern.sub(lambda m: mapping[m.group(1)], text)
    # Source-key tables and inline code stay stable (no partial word replacements).
    return text.replace("[institucion]_presencies", "[institucion]_presencias").replace(
        "[institucion]_premiats", "[institucion]_premiados").replace(
        "| tipo | texto | film:", "| tipo | texto | pelicula:").replace(
        "professional: reconocimientos", "profesional: reconocimientos")

def stamp_doc(text, meta_description):
    first, rest = text.split("\n", 1)
    return first + "\n\n" + meta_description + "\n" + rest

def doc_localized(text, lang, meta_description):
    if lang == "ca":
        text = text.replace("premi / premi_es", "premi").replace("nota / nota_es", "nota")
        text = text.replace("reconeixement / reconeixement_es", "reconeixement").replace(
            "reconeixement_detall, reconeixement_detall_es", "reconeixement_detall")
        text = text.replace("CA/ES", "en català").replace(
            "Al camp `reconeixement_detall_es`, en canvi, `_es` designa la traducció castellana. ", "")
        text = text.replace("Quan no consta una traducció a la font, es conserva el literal disponible.", "")
    else:
        text = text.replace("premi / premi_es", "premi").replace("nota / nota_es", "nota")
        text = text.replace("reconeixement / reconeixement_es", "reconeixement").replace(
            "reconeixement_detall, reconeixement_detall_es", "reconeixement_detall")
        text = text.replace("CA/ES", "en castellano").replace(
            "En `reconeixement_detall_es`, en cambio, `_es` designa la traducción al castellano. ", "")
        text = text.replace("Cuando no consta traducción en la fuente, se conserva el literal disponible.", "")
        text = translate_identifiers(text)
        text = text.replace("Sant Sebastià", "San Sebastián").replace("Venècia", "Venecia")
    return stamp_doc(text, meta_description)

def plain_text(text):
    """Render the editorial Markdown as readable UTF-8 plain text, retaining links."""
    def inline(line):
        line = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", line)
        line = re.sub(r"\*\*([^*]+)\*\*", r"\1", line)
        line = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", line)
        line = re.sub(r"`([^`]+)`", r"\1", line)
        return line.rstrip()
    lines = []
    for line in text.splitlines():
        if line.startswith("|") and line.rstrip().endswith("|"):
            cells = [x.strip() for x in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                continue
            lines.append(" · ".join(inline(c) for c in cells))
        elif re.match(r"^#{1,6} ", line):
            title = inline(re.sub(r"^#{1,6} ", "", line))
            lines.extend([title, ("=" if line.startswith("# ") else "-") * len(title)])
        else:
            lines.append(inline(line))
    return "\n".join(lines).strip() + "\n"

def methodology(lang):
    if lang == "ca":
        return ("\n\n## Metodologia de l'estudi\n\n"
                "Per consultar les fonts, els criteris de selecció i el tractament de les dades:\n\n"
                "- Part I — Públic: [Fonts i eines](https://publiciprestigi.com/part-i.html#metodologia).\n"
                "- Part II — Prestigi: [Dades i criteri](https://publiciprestigi.com/part-ii.html#metodologia).\n")
    return ("\n\n## Metodología del estudio\n\n"
            "Para consultar las fuentes, los criterios de selección y el tratamiento de los datos:\n\n"
            "- Parte I — Público: [Fuentes y herramientas](https://publiciprestigi.com/es/part-i.html#metodologia).\n"
            "- Parte II — Prestigio: [Datos y criterio](https://publiciprestigi.com/es/part-ii.html#metodologia).\n")

def build(source, target, revision):
    with ZipFile(source) as z:
        assert z.testzip() is None
        prefix = z.namelist()[0].split("/")[0] + "/"
        assert all(n.startswith(prefix) for n in z.namelist())
        raw = {n[len(prefix):]: z.read(n) for n in z.namelist() if not n.endswith("/")}
    sums = dict((line.split("  ",1)[1],line.split("  ",1)[0]) for line in raw["SHA256SUMS.txt"].decode().splitlines())
    assert set(sums) == set(raw) - {"SHA256SUMS.txt"}
    assert all(sha(raw[n]) == h for n,h in sums.items())
    cat = json.loads(raw["cataleg.json"])
    edition, version = cat["edicio"], cat["versio"]
    slug = edition.replace("–","-")
    version_label = "v" + version + ("-" + revision if revision else "")
    target.mkdir(parents=True, exist_ok=True)
    # Separate directories for every language; no overwriting any previous release.
    all_assets = {}
    stats = {}
    for lang in ("ca","es"):
        ca = lang == "ca"
        suffix = f"-{slug}-{version_label}-{lang}"
        files = {}
        meta = ({"projecte":"Públic i Prestigi","edicio_estudi":edition,"versio_estudi":version,
                 "revisio_exportacio":revision or "definitiva","idioma":lang} if ca else
                {"proyecto":"Públic i Prestigi","edicion_estudio":edition,"version_estudio":version,
                 "revision_exportacion":revision or "definitiva","idioma":lang})
        docfolder = "documentacio" if ca else "documentacion"
        dictnames = {part: f"{docfolder}/" + ("diccionari-" if ca else "diccionario-") +
                     (part if ca else {"public":"publico","prestigi":"prestigio","analisi":"analisis"}[part]) + suffix + ".txt"
                     for part in ("public","prestigi","analisi")}
        fontname = f"{docfolder}/" + ("fonts-i-reutilitzacio" if ca else "fuentes-y-reutilizacion") + suffix + ".txt"
        catname = ("cataleg" if ca else "catalogo") + suffix + ".json"
        readmename = "README" + suffix + ".txt"
        sumname = "SHA256SUMS" + suffix + ".txt"
        datasets = []
        invariants = 0
        for d in cat["conjunts"]:
            folder, stem = d["id"].split("/")
            f = folder if ca else FOLDER_ES[folder]
            s = stem if ca else STEMS_ES[stem]
            stempath = f + "/" + s + suffix
            original = json.loads(raw[d["json"]])
            # Ensure the input CSV and JSON represent the same original values.
            expected_csv = [list(original[0])] + [[cell(row[k]) for k in original[0]] for row in original]
            assert list(csv.reader(io.StringIO(raw[d["csv"]].decode("utf-8-sig"), newline=""))) == expected_csv, d["id"]
            localized = [row_localized(row,lang,meta) for row in original]
            assert len(localized) == d["registres"]
            for orig, transformed in zip(original, localized):
                for k,v in orig.items():
                    if k in PAIRED_ES or k in CATEGORIES or k in PAIRED or k == "font":
                        continue
                    assert transformed[k if ca else KEY_ES[k]] == v, (d["id"],k)
                    invariants += 1
                assert all(transformed[k] == v for k,v in meta.items())
            csvpath, jsonpath = stempath + ".csv", stempath + ".json"
            files[csvpath] = csv_bytes(localized)
            files[jsonpath] = json_bytes(localized)
            assert json.loads(files[jsonpath]) == localized
            part = {"I-public":"public","II-prestigi":"prestigi","III-analisi":"analisi"}[folder]
            if ca:
                datasets.append({"id":d["id"],"titol":d["titol_ca"],"registres":d["registres"],
                                 "csv":csvpath,"json":jsonpath,"camps":list(localized[0]),
                                 "fonts":d["fonts"],"documentacio":dictnames[part],
                                 "estat_reutilitzacio":d["estat_reutilitzacio"],"unitat":d["unitat_ca"]})
            else:
                datasets.append({"id":d["id"],"titulo":d["titol_es"],"registros":d["registres"],
                                 "csv":csvpath,"json":jsonpath,"campos":list(localized[0]),
                                 "fuentes":d["fonts"],"documentacion":dictnames[part],
                                 "estado_reutilizacion":{"condicions_font_aplicables":"condiciones_fuente_aplicables",
                                                       "atribucio_i_condicions_fonts":"atribucion_y_condiciones_fuentes"}.get(d["estat_reutilitzacio"],d["estat_reutilitzacio"]),
                                 "unidad":d["unitat_es"]})
        assert len(datasets) == len(cat["conjunts"]) and len(files) == 2*len(datasets)
        licence = cat["llicencia_aportacions_propies"]
        if ca:
            catalogue = {"projecte":cat["projecte"],"edicio":edition,"versio":version,
                         "revisio_exportacio":revision or "definitiva","idioma":lang,
                         "estat":"versio_de_prova" if revision else "definitiva",
                         "data_preparacio":cat["data_preparacio"],"web":cat["web"],"credit":cat["credit"],
                         "formats":cat["formats"],"nota":cat["nota_ca"].replace("documentacio/fonts-i-reutilitzacio-ca.md",fontname),
                         "conjunts":datasets,
                         "llicencia_aportacions_propies":{"identificador":licence["identificador"],"url":licence["url"],"abast":licence["abast_ca"]}}
            metadoc = (f"*Edició {edition} · {version_label} · català.*\n\n"
                       "Tots els registres inclouen cinc camps de procedència: "
                       "`projecte`, `edicio_estudi`, `versio_estudi`, `revisio_exportacio` i `idioma`. "
                       "Els identificadors de conjunts (camp `id` del catàleg), films, persones, xifres i codis de fonts són comuns a CA i ES. "
                       "Els camps de text amb traducció es lliuren en la llengua del fitxer.")
        else:
            catalogue = {"proyecto":cat["projecte"],"edicion":edition,"version":version,
                         "revision_exportacion":revision or "definitiva","idioma":lang,
                         "estado":"version_de_prueba" if revision else "definitiva",
                         "fecha_preparacion":cat["data_preparacio"],"web":cat["web"],"creditos":cat["credit"],
                         "formatos":{"CSV":"UTF-8 BOM, coma, CRLF; nulo vacío; listas/objetos codificados como JSON",
                                     "JSON":"UTF-8, array de registros con campos tipados y null"},
                         "nota":cat["nota_es"].replace("documentacio/fonts-i-reutilitzacio-es.md",fontname),
                         "conjuntos":datasets,
                         "licencia_aportaciones_propias":{"identificador":licence["identificador"],"url":licence["url"],"alcance":licence["abast_es"]}}
            metadoc = (f"*Edición {edition} · {version_label} · castellano.*\n\n"
                       "Todos los registros incluyen cinco campos de procedencia: "
                       "`proyecto`, `edicion_estudio`, `version_estudio`, `revision_exportacion` e `idioma`. "
                       "Los identificadores de conjuntos (campo `id` del catálogo), películas, personas, las cifras y los códigos de fuentes son comunes a CA y ES. "
                       "Los campos de texto con traducción se entregan en la lengua del archivo.")
        files[catname] = json_bytes(catalogue)
        for part,path in dictnames.items():
            contents = raw[f"documentacio/diccionari-{part}-{lang}.md"].decode()
            files[path] = plain_text(doc_localized(contents,lang,metadoc)).encode("utf-8")
        ftext = raw[f"documentacio/fonts-i-reutilitzacio-{lang}.md"].decode()
        files[fontname] = plain_text(stamp_doc(ftext,metadoc) + methodology(lang)).encode("utf-8")
        readme = raw[f"README-{lang}.md"].decode()
        # Preserve the approved source and licence discussion, adapt only the delivery structure.
        if ca:
            readme = readme.replace("els noms dels camps són comuns a les dues versions lingüístiques. La carpeta `documentacio/` conté els diccionaris per part en català i castellà i la informació de fonts i reutilització.",
                                    "els noms dels camps i les categories descriptives són en català. La carpeta `documentacio/` conté els diccionaris per part i la informació de fonts i reutilització.")
        else:
            readme = readme.replace("los nombres de los campos son comunes a las dos versiones lingüísticas. La carpeta `documentacio/` contiene los diccionarios por parte en catalán y castellano y la información sobre fuentes y reutilización.",
                                    "los nombres de los campos y las categorías descriptivas están en castellano. La carpeta `documentacion/` contiene los diccionarios por parte y la información sobre fuentes y reutilización.")
            for a,b in FOLDER_ES.items():
                readme = readme.replace(a,b)
        readme = readme.replace("(cataleg.json)",f"({catname})").replace(
            f"(documentacio/fonts-i-reutilitzacio-{lang}.md)",f"({fontname})").replace(
            "`SHA256SUMS.txt`",f"`{sumname}`")
        assert ("comuns a les dues versions lingüístiques" not in readme and "comunes a las dos versiones lingüísticas" not in readme)
        files[readmename] = plain_text(doc_localized(readme,lang,metadoc) + methodology(lang)).encode("utf-8")
        files[sumname] = "".join(f"{sha(v)}  {k}\n" for k,v in sorted(files.items())).encode("ascii")
        root = f"publiciprestigi-dades{suffix}"
        zipname = root + ".zip"
        zbuf = io.BytesIO()
        with ZipFile(zbuf,"w",compression=ZIP_DEFLATED,compresslevel=9) as z:
            for n,b in sorted(files.items()):
                info = ZipInfo(root + "/" + n, date_time=tuple(map(int,cat["data_preparacio"].split("-"))) + (0,0,0))
                info.create_system=3
                info.external_attr=0o100644<<16
                z.writestr(info,b,compress_type=ZIP_DEFLATED,compresslevel=9)
        with ZipFile(zbuf) as z:
            assert z.testzip() is None
            assert len(z.namelist()) == len(files)
            assert all(z.read(root+"/"+n) == b for n,b in files.items())
        assert len(files) == 2*len(datasets)+7
        for n,b in files.items():
            name=PurePosixPath(n).name
            assert name not in all_assets
            all_assets[name]=b
        all_assets[zipname]=zbuf.getvalue()
        stats[lang]={"conjunts":len(datasets),"data_files":2*len(datasets),"zip":zipname,
                     "zip_entries":len(files),"unchanged_values_checked":invariants}
    for name,b in sorted(all_assets.items()):
        (target/name).write_bytes(b)
    return {"edition":edition,"version":version,"revision":revision,"languages":stats,
            "assets":len(all_assets),"sha256":{n:sha(b) for n,b in sorted(all_assets.items())}}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("target",type=Path)
    parser.add_argument("--revision",default="")
    args=parser.parse_args()
    result=build(args.source,args.target,args.revision)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
