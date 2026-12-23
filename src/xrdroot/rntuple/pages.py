"""ROOT's page storage, in :mod:`pyrootfile.rntuple.pages`; this module *is* that one.

Aliased rather than re-exported, so a deep import - ``from xrdroot.rntuple.pages
import RPage`` - finds the class by identity, exactly as it did before the page
storage moved out.
"""

from __future__ import annotations

import sys

from pyrootfile.rntuple import pages
from pyrootfile.rntuple.pages import (
    RCluster as RCluster,
)
from pyrootfile.rntuple.pages import (
    RClusterPool as RClusterPool,
)
from pyrootfile.rntuple.pages import (
    RColumn as RColumn,
)
from pyrootfile.rntuple.pages import (
    REntryRange as REntryRange,
)
from pyrootfile.rntuple.pages import (
    ROnDiskPage as ROnDiskPage,
)
from pyrootfile.rntuple.pages import (
    ROnDiskPageMap as ROnDiskPageMap,
)
from pyrootfile.rntuple.pages import (
    ROnDiskPageMapHeap as ROnDiskPageMapHeap,
)
from pyrootfile.rntuple.pages import (
    RPage as RPage,
)
from pyrootfile.rntuple.pages import (
    RPageAllocator as RPageAllocator,
)
from pyrootfile.rntuple.pages import (
    RPageAllocatorHeap as RPageAllocatorHeap,
)
from pyrootfile.rntuple.pages import (
    RPagePool as RPagePool,
)
from pyrootfile.rntuple.pages import (
    RPageRef as RPageRef,
)
from pyrootfile.rntuple.pages import (
    RPageSource as RPageSource,
)
from pyrootfile.rntuple.pages import (
    RPageSourceFile as RPageSourceFile,
)
from pyrootfile.rntuple.pages import (
    RSealedPage as RSealedPage,
)
from pyrootfile.rntuple.pages import (
    every_sealed_page as every_sealed_page,
)
from pyrootfile.rntuple.pages import (
    sealed_page as sealed_page,
)

sys.modules[__name__] = pages
