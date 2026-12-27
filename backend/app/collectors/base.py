from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SourceFileEntry:
    relative_path: str
    absolute_path: Path
    language: str
    extension: str
    size_bytes: int


@dataclass
class AnalysisContext:
    """Shared context passed to every registered metric collector."""

    repository_id: str
    version_ref: str
    commit_sha: str | None
    checkout_path: Path
    source_files: list[SourceFileEntry]
    repository_config: dict[str, Any] = field(default_factory=dict)
    git_history: dict[str, Any] = field(default_factory=dict)
    github_data: dict[str, Any] = field(default_factory=dict)
    baselines: dict[str, Any] = field(default_factory=dict)


@dataclass
class CollectorResult:
    """Standardized output contract returned by all metric collectors."""

    collector_id: str
    category: str
    status: str  # "completed" | "not_implemented" | "failed"
    summary: dict[str, Any] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)
    message: str | None = None


class BaseMetricCollector(ABC):
    """Base interface that metric collectors implement to plug into analysis."""

    collector_id: str = ""
    category: str = ""
    name: str = ""
    description: str = ""
    implemented: bool = False

    @abstractmethod
    def collect(self, context: AnalysisContext) -> CollectorResult:
        """Compute metrics for the checked-out repository version."""


class CollectorRegistry:
    """Registry that manages active and planned metric collectors."""

    def __init__(self) -> None:
        self._collectors: dict[str, BaseMetricCollector] = {}

    def register(self, collector: BaseMetricCollector) -> None:
        if not collector.collector_id:
            raise ValueError("Collector must define a non-empty collector_id.")
        self._collectors[collector.collector_id] = collector

    def list_collectors(self) -> list[BaseMetricCollector]:
        return list(self._collectors.values())

    def get(self, collector_id: str) -> BaseMetricCollector | None:
        return self._collectors.get(collector_id)

    def run_all(
        self,
        context: AnalysisContext,
        collector_ids: list[str] | None = None,
    ) -> list[CollectorResult]:
        targets = (
            [self._collectors[cid] for cid in collector_ids if cid in self._collectors]
            if collector_ids
            else list(self._collectors.values())
        )
        results: list[CollectorResult] = []
        for collector in targets:
            results.append(collector.collect(context))
        return results
