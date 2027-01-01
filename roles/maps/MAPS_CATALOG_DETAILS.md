
This guide is for [`maps-catalog.json`](https://github.com/iiab/iiab/blob/master/roles/maps/maps-catalog.json),
which is the catalog of the latest data available for IIAB Maps.  The only truly valid version of this
guide is is [here](https://github.com/iiab/iiab/blob/master/roles/maps/MAPS_CATALOG_DETAILS.md).
ASSUME ALL OTHER COPIES (INCLUDING THE ONE ON YOUR IIAB) ARE STALE (OUT OF DATE!)

* [IIAB Maps Documentation](https://github.com/iiab/iiab/blob/master/roles/maps/README.md)
* [Raw file listing](https://iiab.switnet.org/maps/2/)


# Vector (OSM)
Map features in a vector format from OpenStreetMap or Natural Earth.  Maximum zoom level available is 14.

---

## `maps_vector_zoom: 1-ci` (1.2 MB)
FOR TESTING OR FALLBACK ONLY

'skeleton' osm, up to zoom level 1

---

## `maps_vector_zoom: nat-z8` (89.4 MB)
'low res' - mostly borders, rivers, country names, large roads. (Uses Natural Earth instead of OpenStreetMap)

---

## `maps_vector_zoom: 11` (9.2 GB)
'medium res' osm, up to zoom level 11

---

## `maps_vector_zoom: 14` (89.2 GB)
'high res' aka 'full quality' osm, including 3d buildings.

---

# Satellite
Satellite imagery from s2maps or IIAB.  Maximum zoom level available is 13.

---

## `maps_satellite_zoom: 4-ci` (2.0 MB)
FOR TESTING ONLY

Super-low quality "s2maps" satellite, up to zoom level 4

"[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): Sentinel-2 cloudless - https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2023)" (see more [here](https://maps.black/#data) and [here](https://maps.black/#licenses))

---

## `maps_satellite_zoom: 6-iiab` (65.7 MB)
Low quality "IIAB" satellite, up to zoom level 6

NOTE: `maps_satellite_zoom: 6-iiab` has tiles that are twice as wide (and twice as tall) as it
would be for `maps_satellite_zoom: 6`, making it equivalent (in resolution) to `maps_satellite_zoom: 7`.

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): IIAB Satellite, zoom levels 0-6 (Contains modified Copernicus Sentinel data 2025.  Oceans: GEBCO Compilation Group (2025) [GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29))

---

## `maps_satellite_zoom: 7` (88.8 MB)
Low quality "s2maps" satellite, up to zoom level 7

"[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): Sentinel-2 cloudless - https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2023)" (see more [here](https://maps.black/#data) and [here](https://maps.black/#licenses))

---

## `maps_satellite_zoom: 7-iiab` (227.2 MB)
Low quality "IIAB" satellite, up to zoom level 7

NOTE: `maps_satellite_zoom: 7-iiab` has tiles that are twice as wide (and twice as tall) as `maps_satellite_zoom: 7`,
making it equivalent (in resolution) to `maps_satellite_zoom: 8`.

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): IIAB Satellite, zoom levels 0-6.  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): IIAB Satellite, zoom levels 7-13 (Contains modified Copernicus Sentinel data 2025.  Oceans: GEBCO Compilation Group (2025) [GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29))

---

## `maps_satellite_zoom: 9` (1.2 GB)
Medium quality "s2maps" satellite, up to zoom level 9

"[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): Sentinel-2 cloudless - https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2023)" (see more [here](https://maps.black/#data) and [here](https://maps.black/#licenses))

---

## `maps_satellite_zoom: 9-iiab` (2.6 GB)
Medium quality "IIAB" satellite, up to zoom level 9

NOTE: `maps_satellite_zoom: 9-iiab` has tiles that are twice as wide (and twice as tall) as `maps_satellite_zoom: 9`,
making it equivalent (in resolution) to `maps_satellite_zoom: 10`.

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): IIAB Satellite, zoom levels 0-6.  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): IIAB Satellite, zoom levels 7-13 (Contains modified Copernicus Sentinel data 2025.  Oceans: GEBCO Compilation Group (2025) [GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29))

---

## `maps_satellite_zoom: 11` (22.3 GB)
Medium-high quality "s2maps" satellite, up to zoom level 11

"[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): Sentinel-2 cloudless - https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2023)" (see more [here](https://maps.black/#data) and [here](https://maps.black/#licenses))

---

## `maps_satellite_zoom: 12` (85.7 GB)
Near-top quality "s2maps" satellite, up to zoom level 12

"[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): Sentinel-2 cloudless - https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2023)" (see more [here](https://maps.black/#data) and [here](https://maps.black/#licenses))

---

## `maps_satellite_zoom: 12-iiab` (87.4 GB)
Near-top quality "IIAB" satellite, up to zoom level 12

NOTE: `maps_satellite_zoom: 12-iiab` has tiles that are twice as wide (and twice as tall) as `maps_satellite_zoom: 12`,
making it equivalent (in resolution) to `maps_satellite_zoom: 13`.

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): IIAB Satellite, zoom levels 0-6.  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): IIAB Satellite, zoom levels 7-13 (Contains modified Copernicus Sentinel data 2025.  Oceans: GEBCO Compilation Group (2025) [GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29))

---

## `maps_satellite_zoom: 13` (290.3 GB)
Highest available quality "s2maps" satellite, up to zoom level 13

"[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): Sentinel-2 cloudless - https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2023)" (see more [here](https://maps.black/#data) and [here](https://maps.black/#licenses))

---

## `maps_satellite_zoom: 13-iiab` (268.1 GB)
Highest available quality "IIAB" satellite, up to zoom level 13

NOTE: `maps_satellite_zoom: 13-iiab` has tiles that are twice as wide (and twice as tall) as `maps_satellite_zoom: 13`,
making it equivalent (in resolution) to a hypothetical `maps_satellite_zoom: 14`.

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): IIAB Satellite, zoom levels 0-6.  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): IIAB Satellite, zoom levels 7-13 (Contains modified Copernicus Sentinel data 2025.  Oceans: GEBCO Compilation Group (2025) [GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29))

---

# Terrain
Terrain (i.e. elevation) data from Terrarium. Maximum zoom level available is 10.

---

## `maps_terrain_zoom: 0-none` (107.2 kB)
A 'dummy' maxzoom=0 world map terrain file to fill a role that maps.black/maplibre needs if we have FQRs and the user enables terrain.

---

## `maps_terrain_zoom: 7` (978.2 MB)
Low quality terrain, up to zoom level 7

---

## `maps_terrain_zoom: 8` (6.4 GB)


---

## `maps_terrain_zoom: 9` (28.6 GB)


---

## `maps_terrain_zoom: 10` (106.2 GB)
(This is the highest quality that maps.black offers in pmtiles format.  They offer 11, 12, and 13 in squashfs format, but they are massive files.)

---

# Natural Earth 6
Backdrop imagery in raster format, used in conjunction with vector maps in some styles.

---

## `maps_ne6_zoom: 4-ci` (7.0 MB)
FOR TESTING ONLY

---

## `maps_ne6_zoom: 6` (60.4 MB)
Normal, default value

---

# Static Search
Search database for the statically hosted search engine.  Requires `maps_search_engine: static`.

---

## `maps_search_static_db: pop-1k-cities` (16.1 MB)
Cities-only static database

---

## `maps_search_static_db: pop-100k-cities` (926.0 kB)
FOR TESTING ONLY

Large cities-only static database

---

# Nominatim
EXPERIMENTAL

Search database for the Nominatim search engine.  Requires `maps_search_engine: nominatim`.

---

## `maps_search_nominatim_db: basic` (639.8 MB)
Basic nominatim database. (California admin+natural for now.)

---

## `maps_search_nominatim_db: full` (67.0 GB)
Full nominatim database

---

