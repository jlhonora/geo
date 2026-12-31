#!/usr/bin/env python3
"""Regenerate the GeoJSON files from the official Chilean boundaries (DPA).

Source: "División Política Administrativa 2023", SUBDERE / IDE Chile
  https://www.geoportal.cl/geoportal/catalog/36391

Usage (needs Python 3.10+):
  pip install 'shapely>=2.1' pyshp
  curl -L -o dpa.zip https://geoportal.cl/geoportal/catalog/download/912598ad-ac92-35f6-8045-098f214bd9c2
  unzip dpa.zip 'COMUNAS/*' -d dpa
  python update.py dpa/COMUNAS/COMUNAS_v1.shp [output_dir]

Existing files are overwritten; files that are no longer generated are listed,
not deleted.
"""
import json
import os
import re
import sys
import unicodedata

import numpy as np
import shapefile
import shapely
from shapely.geometry import mapping, shape

# Simplification tolerances, in degrees. Shared borders stay aligned.
FULL, LOW, LOW_REGION = 0.0001, 0.005, 0.05
# In low_res, islands smaller than this (square degrees, ~5 km2) are dropped,
# except for the largest polygon of each feature.
MIN_ISLAND = 0.0005
# Easter Island and Juan Fernandez are west of this; the regional and national
# files leave them out so that the maps are not mostly ocean.
WEST_LIMIT = -78

CRS = {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}}

# Region code -> directory, name
REGIONS = {
    "01": ("region_de_tarapaca", "Región de Tarapacá"),
    "02": ("region_de_antofagasta", "Región de Antofagasta"),
    "03": ("region_de_atacama", "Región de Atacama"),
    "04": ("region_de_coquimbo", "Región de Coquimbo"),
    "05": ("region_de_valparaiso", "Región de Valparaíso"),
    "06": ("region_del_libertador_bernardo_o'higgins",
           "Región del Libertador General Bernardo O'Higgins"),
    "07": ("region_del_maule", "Región del Maule"),
    "08": ("region_del_bio-bio", "Región del Biobío"),
    "09": ("region_de_la_araucania", "Región de La Araucanía"),
    "10": ("region_de_los_lagos", "Región de Los Lagos"),
    "11": ("region_de_aysen_del_gral.ibanez_del_campo",
           "Región de Aysén del General Carlos Ibáñez del Campo"),
    "12": ("region_de_magallanes_y_antartica_chilena",
           "Región de Magallanes y de la Antártica Chilena"),
    "13": ("region_metropolitana_de_santiago",
           "Región Metropolitana de Santiago"),
    "14": ("region_de_los_rios", "Región de Los Ríos"),
    "15": ("region_de_arica_y_parinacota", "Región de Arica y Parinacota"),
    "16": ("region_de_nuble", "Región de Ñuble"),
}
# Regions with province and commune files in low_res
LOW_DETAIL = {"05", "08", "10", "13", "16"}

# Paths that keep the spelling this repo has always used
PATH_ALIASES = {
    "aisen": "aysen", "coihaique": "coyhaique", "marchihue": "marchigue",
    "paiguano": "paihuano", "biobio": "bio-bio",
    "san_felipe_de_aconcagua": "san_felipe",
}


def slug(name):
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore")
    s = re.sub(r"\s+", "_", ascii_name.decode().strip().lower())
    return PATH_ALIASES.get(s, s)


def feature(props, geom, decimals):
    def rnd(c):
        if isinstance(c[0], (int, float)):
            return [round(c[0], decimals), round(c[1], decimals)]
        return [rnd(x) for x in c]
    g = mapping(geom)
    return {"type": "Feature", "properties": props,
            "geometry": {"type": g["type"], "coordinates": rnd(g["coordinates"])}}


def drop_islands(geom):
    parts = shapely.get_parts(geom)
    areas = shapely.area(parts)
    keep = parts[(areas >= MIN_ISLAND) | (areas == areas.max())]
    return keep[0] if len(keep) == 1 else shapely.multipolygons(keep)


