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

def row_localized(row, lang, metadata, drop=()):
    out = {}
    for key, value in row.items():
        if key in drop:
            continue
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

# Stable study chapter destinations, shared by both languages.
# Aggregated datasets link to the chapter's overview or first relevant section.
STUDY_SECTIONS = {
    "I-public/mercat-poblacio": "part-i.html#mercat",
    "I-public/top100": "part-i.html#espectadors",
    "I-public/rankings-decada": "part-i.html#resum",
    "I-public/directors-espectadors": "part-i.html#directors",
    "I-public/espanyol-estranger": "part-i.html#espanyol-estranger",
    "I-public/liders-any-estrena": "part-i.html#espanyol-estranger",
    "II-prestigi/festivals": "part-ii.html#origen",
    "II-prestigi/cannes": "part-ii.html#cannes",
    "II-prestigi/venecia": "part-ii.html#venecia",
    "II-prestigi/berlin": "part-ii.html#berlin",
    "II-prestigi/sant-sebastia": "part-ii.html#sansebastia",
    "II-prestigi/premiats-decada": "part-ii.html#premiades",
    "II-prestigi/academies": "part-ii.html#oscar",
    "II-prestigi/oscar": "part-ii.html#oscar",
    "II-prestigi/efa": "part-ii.html#efa",
    "II-prestigi/directors-reconeixements": "part-ii.html#directors",
    "III-analisi/produccio": "part-iii.html#bretxa",
    "III-analisi/saura-almodovar": "part-iii.html#generacions",
    "III-analisi/generacio-actual": "part-iii.html#generacions",
    "III-analisi/autor-industrial": "part-iii.html#autor-industrial",
    "III-analisi/mapa-canon": "part-iii.html#mapa-canon",
    "III-analisi/bunuel-berlanga-bardem": "part-iii.html#bunuel-mercat",
    "III-analisi/mercat-poblacio-franca": "part-iii.html#bunuel-mercat",
}
for decade in ("60s", "70s", "80s", "90s", "2000s", "2010s", "2020s"):
    STUDY_SECTIONS["I-public/ranking-" + decade] = "part-i.html#" + decade

