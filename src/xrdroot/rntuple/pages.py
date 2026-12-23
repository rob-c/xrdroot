"""ROOT's page storage, in :mod:`pyrootfile.rntuple.pages`; this module *is* that one.

Aliased rather than re-exported, so a deep import - ``from xrdroot.rntuple.pages
import RPage`` - finds the class by identity, exactly as it did before the page
storage moved out.
"""

from __future__ import annotations

import sys

from pyrootfile.rntuple import pages

sys.modules[__name__] = pages
