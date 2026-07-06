# -*- coding: utf-8 -*-
"""
Point Selector - QGIS Plugin
=============================

Selects point features that fall BETWEEN two user-picked points
(inclusive), ordered by a natural (alphanumeric) sort of a chosen
attribute field (e.g. a 'Name' field holding photo file names such
as ATV25_000078137.JPG).

Workflow
--------
1. User activates the plugin (toolbar icon / menu entry).
2. User picks the point layer and the "Name" field to sort by.
3. User clicks "Pick First Point" then clicks a point feature on the
   map canvas ("select the first point").
4. User clicks "Pick Second Point" then clicks another point feature
   on the map canvas ("select the second point").
5. Plugin sorts all features in the layer using a natural alphanumeric
   sort of the chosen field, finds the position of both picked
   features in that sorted sequence, and selects every feature between
   those two positions (inclusive of both).

Compatible with QGIS 3.22 and later (PyQGIS / PyQt5 & PyQt6 via
qgis.PyQt compatibility shim).
"""

import re

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import (
    QAction,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QListWidget,
    QGroupBox,
    QMessageBox,
    QFrame,
)

from qgis.core import (
    QgsProject,
    QgsWkbTypes,
    QgsSpatialIndex,
    QgsVectorLayer,
)
from qgis.gui import QgsMapToolEmitPoint


# --------------------------------------------------------------------------
# Natural (alphanumeric) sort helper
# --------------------------------------------------------------------------

def natural_sort_key(value):
    """
    Build a sort key so alphanumeric strings such as
    'ATV25_000078137.JPG' sort in a natural, human-expected order
    (numeric parts compared as numbers, not as text), instead of a
    purely lexicographic (character-by-character) sort.

    Example:
        ATV25_000078127.JPG
        ATV25_000078128.JPG
        ATV25_000078129.JPG
        ATV25_000078130.JPG   <- sorts correctly after 129, not before it
    """
    value = "" if value is None else str(value)
    parts = re.split(r'(\d+)', value)
    key = []
    for part in parts:
        if part == "":
            continue
        if part.isdigit():
            key.append((1, int(part), part))
        else:
            key.append((0, part.lower(), part))
    return key


# --------------------------------------------------------------------------
# Map tool used to pick a point feature on the canvas
# --------------------------------------------------------------------------

class PointPickMapTool(QgsMapToolEmitPoint):
    """Simple map tool: on click, reports the clicked map coordinate
    back to a callback. The dialog then finds the nearest feature."""

    def __init__(self, canvas, callback):
        super().__init__(canvas)
        self.canvas = canvas
        self.callback = callback

    def canvasReleaseEvent(self, event):
        map_point = self.toMapCoordinates(event.pos())
        self.callback(map_point)


# --------------------------------------------------------------------------
# Main dialog
# --------------------------------------------------------------------------

