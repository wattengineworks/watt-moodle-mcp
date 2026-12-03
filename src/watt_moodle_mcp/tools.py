"""The six tool behaviours as plain methods returning text (easy to test, easy for a 9B model to read)."""

from __future__ import annotations

from .config import Config
from .executor import execute_plan
from .moodle_client import MoodleAPI, MoodleError
from .plan import PlanError, load_plan, save_plan
from .planner import build_plan, find_course_by, summarize_plan, write_rejected_csv
from .sis_csv import CsvFileError
from .verifier import verify_plan
from .workdir import Workdir, WorkdirError

KNOWN_ERRORS = (MoodleError, PlanError, WorkdirError, CsvFileError)


def _safe(fn):
    def wrapper(*args, **kwargs) -> str:
        try:
            return fn(*args, **kwargs)
        except KNOWN_ERRORS as e:
            return f"ERROR: {e}"
        except Exception as e:  # last resort: never leak a stack trace to the model
            return f"ERROR: unexpected {type(e).__name__}: {e}. The plan file keeps progress; it is safe to retry."
    wrapper.__name__ = fn.__name__
    return wrapper


class Tools:
    def __init__(self, config: Config, moodle: MoodleAPI):
        self.config = config
        self.moodle = moodle
        self.workdir = Workdir(config.workdir)
        self.workdir.ensure()

    @_safe
    def get_site_info(self) -> str:
        s = self.moodle.call("core_webservice_get_site_info")
        return (f"Connected to {s.get('sitename', '?')} (Moodle {s.get('release', '?')}) "
                f"as {s.get('username', '?')}.")

    @_safe
    def find_course(self, query: str) -> str:
        q = query.strip()
        if q.isdigit():
            return "ERROR: give the CRN with its term, like 10101.202710."
        for field in ("idnumber", "shortname"):
            c = find_course_by(self.moodle, field, q)
            if c:
                vis = "visible" if int(c.get("visible", 0)) else "hidden"
                return (f"Found: {c.get('shortname')} | {c.get('fullname', '')} | id {c.get('id')} | "
                        f"category {c.get('categoryid')} | {vis}.")
        return f"No course with ID number or short name {q}."

    @_safe
    def list_inbox(self) -> str:
        entries = self.workdir.list_inbox()
        if not entries:
            return f"The inbox is empty ({self.workdir.inbox}). Drop an SIS CSV there first."
        lines = [f"{len(entries)} file(s) in the inbox:"]
        lines += [f"- {e.name} ({e.size_bytes} bytes, modified {e.modified})" for e in entries]
        lines.append("Next step: call plan_term_shells with the file name.")
        return "\n".join(lines)

    @_safe
    def plan_term_shells(self, file: str) -> str:
        source = self.workdir.inbox_file(file)
        plan = build_plan(source, self.moodle, self.config)
        save_plan(plan, self.workdir.plans)
        return summarize_plan(plan, write_rejected_csv(plan, self.workdir.plans))

    def _run(self, plan_id: str, dry_run: bool) -> str:
        plan = load_plan(plan_id, self.workdir.plans)
        source = self.workdir.inbox / plan.source_file
        return execute_plan(plan, self.moodle, source=source, plans_dir=self.workdir.plans,
                            audit_log=self.workdir.audit_log, dry_run=dry_run,
                            batch_size=self.config.batch_size)

    @_safe
    def preview_term_shells(self, plan_id: str) -> str:
        """Read only: list what create_term_shells would do. Changes nothing."""
        return self._run(plan_id, dry_run=True)

    @_safe
    def create_term_shells(self, plan_id: str) -> str:
        """WRITES to Moodle: creates the categories and hidden courses in the plan."""
        return self._run(plan_id, dry_run=False)

    @_safe
    def verify_term_shells(self, plan_id: str) -> str:
        plan = load_plan(plan_id, self.workdir.plans)
        return verify_plan(plan, self.moodle, self.workdir).summary
