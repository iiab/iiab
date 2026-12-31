#!/usr/bin/python3
import json, humanize, requests, os, xmltodict

os.chdir(os.path.dirname(__file__))

# This file is for generating:
#
# * `maps-catalog.json`: a catalog of the latest available IIAB Maps data
# * `MAPS_CATALOG_DETAILS.md`: an implementer guide for the above
#
# Unlike just about everything else in this repository, `maps-catalog.json` is not used directly by the IIAB Maps installation process. Instead, it is made to requested by IIAB Maps _from Github_ during installation and map upgrades. This way, as soon as a map data update is made available, we can update `maps-catalog.json` on Github and it can be installed without upgrading the IIAB Maps software.

switnet_map_host_url = "https://iiab.switnet.org/maps/2"
iiab_io_map_host_url = "https://iiab.io/content"

# "data dates" refer to how recent a certain type of data is

maps_vector_data_date = "2026-11-01"
maps_s2maps_satellite_data_date = "2025-12-10"
maps_iiab_satellite_data_date = "2026-07-25"
maps_static_search_data_date = "2026-04-22"

# `maps_slow_data_date` is for data that changes rarely if ever
# naturalearth, naturalearth6, terrain, nominatim search [for now!]
maps_slow_data_date = "2025-12-10"

CC_BY_NC_SA_MAPS_DOT_BLACK = """
"[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): Sentinel-2 cloudless - https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2023)"
(see more [here](https://maps.black/#data) and [here](https://maps.black/#licenses))
""".strip().replace("\n", " ")

IIAB_SATELLITE_SOURCES = "(Contains modified Copernicus Sentinel data 2025.  Oceans: GEBCO Compilation Group (2025) [GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29))"

CC_BY_NC_SA_IIAB_Z13 = f"[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): IIAB Satellite, zoom levels 0-6.  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): IIAB Satellite, zoom levels 7-13 {IIAB_SATELLITE_SOURCES}"

CC_BY_IIAB_Z6 = f"[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): IIAB Satellite, zoom levels 0-6 {IIAB_SATELLITE_SOURCES}"

# The order that makes sense for explanation in this file may not make as much
# sense in the generated file. So here, we can reorder it before it gets generated.
def dict_with_order(d, ordered_keys):
    assert set(d.keys()) == set(ordered_keys), (d.keys(), ordered_keys)
    return {key: d[key] for key in ordered_keys}

def fix_multiline_spacing(s):
    return '\n'.join([line.strip() for line in s.strip().split('\n')])

def json_comment(s):
    assert '"' not in s, f"remove the double quotation mark (escaping it looks ugly) from:\n\n{s}"
    return fix_multiline_spacing(s).split('\n')

def url_only(tiles):
    return {
        zoom: file["url"]
        for (zoom, file)
        in tiles.items()
        if "url" in file
    }

def confirm_meta4(content_url):
    """
    The original content url (as listed in the catalog) should be somewhere in the list of mirrors.
    """

    meta4 = xmltodict.parse(requests.get(content_url + ".meta4").content, force_list=('url',))
    urls = [url['#text'] for url in meta4['metalink']['file']['url']]

    # Check that the mirror files work
    for url in urls:
        status_code = requests.head(url).status_code
        assert status_code == 200, f"Bad response from mirror file {url}: {status_code}"

    assert content_url in urls, f"meta4 does not contain main url for {content_url}"

def confirm_torrent(content_url):
    """
    The content url should be somewhere in the torrent, which is otherwise binary.
    Just do a quick sanity check to confirm it.
    """

    torrent = requests.get(content_url + ".torrent").content
    assert content_url.encode('utf-8') in torrent, f"torrent does not contain url for {content_url}"

def add_file_sizes(tiles):
    for (zoom, file) in tiles.items():
        if "url" in file:
            url = file["url"]
            response = requests.head(url)

            # Make the URLs are valid while we're at it
            assert response.status_code == 200, "Error with URL: " + url

            file["size"] = humanize.naturalsize(response.headers["Content-Length"])

            confirm_meta4(url)
            confirm_torrent(url)

