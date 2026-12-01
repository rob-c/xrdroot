"""The 3-D viewer: placed meshes shown in a page that turns, picks, cuts and pulls apart.

This is the engine under ROOT's ``TGLViewer`` (:mod:`xrdroot.pyroot.graphics.glviewer`):
:class:`Piece` and :func:`scene_data` are the scene as plain data, :class:`GLView` the
Qt widget that shows it. It knows nothing of ROOT's classes, which build the pieces.
"""

from __future__ import annotations

from .scene import CAMERAS, Piece, camera_data, scene_data
from .view import DEFAULTS, PICTURE_FORMATS, GLView

__all__ = ["CAMERAS", "DEFAULTS", "PICTURE_FORMATS", "GLView", "Piece", "camera_data",
           "scene_data"]  # fmt: skip
