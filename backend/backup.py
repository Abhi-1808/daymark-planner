"""Versioned local workspace backup. Provider credentials are intentionally excluded."""

from typing import Literal

from pydantic import Field, StrictInt, model_validator

from .models import Input, Preferences, Record

Source = Literal["manual", "csv", "ics", "demo", "bennett-lms", "camu", "bennett-feed",
                 "camu-feed", "camu-week", "outlook", "outlook-tasks", "google-calendar", "google-tasks"]


class BackupRecord(Record):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    source: Source
    external_id: str | None = None
    modified: StrictInt = Field(ge=0, le=2**63 - 1)


class BackupDismissal(Input):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    mate: str = Field(pattern=r"^[a-f0-9]{32}$")
    expected: str = Field(min_length=1, max_length=4096)


class WorkspaceBackup(Input):
    version: Literal[1]
    preferences: Preferences
    records: list[BackupRecord] = Field(max_length=100000)
    dismissed: list[BackupDismissal] = Field(max_length=100000)

    @model_validator(mode="after")
    def unique_records(self):
        ids = set()
        keys = set()
        for record in self.records:
            if record.id in ids:
                raise ValueError("Duplicate record identifier in backup")
            ids.add(record.id)
            if (record.source == "manual") != (record.external_id is None):
                raise ValueError("Incorrect imported record identity")
            if record.external_id is not None:
                key = (record.source, record.external_id)
                if key in keys:
                    raise ValueError("Duplicate source identifier in backup")
                keys.add(key)
        if len({row.id for row in self.dismissed}) != len(self.dismissed):
            raise ValueError("Duplicate dismissed match in backup")
        return self
