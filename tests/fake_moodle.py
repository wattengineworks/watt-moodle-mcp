"""In-memory stand-in for Moodle's web services, for tests."""

from __future__ import annotations

from typing import Any, Mapping

from watt_moodle_mcp.moodle_client import ALLOWED_FUNCTIONS, MoodleError


class FakeMoodle:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.categories: dict[int, dict] = {}
        self.courses: dict[int, dict] = {}
        self._next_id = 100
        self.fail_next_batch_create = False      # first multi-course create raises
        self.reject_shortnames: set[str] = set()  # single creates of these raise
        self.crash_after_creates: int | None = None  # raise after N successful create calls

    def _id(self) -> int:
        self._next_id += 1
        return self._next_id

    def call(self, function: str, params: Mapping[str, Any] | None = None) -> Any:
        assert function in ALLOWED_FUNCTIONS, function
        params = dict(params or {})
        self.calls.append((function, params))
        if function == "core_webservice_get_site_info":
            return {"sitename": "Fake Moodle", "release": "4.5", "username": "watt-mcp-bot"}
        if function == "core_course_get_categories":
            crit = {c["key"]: c["value"] for c in params.get("criteria", [])}
            return [c for c in self.categories.values()
                    if all(str(c.get(k)) == str(v) for k, v in crit.items())]
        if function == "core_course_create_categories":
            out = []
            for c in params["categories"]:
                cid = self._id()
                self.categories[cid] = {"id": cid, "name": c["name"], "idnumber": c.get("idnumber", ""),
                                        "parent": c.get("parent", 0)}
                out.append({"id": cid, "name": c["name"]})
            return out
        if function == "core_course_get_courses_by_field":
            field, value = params["field"], str(params["value"])
            return {"courses": [c for c in self.courses.values() if str(c.get(field)) == value], "warnings": []}
        if function == "core_course_create_courses":
            batch = params["courses"]
            if self.crash_after_creates is not None:
                if self.crash_after_creates == 0:
                    raise RuntimeError("simulated crash")
                self.crash_after_creates -= 1
            if len(batch) > 1 and self.fail_next_batch_create:
                self.fail_next_batch_create = False
                raise MoodleError("Moodle error invalidparameter: batch rejected", code="invalidparameter")
            for c in batch:
                if c["shortname"] in self.reject_shortnames:
                    raise MoodleError(f"Moodle error shortnametaken: {c['shortname']}", code="shortnametaken")
            out = []
            for c in batch:
                cid = self._id()
                self.courses[cid] = {"id": cid, **c, "categoryid": c["categoryid"]}
                out.append({"id": cid, "shortname": c["shortname"]})
            return out
        raise AssertionError(function)

    def count_calls(self, function: str) -> int:
        return sum(1 for f, _ in self.calls if f == function)
