"""``RooFit::MultiProcess`` configuration for translated RooFit tests.

The production multiprocess backend forks workers through ZMQ; xrdroot
evaluates the likelihood in this process. The configuration entry points still
exist because ROOT's own tests set the task counts before constructing a
``LikelihoodWrapper``.
"""

from __future__ import annotations

import os
from typing import Any

__all__ = ["Config", "MultiProcess"]


class _LikelihoodJob:
    """The event and component task counts a new likelihood job reads."""

    #: Automatic task counts use one event task and one component task per worker.
    automaticNEventTasks = 0
    automaticNComponentTasks = 0
    defaultNEventTasks = 0
    defaultNComponentTasks = 0


class Config:
    """``RooFit::MultiProcess::Config``: the global task and worker settings."""

    LikelihoodJob = _LikelihoodJob
    _defaultNWorkers = os.cpu_count() or 1
    _timingAnalysis = False

    @staticmethod
    def setDefaultNWorkers(N_workers: int) -> None:
        """Set the worker count; ROOT ignores zero."""
        value = int(N_workers)
        if value:
            Config._defaultNWorkers = value

    @staticmethod
    def getDefaultNWorkers() -> int:
        """The worker count a newly started job would use."""
        return Config._defaultNWorkers

    @staticmethod
    def setTimingAnalysis(timingAnalysis: Any) -> None:
        """Record whether per-task timings are requested."""
        Config._timingAnalysis = bool(timingAnalysis)

    @staticmethod
    def getTimingAnalysis() -> bool:
        """Whether per-task timings are requested."""
        return Config._timingAnalysis


class MultiProcess:
    """``RooFit::MultiProcess``: the configuration namespace itself."""

    Config = Config