vector_tiles = {
  "title": "Vector (OSM)",
  "setting_name": "maps_vector_zoom",
  "details": fix_multiline_spacing("""
    Map features in a vector format from OpenStreetMap or Natural Earth.  Maximum zoom level available is 14.
  """),
  "tiles": dict_with_order({
    14: {
      "url": f"{switnet_map_host_url}/openstreetmap-openmaptiles.{maps_vector_data_date}.z00-z14.pmtiles",
      "details": fix_multiline_spacing("""
        'high res' aka 'full quality' osm, including 3d buildings.
      """)
    },
    11: {
      "url": f"{switnet_map_host_url}/openstreetmap-openmaptiles.{maps_vector_data_date}.z00-z11.pmtiles",
      "details": fix_multiline_spacing("""
        'medium res' osm, up to zoom level 11
      """)
    },
    # NOTE: We will pass this into maps.black as if it's the OpenStreetMap data, even though
    # it's Natural Earth. They're both in the OpenMapTiles schema. The OSM and NE variants of
    # the "Natural" style we use are compatible, with just some zoom range differences (which
    # makes no difference that I notice). This will fail to show "naturalearth" in attributions
    # ("naturalearth6" is separate), even in "generous" attribution mode. However maps.black
    # and the naturalearth website say that crediting authors is unnecessary. It's not worth
    # the time to fix just for consistency.
    "nat-z8": {
      "url": f"{switnet_map_host_url}/naturalearth-openmaptiles.{maps_slow_data_date}.z00-z08.pmtiles",
      "details": fix_multiline_spacing("""
        'low res' - mostly borders, rivers, country names, large roads. (Uses Natural Earth instead of OpenStreetMap)
      """)
    },
    "1-ci": {
      "url": f"{switnet_map_host_url}/openstreetmap-openmaptiles.{maps_vector_data_date}.z00-z01.pmtiles",
      "details": fix_multiline_spacing("""
        FOR TESTING OR FALLBACK ONLY

        'skeleton' osm, up to zoom level 1
      """)
    },
  }, ["1-ci", "nat-z8", 11, 14]),
}

satellite_tiles = {
  "title": "Satellite",
  "setting_name": "maps_satellite_zoom",
  "details": fix_multiline_spacing("""
    Satellite imagery from s2maps or IIAB.  Maximum zoom level available is 13.
  """),
  "tiles": dict_with_order({
    7: {
      "url": f"{switnet_map_host_url}/s2maps-sentinel2-2023.{maps_s2maps_satellite_data_date}.z00-z07.pmtiles",
      "details": fix_multiline_spacing("""
        Low quality "s2maps" satellite, up to zoom level 7
      """),
      "license": CC_BY_NC_SA_MAPS_DOT_BLACK,
    },
    "6-iiab": {
      "url": f"{switnet_map_host_url}/iiab-sentinel2.{maps_iiab_satellite_data_date}.z00-z06.pmtiles",
      "details": fix_multiline_spacing("""
        Low quality "IIAB" satellite, up to zoom level 6

        NOTE: `maps_satellite_zoom: 6-iiab` has tiles that are twice as wide (and twice as tall) as it
        would be for `maps_satellite_zoom: 6`, making it equivalent (in resolution) to `maps_satellite_zoom: 7`.
      """),
      "license": CC_BY_IIAB_Z6,
    },
    "7-iiab": {
      "url": f"{iiab_io_map_host_url}/iiab-sentinel2.{maps_iiab_satellite_data_date}.z00-z07.pmtiles",
      "details": fix_multiline_spacing("""
        Low quality "IIAB" satellite, up to zoom level 7

        NOTE: `maps_satellite_zoom: 7-iiab` has tiles that are twice as wide (and twice as tall) as `maps_satellite_zoom: 7`,
        making it equivalent (in resolution) to `maps_satellite_zoom: 8`.
      """),
      "license": CC_BY_NC_SA_IIAB_Z13,
    },
    9: {
      "url": f"{switnet_map_host_url}/s2maps-sentinel2-2023.{maps_s2maps_satellite_data_date}.z00-z09.pmtiles",
      "details": fix_multiline_spacing("""
        Medium quality "s2maps" satellite, up to zoom level 9
      """),
      "license": CC_BY_NC_SA_MAPS_DOT_BLACK,
    },
    "9-iiab": {
      "url": f"{iiab_io_map_host_url}/iiab-sentinel2.{maps_iiab_satellite_data_date}.z00-z09.pmtiles",
      "details": fix_multiline_spacing("""
        Medium quality "IIAB" satellite, up to zoom level 9

        NOTE: `maps_satellite_zoom: 9-iiab` has tiles that are twice as wide (and twice as tall) as `maps_satellite_zoom: 9`,
        making it equivalent (in resolution) to `maps_satellite_zoom: 10`.
      """),
      "license": CC_BY_NC_SA_IIAB_Z13,
    },
    11: {
      "url": f"{switnet_map_host_url}/s2maps-sentinel2-2023.{maps_s2maps_satellite_data_date}.z00-z11.pmtiles",
      "details": fix_multiline_spacing("""
        Medium-high quality "s2maps" satellite, up to zoom level 11
      """),
      "license": CC_BY_NC_SA_MAPS_DOT_BLACK,
    },
    12: {
      "url": f"{switnet_map_host_url}/s2maps-sentinel2-2023.{maps_s2maps_satellite_data_date}.z00-z12.pmtiles",
      "details": fix_multiline_spacing("""
        Near-top quality "s2maps" satellite, up to zoom level 12
      """),
      "license": CC_BY_NC_SA_MAPS_DOT_BLACK,
    },
    13: {
      "url": f"{switnet_map_host_url}/s2maps-sentinel2-2023.{maps_s2maps_satellite_data_date}.z00-z13.pmtiles",
      "details": fix_multiline_spacing("""
        Highest available quality "s2maps" satellite, up to zoom level 13
      """),
      "license": CC_BY_NC_SA_MAPS_DOT_BLACK,
    },

    # DEPRECATED
    "none": {
      "hidden": True,
      #"details": fix_multiline_spacing("""
      #  Disable satellite. There is no URL associated with this option because it doesn't download anything.
      #
      #  NOTE: This will not necessarily delete any satellite files you have downloaded previously.
      #"""),
    },
    "4-ci": {
      "url": f"{switnet_map_host_url}/s2maps-sentinel2-2023.{maps_s2maps_satellite_data_date}.z00-z04.pmtiles",
      "details": fix_multiline_spacing("""
        FOR TESTING ONLY

        Super-low quality "s2maps" satellite, up to zoom level 4
      """),
      "license": CC_BY_NC_SA_MAPS_DOT_BLACK,
    },
    "12-iiab": {
      "url": f"{switnet_map_host_url}/iiab-sentinel2.{maps_iiab_satellite_data_date}.z00-z12.pmtiles",
      "details": fix_multiline_spacing("""
        Near-top quality "IIAB" satellite, up to zoom level 12

        NOTE: `maps_satellite_zoom: 12-iiab` has tiles that are twice as wide (and twice as tall) as `maps_satellite_zoom: 12`,
        making it equivalent (in resolution) to `maps_satellite_zoom: 13`.
      """),
      "license": CC_BY_NC_SA_IIAB_Z13,
    },
    "13-iiab": {
      "url": f"{iiab_io_map_host_url}/iiab-sentinel2.{maps_iiab_satellite_data_date}.z00-z13.pmtiles",
      "details": fix_multiline_spacing("""
        Highest available quality "IIAB" satellite, up to zoom level 13

        NOTE: `maps_satellite_zoom: 13-iiab` has tiles that are twice as wide (and twice as tall) as `maps_satellite_zoom: 13`,
        making it equivalent (in resolution) to a hypothetical `maps_satellite_zoom: 14`.
      """),
      "license": CC_BY_NC_SA_IIAB_Z13,
    },
  }, ["none", "4-ci", "6-iiab", 7, "7-iiab", 9, "9-iiab", 11, 12, "12-iiab", 13, "13-iiab"]),
}

