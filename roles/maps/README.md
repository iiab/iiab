# IIAB Maps

[Internet-in-a-Box (IIAB)](https://internet-in-a-box.org/) Maps is similar to Google Maps, but better suited for schools: it works offline (including satellite photos, and 3D terrain) and avoids all advertising!

The new IIAB Maps (as of 2025 and 2026) lets you choose among multiple quality options — in each of these 4 areas — because we know your disk space is limited:

- [OpenStreetMap or Natural Earth](#whats-a-minimum-iiab-maps-install) (vector)
- [Satellite Photos](#whats-a-minimum-iiab-maps-install) (raster)
- [Terrain](#how-do-i-install-3d-terrain) (optional 3D elevation data)
- ​[Map Search](#how-do-i-install-map-search) (e.g. to find cities and towns)

NEW: Do you want vivid detail in specific areas, in addition to the above global maps?  IIAB implementers/operators can download "[Full Quality Regions](#full-quality-regions)" for parts of the world that are especially important to their community.  These high-res rectangular regions provide _maximum_ graphical detail, without using up too much disk space.

Follow the instructions below, so that your IIAB users will be able browse IIAB Maps at http://box/maps or http://10.10.10.10/maps

## What's a minimum IIAB Maps install?

You need to decide (A) how much global vector detail... and (B) how much global satellite photo detail... your community needs!

Here are 3 examples below, to help you decide what you'll put in [/etc/iiab/local_vars.yml](https://wiki.iiab.io/go/FAQ#What_is_local_vars.yml_and_how_do_I_customize_it?) (do this before installing IIAB software!)

1. If you want **~151 MB** = 85 MB vector (Lower detail, up to [zoom level](https://wiki.openstreetmap.org/wiki/Zoom_levels) 8 [users can overzoom to zoom 12], from [Natural Earth](https://www.naturalearthdata.com/) a.k.a. "nat-z8") + 66 MB satellite (up to zoom 6):

   ```
   osm_vector_maps_install: False
   osm_vector_maps_enabled: False

   maps_install: True
   maps_enabled: True

   maps_vector_zoom: nat-z8
   maps_satellite_zoom: 6-iiab
   ```

![Vector Natural Earth](README-assets/vector/vector-nat-z08.png)
![Satellite Zoom 7](README-assets/satellite/satellite-z07.png)

2. Or if you want **~10.9 GB** = 8.3 GB vector (Higher detail, up to zoom 11 [users can overzoom to zoom 15], from OpenStreetMap) + 2.6 GB satellite (up to zoom 9), include:

   ```
   maps_vector_zoom: 11
   maps_satellite_zoom: 9-iiab
   ```

![Vector OSM Zoom 11](README-assets/vector/vector-osm-z11.png)
![Satellite Zoom 9](README-assets/satellite/satellite-z09.png)

3. Or if you want **~167 GB** = 80 GB vector (Higher detail, up to zoom 14 [users can overzoom to zoom 18], including 3D buildings, from OpenStreetMap) + 87 GB satellite (up to zoom 12), include:

   ```
   maps_vector_zoom: 14
   maps_satellite_zoom: 12-iiab
   ```

![Vector OSM Full Zoom](README-assets/vector/vector-osm-z14.png)
![Satellite Full Zoom](README-assets/satellite/satellite-z12.png)

See `vector` and `satellite` [here](https://github.com/iiab/iiab/blob/master/roles/maps/MAPS_CATALOG_DETAILS.md) for all valid values.

*NOTE: The satellite data is licensed "NonCommercial" under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) with the exception of IIAB Satellite zoom levels 0-6 which is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). To use this option and avoid the NonCommercial license on the worldwide map, use the following setting:*

  ```
  maps_satellite_zoom: 6-iiab
  ```

*FYI [Full Quality Regions](#full-quality-regions) will still download and display full quality satellite data, which again is licensed as NonCommercial.*

## How do I install 3D Terrain?

To add 3D (three-dimensional) terrain files, you can set this optional setting.

PREREQ: Confirm that at least a [minimum IIAB Maps](#whats-a-minimum-iiab-maps-install) is installed!

1. If you want **~980 MB** terrain maps (up to zoom 7), include:

   ```
   maps_terrain_zoom: 7
   ```

![Terrain Zoom 7](README-assets/terrain/terrain-z07.png)

2. If you want **~6.4 GB** terrain maps ([up to zoom 8](README-assets/terrain/terrain-z08.png)), include:

   ```
   maps_terrain_zoom: 8
   ```

3. If you want **~29 GB** terrain maps ([up to zoom 9](README-assets/terrain/terrain-z09.png)), include:

   ```
   maps_terrain_zoom: 9
   ```

4. If you want **~106 GB** terrain maps (up to zoom 10), include:

   ```
   maps_terrain_zoom: 10
   ```

![Terrain Full Zoom](README-assets/terrain/terrain-z10.png)

See `terrain` [here](https://github.com/iiab/iiab/blob/master/roles/maps/MAPS_CATALOG_DETAILS.md) for all valid values.

### How do I view 3D Terrain?

After 3D terrain is installed, enable it by clicking the "mountains" square button, in the top-right.

Then tilt the map by holding down the **Ctrl** key on your keyboard while dragging your mouse (or drag with two fingers, if on a mobile device!)

GURU TIP: You may find that when looking at mountains, high-quality satellite imagery may compensate for low-quality terrain, and vice versa.

## How do I install Map Search?

PREREQ: Confirm that at least a [minimum IIAB Maps](#whats-a-minimum-iiab-maps-install) is installed!

### Low-power Search

This option is good for all devices.  Fast and simple, but limited features.

Allows users to search for any of 165,623 cities and towns with population 1000 or higher (**~35MB**).

   ```
   maps_search_engine: static
   maps_search_static_db: pop-1k-cities
   ```

![Search](README-assets/search.png)
![Search Result](README-assets/search-result.png)

### High-power Search (experimental)

These options are not recommended for very low-power devices such as Raspberry Pi [Zero 2 W](https://www.raspberrypi.com/products/raspberry-pi-zero-2-w/), though this might change.

As of April 2026, it includes only administrative (i.e. political) regions and natural features.

1. For **~640 MB** "small" search (only California as of April 2026):

   ```
   maps_search_engine: nominatim
   maps_search_nominatim_db: basic
   ```

2. For **~67 GB** "full" (planet-wide) search:

   ```
   maps_search_engine: nominatim
   maps_search_nominatim_db: full
   ```

## Full Quality Regions

You can download rectangular "Full Quality Regions" (FQRs) to supplement your lower-resolution world map.  The goal is to provide your community with the latest high-res vector, satellite and 3D terrain data for the regions they care about most.

DETAILS: IIAB's downloadable regions (FQRs) include OpenStreetMap vector data up to [zoom level](https://wiki.openstreetmap.org/wiki/Zoom_levels) 14 (overzoomable to about zoom level 18), satellite photo data up to zoom level 13, and 3D terrain up to zoom level 10.  (As of April 2026, [Map Search data](#how-do-i-install-map-search) is not yet affected, no matter how many FQR regions you download!)

*NOTE: The satellite data is licensed "NonCommercial" under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).*

### How big will these files be?

| | 100&nbsp;km&nbsp;×&nbsp;100&nbsp;km URBAN [example](https://opencagedata.com/tools/bounds-finder#76.6942553,28.1845497,77.7196694,29.0845497) | 100&nbsp;km&nbsp;×&nbsp;100&nbsp;km MOUNTAINS [example](https://opencagedata.com/tools/bounds-finder#84.4154371,28.0376883,85.4394215,28.9376883) | 1000&nbsp;km&nbsp;×&nbsp;1000&nbsp;km ISLANDS [example](https://opencagedata.com/tools/bounds-finder#-76.8383789,16.2146745,-67.2163479,25.2146745) | 1000&nbsp;km&nbsp;×&nbsp;1000&nbsp;km RURAL [example](https://opencagedata.com/tools/bounds-finder#101.5270099,62.4567592,124.5198784,71.4567592) |
| ---: | :---: | :---: | :---: | :---: |
| OSM Vector Data (MB)                                 | 39  | 13  | 119 | 91   |
| Satellite&nbsp;Photos, Depth&nbsp;Sounding&nbsp;(MB) | 19  | 16  | 207 | 2369 |
| 3D Terrain (MB)                                      | 1.5 | 2.8 | 126 | 381  |
| **FQR TOTAL (MB)**                                   | 58  | 32  | 451 | 2840 |

### Prerequisites

1. Confirm that at least a [minimum IIAB Maps](#whats-a-minimum-iiab-maps-install) is installed.

2. Check that your IIAB has the following setting:  (e.g. in [/etc/iiab/local_vars.yml](https://wiki.iiab.io/go/FAQ#What_is_local_vars.yml_and_how_do_I_customize_it?))

   ```
   maps_region_downloader: True
   ```

3. If your IIAB doesn't have the above setting, then you need to enact it, and then run:

   ```
   cd /opt/iiab/iiab
   sudo ./runrole --reinstall maps
   ```

### How do I download a Full Quality Region?

Open your IIAB Maps, e.g. by browsing to http://box/maps or http://10.10.10.10/maps

Look for these buttons in the top-left of your map. Click the top one to enter "drawing" mode:

![Download Button](README-assets/fqr-downloader-selected.png)

(The button will turn orange and your mouse pointer should change.  GURU TIP: Because of [180th meridian issues](https://github.com/iiab/iiab/pull/4418), selecting this will automatically turn off "globe" [spherical] view.  You can turn it back on [by clicking the "globe" button in the top-right] once you've started your download below.)

Now draw a rectangle that represents the region you want to download.  To draw, click one corner of the rectangle and then the opposite corner.  **(Make sure to only click, do not drag!)**

Once you have a rectangle, you'll immediately see a pop-up in the middle of it:

![Download Popup](README-assets/download-popup.png)

Follow the instructions on the pop-up to download your region.

### How do I view Full Quality Regions?

Look for rectangles on your map, and zoom in there!

If a downloaded rectangle region contains mountains, also take a look at its [3D terrain](#how-do-i-view-3D-terrain).

### How do I delete a Full Quality Region?

Look for these buttons in the top-left of your map.  Click the bottom one to enter "delete" mode:

![Delete Button](README-assets/fqr-deleter-selected.png)

(The button will turn orange and your mouse pointer should change.)

You can then click on a region you want to delete.  It will bring up a pop-up with instructions on how to delete the region.

### Overlapping Regions

At the moment, overlapping regions are not allowed.  However, if you find that you want to expand a region, you can always delete it and download a larger one instead.

### Final Setup for Users

Once your Full Quality Regions are in place and ready for others to browse, you can turn off downloading of additional regions in `/etc/iiab/local_vars.yml` by setting:

```
maps_region_downloader: False
```

Finalize the setting by reinstalling the `maps` role:

```
cd /opt/iiab/iiab
sudo ./runrole --reinstall maps
```

Once that completes, the Download and Delete buttons should be gone (for anybody who reloads http://box/maps or http://10.10.10.10/maps).

## Testing

If you are installing IIAB Maps for testing purposes (QA, CI, etc), there are "ultra-small" maps that you can install.  These are too small[*] for useful map browsing, but still usable enough for QA testers.

[*] Grand total disk usage is [~66 MB instead of the ~312 MB delivered by default_vars.yml](https://github.com/iiab/iiab/pull/4324), as of March 2026.

   ```
   maps_ne6_zoom: 4-ci

   maps_vector_zoom: 1-ci
   maps_satellite_zoom: 4-ci
   maps_satellite_fqr_type: s2maps

   maps_search_engine: static
   maps_search_static_db: pop-100k-cities

   maps_region_downloader: True
   ```

## Installation Tips

For large file downloads:

* If there is an interruption and you need to run it again, it should resume where it left off.
* If you want to see download progress, read the Ansible output for instructions.

## How to change or upgrade your IIAB Maps

Your IIAB Maps **software**, **data**, and **settings** can be updated separately or together.

If your IIAB was installed many months ago (or many years ago), it's far better to start from scratch than to update your **software**. See: [installing a completely new version of IIAB](https://wiki.iiab.io/go/FAQ#Is_a_quick_installation_possible?).

If your IIAB was installed quite recently, it's usually safe to update your IIAB **software**: (at your own risk, if your IIAB is online, and has enough disk space!)

```
cd /opt/iiab/iiab
sudo git pull
```

To update your **settings**, you can [change any IIAB Maps variables](#whats-a-minimum-iiab-maps-install) in `/etc/iiab/local_vars.yml`.

To have access to newer map **data** for your __global basemaps__, simply delete `/library/www/maps/maps-catalog-global-orig.json`. (Full Quality Region updates always download the latest available data)

You can now "reinstall" IIAB Maps to enact any of the above changes, by running:

```
sudo ./runrole maps --reinstall
```

## Further options & detail:

* [Values for `*_zoom` variables](https://github.com/iiab/iiab/blob/master/roles/maps/MAPS_CATALOG_DETAILS.md)
* [Other map variables](https://github.com/iiab/iiab/blob/master/roles/maps/defaults/main.yml) originally based on [PR #4120](https://github.com/iiab/iiab/pull/4120) from Oct/Nov 2025
* Map data files are updated quasi-monthly here, since 2026-04-14: https://iiab.switnet.org/maps/2/
* IIAB integration thanks to [Dan Krol](https://github.com/orblivion)
* [Details on data file specs and naming conventions](https://github.com/iiab/iiab/blob/master/roles/maps/FORMAT.md)

### How to speed up or monitor Full Quality Region downloads

IIAB Maps downloads Full Quality Regions with a [custom build of go-pmtiles](https://github.com/chapmanjacobd/go-pmtiles) (upstream `v1.31.2` plus [parallel range downloads](https://github.com/chapmanjacobd/go-pmtiles/pull/1), [resumable downloads with JSON progress](https://github.com/chapmanjacobd/go-pmtiles/pull/2) and a [skip of map files that are already complete](https://github.com/chapmanjacobd/go-pmtiles/pull/3)). Compared with stock go-pmtiles:

* Downloads are about 2x faster with the same 4 download threads ([benchmarks](https://github.com/iiab/iiab/pull/4565)).
* If a download is interrupted, run the same command again and it continues where it stopped. The map files that are already complete are not downloaded again. If you choose a different rectangle instead, the download starts over.
* To delete an unfinished download, run `sudo /opt/iiab/maps/tile-extract/tile-extract.py delete <name>` (add `--yes` to delete without a question).

Two options change how `tile-extract.py` runs the download (`tile-extract.py extract -h` lists all options):

```
sudo /opt/iiab/maps/tile-extract/tile-extract.py extract <name> <bbox> --threads 8
```

* `--threads N` (or the environment variable `IIAB_PMTILES_DOWNLOAD_THREADS`): number of parallel connections. The default is 4, which is safe on most devices and links. On a good link, try 8: it was the fastest in our tests ([benchmarks](https://github.com/iiab/iiab/pull/4565)), and more was not faster. Use fewer on a weak device or a slow link. If you try 8, please report your device, link and speed in an [IIAB issue](https://github.com/iiab/iiab/issues), so that the default can come from tests outside a lab.
* `--progress json` (or `IIAB_PMTILES_PROGRESS=json`): replace the progress bar with one JSON line per second on stdout (`phase`, `bytes_done`, `bytes_total`, `speed_bps`, `eta_s`, and `exit_code` on the last line). This is for a program that runs the download and shows its own progress.

A program can also add `--yes` (or the older `noninteractive`), so that `tile-extract.py` asks no questions. `<bbox>` can also be given as `--bbox=<bbox>`. The environment variables still work; since `sudo` drops environment variables, put them after `sudo`.

To go back to stock go-pmtiles, point `maps_tools.pmtiles.releases` in [defaults/main.yml](defaults/main.yml) at the [protomaps releases](https://github.com/protomaps/go-pmtiles/releases) and their checksums.

### How to hide or restyle Full Quality Region boundary rectangles

Full Quality Regions are indicated by a bright green rectangle (see above). If this isn't the color scheme you're looking for, you can adjust it by looking for the following lines in `/library/www/maps/index.html` on your IIAB, (_after_ maps installation):

https://github.com/iiab/iiab/blob/1eb38ad417f4e0c28062fdc4e47e3b2e5cdcadaf/roles/maps/templates/index.html.j2#L479-L493

(hint: search for `~`, there's not much of that in this file)

The first `addLayer` command describes the main colored rectangle. The second `addLayer` is a slightly thinner black strip on top of the colored rectangle, just to make sure there's enough contrast to see it. You can adjust `line-color` (hex colors, just like HTML), `line-width`, and even `line-opacity` (on a scale from 0 - 1) to make it more faded out or altogether invisible.

Examples:

* Set `'line-color': '#FF0000'` on the first `addLayer` to make the rectangles red.
* Set `'line-opacity': 0` on the second `addLayer` to get rid of the black strip.
* Set `'line-opacity': 0` on both `addLayer`s to get rid of the rectangle entirely.

NOTE: If you `sudo runrole --reinstall maps` afterwards, you will lose your changes.

## Next Steps

What I hope to be working on in the next few months

~**March 2026**:~

* Search fixes (search for two-letter words)
* Smarter sorting (Distance, word length)
* Region downloader (Better error messages, pick download mirror randomly)

~**April 2026**:~

* Adding more data to static search
    * Add natural features, historical places, etc
    * Search optimizations for large databases
    * Sorting non-cities (natural feature, etc) vs cities.  Cannot rely on population anymore.
    * Even if this becomes "big", we should keep a small database around as an option.

~**May 2026**:~

* Split search by region and include as part of "Full Quality Region" downloads
    * (assuming the database is big enough to merit splitting)
* UI improvements (Out-of-Box Experience, Navigating regions, Buttons, Searching while viewing a region)

**June 2026**:

- TBA

**July 2026**:

- TBA

**August 2026**:

- TBA

## Extra attributions:

* UI
  * https://github.com/maps-black/maps.black#readme
  * https://github.com/maplibre/maplibre-gl-js
  * https://github.com/maplibre/maplibre-gl-geocoder?tab=ISC-1-ov-file#readme
  * https://github.com/watergis/maplibre-gl-terradraw
* Search (for now):
  * https://github.com/osm-search/Nominatim?tab=GPL-3.0-1-ov-file#readme
  * https://github.com/jacopofar/static-osm-indexer/?tab=readme-ov-file#licensing-anc-crediting (some pieces and inspiration taken from this project)
* Tiles:
  * Maps.black tiles: See [here](https://maps.black/#data) and [here](https://maps.black/#licenses)
  * IIAB Satellite tiles: zoom levels 0-6 are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), zoom levels 7-13 are [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).  Made with [satmaps](https://github.com/chapmanjacobd/satmaps) from Copernicus Sentinel data 2025 (modified) and the [GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29).
* Tile processing:
  * https://github.com/protomaps/go-pmtiles
* Other credits: https://github.com/iiab/iiab/blob/master/roles/www_base/files/html/html/credits.html
