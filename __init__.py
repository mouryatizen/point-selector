# -*- coding: utf-8 -*-
"""
Point Selector
--------------
QGIS plugin entry point.

This file must contain a classFactory function which QGIS calls to
instantiate the plugin. It is loaded first by the QGIS plugin loader.

Compatible with QGIS 3.22 and later.
"""


def classFactory(iface):
    """Load PointSelectorPlugin class from file point_selector_plugin.py.

    :param iface: A QGIS interface instance.
    :type iface: QgsInterface
    """
    from .point_selector_plugin import PointSelectorPlugin
    return PointSelectorPlugin(iface)