def build(source, target, revision, study_origin=None):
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
    compact = revision in ("rc4", "rc5")
    links_in_catalogue_only = revision == "rc5"
    if compact:
        if study_origin not in ("https://publiciprestigi-treball.pages.dev", "https://publiciprestigi.com"):
            raise ValueError("Compact export requires an explicit --study-origin")
        assert set(STUDY_SECTIONS) == {d["id"] for d in cat["conjunts"]}
        study_base = f"{study_origin}/v{version}/"
    annual = {r["any"]: r for r in json.loads(raw["I-public/mercat-poblacio.json"])}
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
        if compact:
            meta = ({"edicio_estudi": edition, "versio_estudi": version_label} if ca else
                    {"edicion_estudio": edition, "version_estudio": version_label})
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
            drop = set()
            if compact and folder == "I-public" and (stem in ("top100", "rankings-decada") or stem.startswith("ranking-")):
                # The flags are reconstructible exactly from the annual source.
                drop.update(("mercat_estimat", "quota_estimat", "penetracio_estimat"))
                for row in original:
                    year = annual[row["any_estrena"]]
                    assert row["mercat_estimat"] == row["quota_estimat"] == year["mercat_estimat"]
                    assert row["penetracio_estimat"] == (year["estat_poblacio"] == "RECONSTRUCCIO_ACADEMICA_HOMOGENIA")
                    assert row["mercat_milions"] == year["mercat_milions"]
            rowmeta = dict(meta)
            if compact:
                study_key = "url_estudi" if ca else "url_estudio"
                study_url = study_base + ("" if ca else "es/") + STUDY_SECTIONS[d["id"]]
                if not links_in_catalogue_only:
                    rowmeta[study_key] = study_url
            localized = [row_localized(row,lang,rowmeta,drop) for row in original]
            assert len(localized) == d["registres"]
            for orig, transformed in zip(original, localized):
                for k,v in orig.items():
                    if k in drop or k in PAIRED_ES or k in CATEGORIES or k in PAIRED or k == "font":
                        continue
                    assert transformed[k if ca else KEY_ES[k]] == v, (d["id"],k)
                    invariants += 1
                assert all(transformed[k] == v for k,v in rowmeta.items())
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
            if compact:
                datasets[-1][study_key] = study_url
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
        if compact:
            catalogue["url_edicio" if ca else "url_edicion"] = study_base + ("" if ca else "es/")
            metadoc = (f"*Edició {edition} · {version_label} · català.*\n\n"
                       "Cada registre identifica l'edició i la versió del fitxer (inclosa la revisió si escau). El camp url_estudi enllaça a l'apartat corresponent de l'estudi; els fitxers agregats enllacen al punt d'entrada més representatiu. "
                       "Els identificadors de films, persones, conjunts i fonts són comuns a CA i ES." if ca else
                       f"*Edición {edition} · {version_label} · castellano.*\n\n"
                       "Cada registro identifica la edición y la versión del archivo (incluida la revisión, si procede). El campo url_estudio enlaza al apartado correspondiente del estudio; los archivos agregados enlazan al punto de entrada más representativo. "
                       "Los identificadores de películas, personas, conjuntos y fuentes son comunes a CA y ES.")
        if links_in_catalogue_only:
            metadoc = metadoc.replace(
                "El camp url_estudi enllaça a l'apartat corresponent de l'estudi; els fitxers agregats enllacen al punt d'entrada més representatiu.",
                "El catàleg i el diccionari contenen una referència a l'apartat corresponent de l'estudi per a cada conjunt; els fitxers agregats enllacen al punt d'entrada més representatiu."
            ).replace(
                "El campo url_estudio enlaza al apartado correspondiente del estudio; los archivos agregados enlazan al punto de entrada más representativo.",
                "El catálogo y el diccionario contienen una referencia al apartado correspondiente del estudio por conjunto; los archivos agregados enlazan al punto de entrada más representativo."
            )
        if compact and study_origin == "https://publiciprestigi-treball.pages.dev":
            metadoc += (" Aquesta candidata enllaça al web de treball; la publicació definitiva farà servir les rutes permanents del domini oficial." if ca else
                        " Esta candidata enlaza al sitio de trabajo; la publicación definitiva utilizará las rutas permanentes del dominio oficial.")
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
        if compact:
            # One reading guide (including all source and reuse information), one dictionary,
            # the machine-readable catalogue and the optional integrity manifest.
            dictionary = f"{docfolder}/" + ("diccionari" if ca else "diccionario") + suffix + ".txt"
            guide = files[readmename].decode()
            fontdoc = files.pop(fontname).decode()
            docs = [files.pop(n).decode() for n in dictnames.values()]
            # Strip the duplicate introductory metadata (header + edition + provenance).
            def strip_header(doc):
                paragraphs = doc.split("\n\n")
                assert len(paragraphs) > 4
                return "\n\n".join(paragraphs[3:]).strip()
            # Source section keeps every reference and reuse condition, but dispenses with
            # the duplicated licence paragraph and methodology footer.
            marker = "Fonts documentals" if ca else "Fuentes documentales"
            assert marker in fontdoc
            sourcebody = marker + fontdoc.split(marker,1)[1]
            method = "Metodologia de l'estudi" if ca else "Metodología del estudio"
            sourcebody = sourcebody.split("\n" + method,1)[0].rstrip()
            guide = guide.replace(fontname, readmename)
            guide = guide.replace(f"Edició {edition} · v{version} · versió de prova (candidata a publicació). No és l’edició definitiva.", "Versió de prova; no és l’edició definitiva.").replace(f"Edición {edition} · v{version} · versión de prueba (candidata a publicación). No es la edición definitiva.", "Versión de prueba; no es la edición definitiva.")
            guide = guide.replace("als diccionaris de les parts corresponents", "al diccionari de dades").replace("en los diccionarios de las partes correspondientes", "en el diccionario de datos").replace("als diccionaris", "al diccionari").replace("en los diccionarios", "en el diccionario")
            sourcebody = sourcebody.replace("als diccionaris de les parts corresponents", "al diccionari de dades").replace("en los diccionarios de las partes correspondientes", "en el diccionario de datos").replace("els diccionaris", "el diccionari").replace("los diccionarios", "el diccionario")
            if ca:
                guide = guide.replace("Vegeu Fonts i reutilització (" + readmename + ").", "Les fonts i les seves condicions es detallen més avall.")
                guide = guide.replace("La carpeta documentacio/ conté els diccionaris per part i la informació de fonts i reutilització.", f"El diccionari ({dictionary}) descriu els camps; les fonts i la reutilització es detallen en aquesta guia.")
            else:
                guide = guide.replace("Véanse Fuentes y reutilización (" + readmename + ").", "Las fuentes y sus condiciones se detallan más abajo.")
                guide = guide.replace("La carpeta documentacion/ contiene los diccionarios por parte y la información sobre fuentes y reutilización.", f"El diccionario ({dictionary}) describe los campos; las fuentes y la reutilización se detallan en esta guía.")
            pub = docs[0]
            lines = pub.splitlines()
            # Remove only the three ranking flags; keep the annual market flag.
            removed = 0
            filtered = []
            flag_names = ("mercat_estimat", "penetracio_estimat", "quota_estimat") if ca else ("mercado_estimado", "penetracion_estimada", "cuota_estimada")
            for line in lines:
                if removed < 3 and line.startswith(tuple(k + " ·" for k in flag_names)):
                    removed += 1
                    continue
                filtered.append(line)
            assert removed == 3
            explanation = ("\n\nEstimacions: la quota dels films estrenats el 1965 utilitza el mercat estimat (435,2 milions d'entrades); "
                           "la penetració dels films estrenats entre 1965 i 1972 utilitza la sèrie de població reconstruïda de Maluquer. "
                           "La condició exacta de cada registre s'obté enllaçant l'any d'estrena amb l'any del fitxer mercat-poblacio "
                           "(camps mercat_estimat i estat_poblacio). No s'han modificat les mètriques." if ca else
                           "\n\nEstimaciones: la cuota de las películas estrenadas en 1965 utiliza el mercado estimado (435,2 millones de entradas); "
                           "la penetración de las películas estrenadas entre 1965 y 1972 utiliza la serie de población reconstruida de Maluquer. "
                           "La condición exacta de cada registro se obtiene enlazando el año de estreno con el año del archivo mercado-poblacion "
                           "(campos mercado_estimado y estado_poblacion). No se han modificado las métricas.")
            docs[0] = "\n".join(filtered)
            # Keep the caveat next to the relevant metric definitions.
            marker = "\nFont general:" if ca else "\nFuente general:"
            assert marker in docs[0]
            docs[0] = docs[0].replace(marker, explanation + "\n" + marker, 1)
            title = "Diccionari de dades" if ca else "Diccionario de datos"
            combined = title + "\n" + "=" * len(title) + "\n\n" + plain_text(metadoc).strip()
            for part, doc in zip(("I — Públic", "II — Prestigi", "III — Anàlisi") if ca else ("I — Público", "II — Prestigio", "III — Análisis"), docs):
                combined += "\n\n" + part + "\n" + "-" * len(part) + "\n\n" + strip_header(doc)
            if links_in_catalogue_only:
                heading = "Enllaços als apartats de l'estudi" if ca else "Enlaces a los apartados del estudio"
                combined += "\n\n" + heading + "\n" + "-" * len(heading) + "\n\n"
                for d in datasets:
                    # Use the actual localized filename stem, not the canonical internal ID.
                    stem = PurePosixPath(d["csv"]).name.removesuffix(suffix + ".csv")
                    combined += f"{stem} — {d['url_estudi' if ca else 'url_estudio']}\n"
            combined = combined.replace("vegeu Fonts i reutilització", "vegeu la guia de lectura").replace("véase Fuentes y reutilización", "véase la guía de lectura").replace("Vegeu Fonts i reutilització", "Vegeu la guia de lectura").replace("Véase Fuentes y reutilización", "Véase la guía de lectura").replace("véanse Fuentes y reutilización", "véase la guía de lectura").replace("Véanse Fuentes y reutilización", "Véase la guía de lectura")
            # Link internal methodological sources to this edition, rather than a later study.
            guide = guide.rstrip() + "\n\n" + sourcebody + "\n"
            for name in ("part-i.html", "part-ii.html", "part-iii.html", "bibliografia.html", "notes.html", "legal.html"):
                for lang_path in ("", "es/"):
                    old_url = "https://publiciprestigi.com/" + lang_path + name
                    new_url = study_base + lang_path + name
                    guide = guide.replace(old_url, new_url)
                    combined = combined.replace(old_url, new_url)
            files[dictionary] = (combined.strip() + "\n").encode()
            files[readmename] = guide.encode()
            for d in datasets:
                d["documentacio" if ca else "documentacion"] = dictionary
            catalogue["nota"] = catalogue["nota"].replace(fontname, readmename)
            files[catname] = json_bytes(catalogue)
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
        assert len(files) == 2*len(datasets)+(4 if compact else 7)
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
    parser.add_argument("--study-origin", choices=("https://publiciprestigi-treball.pages.dev", "https://publiciprestigi.com"))
    args=parser.parse_args()
    result=build(args.source,args.target,args.revision,args.study_origin)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