def mainland(geom):
    """Remove the polygons west of WEST_LIMIT; None if nothing is left."""
    parts = shapely.get_parts(geom)
    keep = parts[shapely.bounds(parts)[:, 0] >= WEST_LIMIT]
    if len(keep) == 0:
        return None
    return keep[0] if len(keep) == 1 else shapely.multipolygons(keep)


class Output:
    def __init__(self, root):
        self.root, self.written = root, set()

    def write(self, path, obj):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        self.written.add(path)

    def collection(self, path, features):
        self.write(path, {"type": "FeatureCollection", "crs": CRS,
                          "features": features})


def write_level(out, prefix, props, geoms, decimals, codes):
    """Write the commune, province and region files for some regions."""
    by_prov, by_reg = {}, {}
    for p, geom in zip(props, geoms):
        if p["CUT_REG"] not in codes:
            continue
        reg = prefix + REGIONS[p["CUT_REG"]][0]
        prov = reg + "/" + slug(p["NOM_PROV"])
        f = feature(p, geom, decimals)
        out.write(prov + "/" + slug(p["NOM_COM"]) + ".geojson", {**f, "crs": CRS})
        by_prov.setdefault(prov, []).append(f)
        by_reg.setdefault(reg, []).append((f, geom))
    for prov, fs in by_prov.items():
        out.collection(prov + "/all.geojson", fs)
    for reg, fs in by_reg.items():
        near = [f for f, g in fs if mainland(g) is not None]
        out.collection(reg + "/all.geojson", near)
        if len(near) < len(fs) and not prefix:
            out.collection(reg + "/all_with_easter_island.geojson",
                           [f for f, _ in fs])
    return by_prov


def main(source, root="."):
    out = Output(root)
    records = sorted(shapefile.Reader(source, encoding="utf_8").iterShapeRecords(),
                     key=lambda r: r.record["CUT_COM"])
    props = [{
        "NOM_REG": REGIONS[r.record["CUT_REG"]][1],
        "NOM_PROV": r.record["PROVINCIA"],
        "NOM_COM": r.record["COMUNA"],
        "COD_COMUNA": int(r.record["CUT_COM"]),
        "CUT_REG": r.record["CUT_REG"],
        "CUT_PROV": r.record["CUT_PROV"],
        "CUT_COM": r.record["CUT_COM"],
        "SUPERFICIE": r.record["SUPERFICIE"],  # km2
    } for r in records]
    geoms = np.array([shape(r.shape.__geo_interface__) for r in records])
    del records

    full = shapely.coverage_simplify(geoms, FULL)
    del geoms
    provs = write_level(out, "", props, full, 6, set(REGIONS))
    santiago = REGIONS["13"][0] + "/santiago"
    out.collection("santiago.geojson", provs[santiago])

    low = [drop_islands(g) for g in shapely.coverage_simplify(full, LOW)]
    write_level(out, "low_res/", props, low, 4, LOW_DETAIL)

    codes = sorted(REGIONS)
    merged = np.array([shapely.coverage_union_all(
        [g for g, p in zip(full, props) if p["CUT_REG"] == c]) for c in codes])
    national = []
    for c, geom in zip(codes, shapely.coverage_simplify(merged, LOW_REGION)):
        area = sum(p["SUPERFICIE"] for p in props if p["CUT_REG"] == c)
        f = feature({"NOM_REG": REGIONS[c][1], "CUT_REG": c,
                     "SUPERFICIE": round(area, 2)},
                    drop_islands(mainland(geom)), 4)
        out.collection("low_res/" + REGIONS[c][0] + "/boundary.geojson", [f])
        national.append(f)
    out.collection("low_res/all.geojson", national)

    print(len(out.written), "files written")
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for name in files:
            path = os.path.relpath(os.path.join(d, name), root)
            if name.endswith(".geojson") and path not in out.written:
                print("not generated:", path)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    main(*sys.argv[1:])
