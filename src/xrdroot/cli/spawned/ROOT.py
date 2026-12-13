"""``import ROOT`` in a process that a PyROOT script starts.

``multiprocessing`` starts a process by running the script again up to its ``__main__``, in a
new interpreter that is given this one's ``sys.path`` and nothing else of it - so the ``ROOT``
that ``xrdroot run`` put in ``sys.modules`` is not there, and the ``LocalCluster`` of a
distributed ``RDataFrame`` could start no worker. This directory is on the path for that: the
module Python finds here makes way for the real one as it is imported.
"""

from xrdroot.cli.shims import install_cppyy, install_root

install_root()
install_cppyy()