class PointSelectorDialog(QDialog):

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.canvas = iface.mapCanvas()

        self.setWindowTitle("Point Selector")
        self.setMinimumWidth(440)

        self.layer = None
        self.spatial_index = None
        self.index_layer = None

        self.picked_feature_1 = None
        self.picked_feature_2 = None

        self.old_map_tool = None
        self.pick_tool = PointPickMapTool(self.canvas, self._on_point_picked)
        self._picking_stage = None  # 'first' | 'second' | None

        self._build_ui()
        self._populate_layers()

    # ---------------------------------------------------------------- UI

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # -- Layer / field settings ------------------------------------
        settings_box = QGroupBox("Layer settings")
        form = QFormLayout()

        self.layer_combo = QComboBox()
        self.layer_combo.currentIndexChanged.connect(self._on_layer_changed)
        form.addRow("Point layer:", self.layer_combo)

        self.field_combo = QComboBox()
        self.field_combo.currentIndexChanged.connect(lambda _: self._refresh_name_dropdowns())
        form.addRow("Name field:", self.field_combo)

        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["Ascending", "Descending"])
        form.addRow("Sort order:", self.sort_combo)

        settings_box.setLayout(form)
        layout.addWidget(settings_box)

        # -- Status label -------------------------------------------------
        self.status_label = QLabel('Click "Pick First Point" to begin.')
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("font-weight: bold; padding: 4px;")
        layout.addWidget(self.status_label)

        # -- Pick on map ---------------------------------------------------
        pick_box = QGroupBox("Pick points on the map canvas")
        pick_layout = QHBoxLayout()

        col1 = QVBoxLayout()
        self.pick1_btn = QPushButton("Pick First Point")
        self.pick1_btn.clicked.connect(self._start_pick_first)
        self.first_label = QLabel("First: <not set>")
        col1.addWidget(self.pick1_btn)
        col1.addWidget(self.first_label)
        pick_layout.addLayout(col1)

        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        pick_layout.addWidget(sep)

        col2 = QVBoxLayout()
        self.pick2_btn = QPushButton("Pick Second Point")
        self.pick2_btn.clicked.connect(self._start_pick_second)
        self.second_label = QLabel("Second: <not set>")
        col2.addWidget(self.pick2_btn)
        col2.addWidget(self.second_label)
        pick_layout.addLayout(col2)

        pick_box.setLayout(pick_layout)
        layout.addWidget(pick_box)

        # -- Optional manual pick (dropdown fallback) ----------------------
        manual_box = QGroupBox("Or choose names directly (optional)")
        manual_layout = QFormLayout()
        self.name1_combo = QComboBox()
        self.name1_combo.setEditable(True)
        self.name2_combo = QComboBox()
        self.name2_combo.setEditable(True)
        manual_layout.addRow("First name:", self.name1_combo)
        manual_layout.addRow("Second name:", self.name2_combo)
        manual_box.setLayout(manual_layout)
        layout.addWidget(manual_box)

        # -- Result list -----------------------------------------------
        layout.addWidget(QLabel("Selected point names (in chosen sort order):"))
        self.result_list = QListWidget()
        layout.addWidget(self.result_list)

        # -- Action buttons ----------------------------------------------
        action_layout = QHBoxLayout()
        self.select_btn = QPushButton("Select Range")
        self.select_btn.clicked.connect(self.select_range)
        self.clear_btn = QPushButton("Clear Selection")
        self.clear_btn.clicked.connect(self.clear_selection)
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.close)
        action_layout.addWidget(self.select_btn)
        action_layout.addWidget(self.clear_btn)
        action_layout.addWidget(self.close_btn)
        layout.addLayout(action_layout)

    # ------------------------------------------------------------ layers

    def _populate_layers(self):
        current_id = self.layer_combo.currentData() if self.layer_combo.count() else None
        self.layer_combo.blockSignals(True)
        self.layer_combo.clear()
        for lyr in QgsProject.instance().mapLayers().values():
            if isinstance(lyr, QgsVectorLayer) and lyr.geometryType() == QgsWkbTypes.PointGeometry:
                self.layer_combo.addItem(lyr.name(), lyr.id())
        self.layer_combo.blockSignals(False)

        if self.layer_combo.count() == 0:
            self.status_label.setText("No point layers found in the project. Add a point layer and reopen.")
            self.layer = None
            return

        restore_index = 0
        if current_id:
            idx = self.layer_combo.findData(current_id)
            if idx >= 0:
                restore_index = idx
        self.layer_combo.setCurrentIndex(restore_index)
        self._on_layer_changed(restore_index)

    def _on_layer_changed(self, index):
        layer_id = self.layer_combo.currentData()
        self.layer = QgsProject.instance().mapLayer(layer_id) if layer_id else None
        self.spatial_index = None
        self.index_layer = None
        self.picked_feature_1 = None
        self.picked_feature_2 = None
        self.first_label.setText("First: <not set>")
        self.second_label.setText("Second: <not set>")
        self.result_list.clear()

        self.field_combo.blockSignals(True)
        self.field_combo.clear()

        if self.layer is not None:
            field_names = [f.name() for f in self.layer.fields()]
            self.field_combo.addItems(field_names)
            if "Name" in field_names:
                self.field_combo.setCurrentIndex(field_names.index("Name"))
        self.field_combo.blockSignals(False)

        self._refresh_name_dropdowns()

    def _refresh_name_dropdowns(self):
        self.name1_combo.clear()
        self.name2_combo.clear()
        if self.layer is None or not self.field_combo.currentText():
            return
        field = self.field_combo.currentText()
        try:
            names = sorted(
                {str(f[field]) for f in self.layer.getFeatures() if f[field] is not None},
                key=natural_sort_key,
            )
        except KeyError:
            names = []
        self.name1_combo.addItems(names)
        self.name2_combo.addItems(names)

    # -------------------------------------------------------------- pick

    def _start_pick_first(self):
        if not self._check_layer():
            return
        self._picking_stage = "first"
        self.status_label.setText("Select the first point: click a point feature on the map.")
        self._activate_pick_tool()

    def _start_pick_second(self):
        if not self._check_layer():
            return
        self._picking_stage = "second"
        self.status_label.setText("Select the second point: click a point feature on the map.")
        self._activate_pick_tool()

    def _check_layer(self):
        if self.layer is None:
            QMessageBox.warning(self, "Point Selector", "Please choose a point layer first.")
            return False
        if not self.field_combo.currentText():
            QMessageBox.warning(self, "Point Selector", "Please choose a name field first.")
            return False
        return True

    def _activate_pick_tool(self):
        current_tool = self.canvas.mapTool()
        if current_tool is not self.pick_tool:
            self.old_map_tool = current_tool
        self.canvas.setMapTool(self.pick_tool)
        # Bring QGIS main window forward so the user can click the canvas.
        self.iface.mainWindow().raise_()
        self.iface.mainWindow().activateWindow()

    def _on_point_picked(self, map_point):
        feature = self._find_nearest_feature(map_point)

        # restore whatever map tool was active before picking
        if self.old_map_tool is not None:
            self.canvas.setMapTool(self.old_map_tool)

        # bring the dialog back to the front
        self.raise_()
        self.activateWindow()

        if feature is None:
            self.status_label.setText("No point feature found near the click location. Try again.")
            self._picking_stage = None
            return

        field = self.field_combo.currentText()
        field_names = feature.fields().names()
        name_value = str(feature[field]) if field in field_names else str(feature.id())

        if self._picking_stage == "first":
            self.picked_feature_1 = feature
            self.first_label.setText("First: {}".format(name_value))
            idx = self.name1_combo.findText(name_value)
            if idx >= 0:
                self.name1_combo.setCurrentIndex(idx)
            else:
                self.name1_combo.setEditText(name_value)
            self.status_label.setText(
                'First point set to "{}". Now click "Pick Second Point".'.format(name_value)
            )
        elif self._picking_stage == "second":
            self.picked_feature_2 = feature
            self.second_label.setText("Second: {}".format(name_value))
            idx = self.name2_combo.findText(name_value)
            if idx >= 0:
                self.name2_combo.setCurrentIndex(idx)
            else:
                self.name2_combo.setEditText(name_value)
            self.status_label.setText(
                'Second point set to "{}". Click "Select Range" to select the points in between.'.format(name_value)
            )

        self._picking_stage = None

    def _find_nearest_feature(self, map_point):
        if self.layer is None:
            return None
        if self.spatial_index is None or self.index_layer != self.layer:
            self.spatial_index = QgsSpatialIndex(self.layer.getFeatures())
            self.index_layer = self.layer

        nearest_ids = self.spatial_index.nearestNeighbor(map_point, 1)
        if not nearest_ids:
            return None
        fid = nearest_ids[0]
        feature = self.layer.getFeature(fid)
        if not feature.isValid():
            return None
        return feature

    # ------------------------------------------------------------ select

    def select_range(self):
        if not self._check_layer():
            return

        field = self.field_combo.currentText()

        name1 = self.name1_combo.currentText().strip()
        name2 = self.name2_combo.currentText().strip()

        if not name1 or not name2:
            QMessageBox.warning(
                self, "Point Selector",
                "Please pick both a first and second point (via the map or the dropdowns)."
            )
            return

        all_features = list(self.layer.getFeatures())
        if not all_features:
            QMessageBox.warning(self, "Point Selector", "The selected layer has no features.")
            return

        sorted_feats = sorted(all_features, key=lambda f: natural_sort_key(f[field]))
        if self.sort_combo.currentText() == "Descending":
            sorted_feats.reverse()

        names_sorted = [str(f[field]) for f in sorted_feats]

        if name1 not in names_sorted:
            QMessageBox.warning(
                self, "Point Selector",
                'Name "{}" was not found in field "{}".'.format(name1, field)
            )
            return
        if name2 not in names_sorted:
            QMessageBox.warning(
                self, "Point Selector",
                'Name "{}" was not found in field "{}".'.format(name2, field)
            )
            return

        idx1 = names_sorted.index(name1)
        idx2 = names_sorted.index(name2)

        lo, hi = min(idx1, idx2), max(idx1, idx2)
        selected_feats = sorted_feats[lo:hi + 1]
        selected_ids = [f.id() for f in selected_feats]

        self.layer.removeSelection()
        self.layer.selectByIds(selected_ids)

        self.result_list.clear()
        for f in selected_feats:
            self.result_list.addItem(str(f[field]))

        self.status_label.setText(
            '{} point(s) selected between "{}" and "{}".'.format(len(selected_ids), name1, name2)
        )

        self.canvas.zoomToSelected(self.layer)
        self.canvas.refresh()

    def clear_selection(self):
        if self.layer is not None:
            self.layer.removeSelection()
        self.result_list.clear()
        self.status_label.setText("Selection cleared.")

    # ------------------------------------------------------------- close

    def closeEvent(self, event):
        if self.canvas.mapTool() is self.pick_tool and self.old_map_tool is not None:
            self.canvas.setMapTool(self.old_map_tool)
        super().closeEvent(event)


# --------------------------------------------------------------------------
# Plugin class (registered with QGIS)
# --------------------------------------------------------------------------

class PointSelectorPlugin:
    """QGIS Plugin Implementation for Point Selector."""

    def __init__(self, iface):
        self.iface = iface
        self.actions = []
        self.menu = "&Point Selector"
        self.dialog = None

    def initGui(self):
        icon = QIcon(":/images/themes/default/mIconPointLayer.svg")
        self.action = QAction(icon, "Point Selector", self.iface.mainWindow())
        self.action.setWhatsThis("Select point features between two picked points")
        self.action.setStatusTip("Select point features between two picked points")
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu(self.menu, self.action)
        self.actions.append(self.action)

    def unload(self):
        for action in self.actions:
            self.iface.removePluginMenu(self.menu, action)
            self.iface.removeToolBarIcon(action)
        self.actions = []
        if self.dialog is not None:
            self.dialog.close()
            self.dialog = None

    def run(self):
        if self.dialog is None:
            self.dialog = PointSelectorDialog(self.iface, self.iface.mainWindow())
        else:
            self.dialog._populate_layers()
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()