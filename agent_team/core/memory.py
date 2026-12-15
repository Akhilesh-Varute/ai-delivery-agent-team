"""The team playbook: long-term memory that makes the agents better each run.

When the reviewer's feedback fixes a draft, or an agent needs a format repair,
the orchestrator stores a short, general lesson here. On the next run those
lessons are injected into the relevant agent's system prompt, so the same
mistake isn't paid for twice (fewer loop iterations, fewer tokens).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone


@dataclass
class Lesson:
    agent: str
    text: str
    source: str
    hits: int = 1
    created: str = ""


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()


class Playbook:
    def __init__(self, path: str, max_per_agent: int = 8) -> None:
        self.path = path
        self.max_per_agent = max_per_agent
        self.lessons: list[Lesson] = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.lessons = [Lesson(**item) for item in json.load(fh)]

    def add(self, agent: str, text: str, source: str) -> bool:
        """Add a lesson; if it already exists, reinforce it instead. Returns True if new."""
        key = _norm(text)
        for lesson in self.lessons:
            if lesson.agent == agent and _norm(lesson.text) == key:
                lesson.hits += 1
                return False
        self.lessons.append(
            Lesson(agent, text.strip(), source, 1, datetime.now(timezone.utc).isoformat(timespec="seconds"))
        )
        return True

    def for_agent(self, agent: str) -> list[Lesson]:
        mine = [l for l in self.lessons if l.agent == agent]
        return sorted(mine, key=lambda l: l.hits, reverse=True)[: self.max_per_agent]

    def render(self, agent: str) -> str:
        lessons = self.for_agent(agent)
        if not lessons:
            return ""
        bullets = "\n".join(f"- {l.text}" for l in lessons)
        return f"\n\n## Team playbook (lessons from previous runs - follow these)\n{bullets}"

    # Lambda's disk is ephemeral, so in AWS the playbook lives in S3.
    @classmethod
    def from_s3(cls, uri: str, local_path: str = "/tmp/playbook.json") -> "Playbook":
        import boto3
        from botocore.exceptions import ClientError

        bucket, key = uri.removeprefix("s3://").split("/", 1)
        try:
            boto3.client("s3").download_file(bucket, key, local_path)
        except ClientError:
            pass  # first run: no playbook yet
        return cls(local_path)

    def save_to_s3(self, uri: str) -> None:
        import boto3

        self.save()
        bucket, key = uri.removeprefix("s3://").split("/", 1)
        boto3.client("s3").upload_file(self.path, bucket, key)

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump([asdict(l) for l in self.lessons], fh, indent=2)
