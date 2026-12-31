Chile in GeoJSON format
=======================

Source: [División Política Administrativa 2023](https://www.geoportal.cl/geoportal/catalog/36391/Divisi%C3%B3n%20Pol%C3%ADtica%20Administrativa%202023),
published by SUBDERE through IDE Chile (published 2023-09-29, 1:50,000, SIRGAS-Chile).
Simplified to about 10 meters. It does not include the Antártica commune.

To regenerate the files, follow the instructions at the top of `update.py`.

`zona_sin_demarcar` is not part of that source. It comes from the original 2014
data, taken from the Biblioteca del Congreso Nacional
(http://siit2.bcn.cl/mapas_vectoriales/index_html/, now offline; its current page is
https://www.bcn.cl/siit/mapas_vectoriales).

The source asks publications to carry this notice: "Autorizada su circulación por
Resolución Nº50 del 2019 de la Dirección Nacional de Fronteras y Límites del Estado".
It also says that derived products must be reviewed and validated by DIFROL.

To convert from a shapefile object to GeoJSON use

```
ogr2ogr -f GeoJSON -t_srs crs:84 [output].geojson [input].shp
```

You can also simplify the input:

```
ogr2ogr -f "GeoJSON" -t_srs crs:84 -overwrite -progress -simplify 2000
```

and crop the precision of the waypoints:

```
sed -E -i 's/([0-9]{2}\.[0-9]{1,4})[0-9]*/\1/g'
```

[4 decimals will give you ~11 meters of precision](http://en.wikipedia.org/wiki/Decimal_degrees).

To pretty-print a Json file:

```
cat [input].geojson | python -mjson.tool
```

To pack a pretty printed file I'm using [Underscore](https://github.com/ddopson/underscore-cli):

```
underscore print --in [input].geojson --out [output].json --outfmt dense
```
