"""Detector interface."""

from __future__ import annotations

from typing import Protocol

from ..types import Span


class Detector(Protocol):
    """Finds PII spans. Labels are piily.policy names.

    A baseline detector and a PiiLy model with the mask policy "legacy" give v0 labels (MUST_MASK or OPTIONAL).
    A PiiLy model of the label space v1 or v2 with another mask policy ("default", "all", a preset of v2) gives the
    class names of its label space (PERSON_NAME, DEVICE_ID, ...; policy.classes(space)). policy.masked_spans says
    which labels count as a mask in scoring.
    """

    name: str

    def detect(self, texts: list[str]) -> list[list[Span]]: ...