terrain_tiles = {
  "title": "Terrain",
  "setting_name": "maps_terrain_zoom",
  "details": fix_multiline_spacing("""
    Terrain (i.e. elevation) data from Terrarium. Maximum zoom level available is 10.
  """),
  "tiles": dict_with_order({
    7: {
      "url": f"{switnet_map_host_url}/terrarium.{maps_slow_data_date}.z00-z07.pmtiles",
      "details": fix_multiline_spacing("""
        Low quality terrain, up to zoom level 7
      """),
    },
    8: {
      "url": f"{switnet_map_host_url}/terrarium.{maps_slow_data_date}.z00-z08.pmtiles",
      "details": fix_multiline_spacing("""
      """),
    },
    9: {
      "url": f"{switnet_map_host_url}/terrarium.{maps_slow_data_date}.z00-z09.pmtiles",
      "details": fix_multiline_spacing("""
      """),
    },
    10: {
      "url": f"{switnet_map_host_url}/terrarium.{maps_slow_data_date}.z00-z10.pmtiles",
      "details": fix_multiline_spacing("""
        (This is the highest quality that maps.black offers in pmtiles format.  They offer 11, 12, and 13 in squashfs format, but they are massive files.)
      """),
    },
    "0-none": {
      "url": f"{switnet_map_host_url}/terrarium-none.pmtiles",
      "details": fix_multiline_spacing("""
        A 'dummy' maxzoom=0 world map terrain file to fill a role that maps.black/maplibre needs if we have FQRs and the user enables terrain.
      """),
    },
  }, ["0-none", 7, 8, 9, 10]),
}

# Mostly colors, topography (as an image, not an elevation map), etc.
naturalearth6_tiles = {
  "title": "Natural Earth 6",
  "setting_name": "maps_ne6_zoom",
  "details": fix_multiline_spacing("""
    Backdrop imagery in raster format, used in conjunction with vector maps in some styles.
  """),
  "tiles": dict_with_order({
    6: {
      "url": f"{switnet_map_host_url}/naturalearth6-NE2_HR_SR_W_DR-WEBP.{maps_slow_data_date}.z00-z06.pmtiles",
      "details": fix_multiline_spacing("""
        Normal, default value
      """),
    },
    "4-ci": {
      "url": f"{switnet_map_host_url}/naturalearth6-NE2_HR_SR_W_DR-WEBP.{maps_slow_data_date}.z00-z04.pmtiles",
      "details": fix_multiline_spacing("""
        FOR TESTING ONLY
      """),
    },
  }, ["4-ci", 6]),
}

