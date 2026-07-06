# Point Selector

## Overview

Point Selector is a QGIS plugin that allows users to select all point features located between two chosen points in a layer.

Instead of relying on geographic distance, the plugin uses a natural alphanumeric sort order of a selected attribute field (for example, photo names such as:

ATV25_000078127.JPG

ATV25_000078128.JPG

ATV25_000078129.JPG

ATV25_000078130.JPG

).

The plugin then selects every feature that falls between the chosen start and end points in that sorted sequence.

---

## Features

* Supports all point vector layers in the current QGIS project.
* Natural alphanumeric sorting.
* Ascending and descending sort options.
* Interactive point picking directly from the map canvas.
* Manual feature selection through dropdown lists.
* Automatic zoom to selected features.
* Compatible with QGIS 3.22 and later.
* Works with PyQt5 and PyQt6 through QGIS compatibility libraries.

---

## Workflow

### Method 1: Pick Features from the Map

1. Open the Point Selector plugin.
2. Select a point layer.
3. Select the attribute field used for sorting.
4. Click **Pick First Point**.
5. Click a point feature on the map canvas.
6. Click **Pick Second Point**.
7. Click another point feature on the map canvas.
8. Click **Select Range**.
9. The plugin selects all features between the two points (inclusive).

---

### Method 2: Select Names Manually

1. Open the plugin.
2. Choose the point layer.
3. Select the sorting field.
4. Select the first feature name from the dropdown.
5. Select the second feature name from the dropdown.
6. Click **Select Range**.

---

## Sorting Logic

The plugin uses natural sorting rather than standard text sorting.

Example:

Natural Order:

ATV25_000078127.JPG

ATV25_000078128.JPG

ATV25_000078129.JPG

ATV25_000078130.JPG

This ensures that numeric portions are compared as numbers rather than text strings.

---

## Requirements

* QGIS 3.22 or later
* Python 3.x
* Point Vector Layer

---

## Installation

1. Download the plugin package.

2. Open QGIS.

3. Navigate to:

   Plugins → Manage and Install Plugins → Install from ZIP

4. Select the plugin ZIP file.

5. Install and enable the plugin.

---

## Typical Use Cases

* Geotagged photo management.
* Survey point selection.
* Utility pole inspections.
* Road asset inventories.
* Sequential field data collection.
* Quality control and verification workflows.

---

## License

GNU General Public License (GPL)

---

## Author

MOURYA ACHAR