static_search_data = {
  "title": "Static Search",
  "setting_name": "maps_search_static_db",
  "details": fix_multiline_spacing("""
    Search database for the statically hosted search engine.  Requires `maps_search_engine: static`.
  """),
  "tiles": dict_with_order({
    "pop-1k-cities": {
      "url": f"{switnet_map_host_url}/static-search.{maps_static_search_data_date}.pop-1k-cities.tar.gz",
      "details": fix_multiline_spacing("""
        Cities-only static database
      """),
    },

    "pop-100k-cities": {
      "url": f"{switnet_map_host_url}/static-search.{maps_static_search_data_date}.pop-100k-cities.tar.gz",
      "details": fix_multiline_spacing("""
        FOR TESTING ONLY

        Large cities-only static database
      """),
    },
  }, ["pop-1k-cities", "pop-100k-cities"])
}

# Keeping nominatim on maps_slow_data_date until we actually update it again
nominatim_data = {
  "title": "Nominatim",
  "setting_name": "maps_search_nominatim_db",
  "details": fix_multiline_spacing("""
    EXPERIMENTAL

    Search database for the Nominatim search engine.  Requires `maps_search_engine: nominatim`.
  """),
  "tiles": dict_with_order({
    # TODO - Make a basic small whole-world map
    "basic": {
      "url": f"{switnet_map_host_url}/nominatim.{maps_slow_data_date}.basic.sqlite",
      "details": fix_multiline_spacing("""
        Basic nominatim database. (California admin+natural for now.)
      """),
    },
    "full": {
      "url": f"{switnet_map_host_url}/nominatim.{maps_slow_data_date}.full.sqlite",
      "details": fix_multiline_spacing("""
        Full nominatim database
      """),
    },
  }, ["basic", "full"])
}

JSON_README = """
Catalog of the latest available IIAB Maps data:
https://github.com/iiab/iiab/blob/master/roles/maps/maps-catalog.json
ASSUME ALL OTHER COPIES of maps-catalog.json (INCLUDING THE ONE ON YOUR IIAB) ARE STALE AND OUT OF DATE!
Catalog Guide: https://github.com/iiab/iiab/blob/master/roles/maps/MAPS_CATALOG_DETAILS.md
Full Documentation: https://github.com/iiab/iiab/blob/master/roles/maps/README.md
Raw file listing: https://iiab.switnet.org/maps/2/
""".strip()

MAPS_CATALOG_DETAILS_README = """
This guide is for [`maps-catalog.json`](https://github.com/iiab/iiab/blob/master/roles/maps/maps-catalog.json),
which is the catalog of the latest data available for IIAB Maps.  The only truly valid version of this
guide is is [here](https://github.com/iiab/iiab/blob/master/roles/maps/MAPS_CATALOG_DETAILS.md).
ASSUME ALL OTHER COPIES (INCLUDING THE ONE ON YOUR IIAB) ARE STALE (OUT OF DATE!)

* [IIAB Maps Documentation](https://github.com/iiab/iiab/blob/master/roles/maps/README.md)
* [Raw file listing](https://iiab.switnet.org/maps/2/)
"""

catalog = {
    "vector": vector_tiles,
    "satellite": satellite_tiles,
    "terrain": terrain_tiles,
    "naturalearth6": naturalearth6_tiles,
    "static_search": static_search_data,
    "nominatim": nominatim_data,
}

for map_type in catalog:
    add_file_sizes(catalog[map_type]["tiles"])

open("maps-catalog.json", "w").write(json.dumps(
    {
        "README": json_comment(JSON_README),
        "data": {
            map_type: url_only(catalog[map_type]["tiles"])
            for map_type
            in catalog
        }
    }
, indent=4))

with open("MAPS_CATALOG_DETAILS.md", "w") as f:
    f.write(MAPS_CATALOG_DETAILS_README + "\n\n")
    for map_type in catalog:
        f.write(f"# {catalog[map_type]['title']}\n{catalog[map_type]['details']}\n\n---\n\n")
        for zoom, file in catalog[map_type]["tiles"].items():
            if file.get('hidden'):
                continue
            file_size = f" ({file['size']})" if 'size' in file else ""
            f.write(f"## `{catalog[map_type]['setting_name']}: {zoom}`{file_size}\n{file['details']}\n\n")
            if 'license' in file:
                f.write(f"{file['license']}\n\n")
            f.write("---\n\n")
