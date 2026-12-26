"""Read-only worker selection and accepted-task balance reporting."""

import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import stat

from provider_policy import next_worker, plan, policy_for, validate_plan


WORKERS = (
    "codex", "claude", "grok", "gemini",
    "vscode-copilot", "local-chat", "jev",
)
METRICS = ("dispatched", "accepted", "rejected", "held", "failed", "uncertain")
JOB_ID = re.compile(r"[0-9a-fA-F]{32}\Z")
FAMILY_WORKERS = {
    "openai": "codex",
    "anthropic": "claude",
    "xai": "grok",
    "google": "gemini",
}


def _read_object(path, maximum):
    """Read bounded JSON from a regular, non-symlink file."""
    path = Path(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
        raise ValueError("Not a bounded regular file")

    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if (
            not stat.S_ISREG(opened.st_mode)
            or opened.st_size > maximum
            or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino)
        ):
            raise ValueError("File changed while opening")
        with os.fdopen(fd, "rb") as stream:
            fd = None
            data = stream.read(maximum + 1)
        if len(data) > maximum:
            raise ValueError("Oversized file")
        value = json.loads(data)
        if not isinstance(value, dict):
            raise ValueError("Expected JSON object")
        return value
    finally:
        if fd is not None:
            os.close(fd)


def recorded_policy(run_dir, owner):
    try:
        recorded = _read_object(Path(run_dir) / "startup-context.json", 64 * 1024).get("provider_policy")
    except Exception:
        return None
    if not isinstance(recorded, dict):
        return None
    try:
        return validate_plan(recorded, owner)
    except Exception:
        # A stale receipt (for example after a lead handoff) reloads as this,
        # keeping a legacy run on its two-family policy.
        return policy_for(owner, recorded)


def _run_started(run_dir):
    """Epoch seconds of the run's creation, with a minute of clock slack."""
    try:
        created = _read_object(Path(run_dir) / "run.json", 512 * 1024).get("created_utc")
        return datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp() - 60
    except Exception:
        return None


def run_counts(tasks_root, run_id, *, limit=2000, since=None):
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise ValueError("limit must be a nonnegative integer")

    result = {
        "workers": {worker: dict.fromkeys(METRICS, 0) for worker in WORKERS},
        "records": 0,
        "scan_truncated": limit == 0,
    }
    if limit == 0:
        return result

    scanned = 0
    try:
        entries = os.scandir(tasks_root)
    except OSError:
        return result

    with entries:
        while True:
            try:
                entry = next(entries)
            except StopIteration:
                break
            except OSError:
                break
            try:
                if (
                    not JOB_ID.fullmatch(entry.name)
                    or entry.is_symlink()
                    or not entry.is_dir(follow_symlinks=False)
                ):
                    continue
                # A record last written before the run began cannot belong to it.
                if since is not None and os.stat(Path(entry.path) / "record.json").st_mtime < since:
                    continue
            except OSError:
                continue

            if scanned == limit:
                # Another candidate remains unread.
                result["scan_truncated"] = True
                break
            scanned += 1
            try:
                record = _read_object(Path(entry.path) / "record.json", 512 * 1024)
            except Exception:
                continue
            if (
                record.get("run_id") != run_id
                or record.get("synthetic_input") is True
                or record.get("count_as_build_worker") is False
            ):
                continue
            worker = record.get("worker")
            if not isinstance(worker, str) or worker not in result["workers"]:
                continue

            result["records"] += 1
            counts = result["workers"][worker]
            execution = record.get("execution_status")
            review = record.get("review_status")
            if execution in ("running", "succeeded", "uncertain") and review != "rejected":
                counts["dispatched"] += 1
            if execution == "succeeded" and review == "accepted":
                counts["accepted"] += 1
            if review == "rejected" and execution == "succeeded":
                counts["rejected"] += 1
            for status in ("held", "failed", "uncertain"):
                if execution == status:
                    counts[status] += 1

    return result


def _default_check(worker, size):
    from usage_guard import Guard
    return Guard().check(worker, size=size)


def _default_boundary():
    # A changed Antigravity binary is verified once before Gemini is skipped.
    from cli_updates import gemini_admission_error
    return gemini_admission_error()


def _short(value):
    return " ".join(str(value).split())[:240]


def eligible_workers(workers, size, *, check=None, boundary=None):
    check = _default_check if check is None else check
    boundary = _default_boundary if boundary is None else boundary
    eligible = []
    reasons = {}

    for worker in dict.fromkeys(workers):
        try:
            decision = check(worker, size)
            if decision.get("allowed") is not True:
                details = decision.get("reasons") or ["Quota or route unavailable"]
                if isinstance(details, str):
                    details = [details]
                reasons[worker] = _short("; ".join(map(str, details)))
                continue
            if worker == "gemini":
                error = boundary()
                if error is not None:
                    reasons[worker] = _short(error) or "Gemini route unavailable"
                    continue
            eligible.append(worker)
        except Exception as exc:
            reasons[worker] = type(exc).__name__

    return eligible, reasons


def _load_run_mix(run_dir):
    import team_mix
    packet = team_mix.read_run_mix(run_dir)
    current = packet.get("current") if isinstance(packet, dict) else None
    if not isinstance(current, dict):
        raise ValueError("run mix current object missing")
    return current


def _plan_by_share(root, run_dir, report):
    """Use the same accepted-work preview as the viewer, never a self-reported percentage."""
    report["selection_basis"] = "dispatch_counts"
    if not report["targets"] or report["scan_truncated"] or not report["eligible"]:
        return
    counts = report["counts"]
    if any(m["dispatched"] != m["accepted"] or m["uncertain"] for m in counts.values()):
        report["preview_note"] = "Work is still outstanding. Check existing assignments before adding more."
        return
    path = run_dir / "contributions-ledger.json"
    try:
        ledger = _read_object(path, 2 * 1024**2)
        if not ledger.get("work_items"):
            return
        from contributions import build_report
        from run_operations import RunOperations
        audit = build_report(ledger)
        if (audit["scope_id"] != run_dir.name or not audit["attribution_complete"]
                or audit["work_status_counts"]["pending"] or not audit["accepted_weight"]
                or audit != _read_object(run_dir / "contribution-audit.json", 2 * 1024**2)):
            raise ValueError("Audit is not current")
        operations = RunOperations(root)
        if operations.run(run_dir.name) != run_dir.resolve():
            raise ValueError("Run path mismatch")
        preview = operations.coverage(run_dir.name)
        part = preview["participation"]
        if (preview["notices"] or part["unverified_pct"] or not part["total_weight"]
                or preview["lead_family"] != report["lead_family"]
                or part["targets"] != report["targets"] or part["tolerance"] != report["tolerance"]
                or any(counts[_family_worker(f)]["accepted"] != n
                       for f, n in preview["worker_task_counts"].items())
                or ledger != _read_object(path, 2 * 1024**2)):
            raise ValueError("Incomplete or changed contribution evidence")
    except Exception:
        # Missing or damaged optional evidence must never grant credit or
        # change worker eligibility. The ordinary count-based plan still works.
        report["preview_note"] = "Check the run's contribution audit and accepted work before closeout."
        return

    families = [f for f in preview["required_worker_families"] if _family_worker(f) in report["eligible"]]
    if not families:
        return
    missing = preview["missing_worker_families"]
    family = min(families, key=lambda f: (f not in missing, part["deltas"][f],
                                           _family_worker(f) != report["worker"]))
    report.update(worker=_family_worker(family), selection_basis="accepted_shares",
                  participation=part, missing_worker_families=missing)


def _selection(root, run_dir, size, check, boundary):
    run_dir = Path(run_dir)
    coordinator = _read_object(run_dir / "coordinator.json", 64 * 1024)
    owner = coordinator["owner"]
    policy = recorded_policy(run_dir, owner)
    if policy is None:
        policy = plan(owner)

    tally = run_counts(Path(root) / "runs" / "tasks", run_dir.name, since=_run_started(run_dir))
    workers = policy["cross_family_workers"]
    eligible, reasons = eligible_workers(
        workers, size, check=check, boundary=boundary
    )
    dispatched = {
        worker: metrics["dispatched"]
        for worker, metrics in tally["workers"].items()
    }
    mix = None
    mix_error = None
    if policy["schema_version"] == 3:
        try:
            mix = _load_run_mix(run_dir)
        except Exception as exc:
            mix_error = _short("%s: %s" % (type(exc).__name__, exc))
            mix = None
    report = {
        "worker": next_worker(
            owner, dispatched, eligible=eligible, policy=policy, mix=mix
        ),
        "policy_schema": policy["schema_version"],
        "counts": tally["workers"],
        "records": tally["records"],
        "scan_truncated": tally["scan_truncated"],
        "eligible": eligible,
        "ineligible": reasons,
        "lead_family": policy["lead_family"],
    }
    if policy["schema_version"] == 3:
        shares = mix.get("shares") if isinstance(mix, dict) else {}
        report["targets"] = dict(shares) if isinstance(shares, dict) else {}
        report["tolerance"] = mix.get("tolerance") if isinstance(mix, dict) else None
        report["target_note"] = (
            "Closeout holds until each family's accepted contribution share is "
            "within the run tolerance of its target; every non-lead family still "
            "needs at least one accepted hosted task."
        )
        if mix_error:
            report["error"] = mix_error
        _plan_by_share(root, run_dir, report)
    return report, policy


def select_worker(root, run_dir, size="small", *, check=None, boundary=None):
    report, _ = _selection(root, run_dir, size, check, boundary)
    return report


def _family_worker(family):
    name = family.casefold()
    return FAMILY_WORKERS.get(name, name)


def balance_report(root, run_dir, size="small", *, check=None, boundary=None):
    report, policy = _selection(root, run_dir, size, check, boundary)
    if policy["schema_version"] == 1:
        return report

    accepted = {
        family: report["counts"][_family_worker(family)]["accepted"]
        for family in policy["required_worker_families"]
    }
    if policy["schema_version"] == 2:
        highest = max(accepted.values(), default=0)
        lowest = min(accepted.values(), default=0)
        settings = policy["balance"]
        allowed = max(
            settings["min_spread"],
            math.ceil(settings["max_spread_ratio"] * highest),
        )
        missing = [family for family, count in accepted.items() if count == 0]
        spread = highest - lowest
        report.update(
            accepted=accepted,
            spread=spread,
            allowed_spread=allowed,
            balanced=not missing and spread <= allowed,
            missing=missing,
        )
        return report
    missing = [family for family, count in accepted.items() if count == 0]
    report.update(accepted=accepted, missing=missing)
    return report


def render(report):
    lines = [
        f"{worker}: dispatched={counts['dispatched']} accepted={counts['accepted']}"
        for worker, counts in report["counts"].items()
    ]
    if report["worker"] is not None:
        lines.append(f"Next worker: {report['worker']}")
    else:
        reasons = "; ".join(
            f"{worker}: {reason}"
            for worker, reason in report["ineligible"].items()
        )
        lines.append(
            "Next worker: none — " + (reasons or "No eligible policy workers")
        )

    # Selection-only reports have no balance fields; only balance_report adds them.
    if report["policy_schema"] == 2 and "accepted" in report:
        accepted = ", ".join(
            f"{family}={count}" for family, count in report["accepted"].items()
        )
        lines.append(f"Accepted by required family: {accepted}")
        lines.append(
            f"Balance: {'balanced' if report['balanced'] else 'unbalanced'}; "
            f"spread={report['spread']}; allowed={report['allowed_spread']}; "
            f"missing={', '.join(report['missing']) or 'none'}"
        )
    if report["policy_schema"] == 3:
        targets = report.get("targets") or {}
        if targets:
            shown = ", ".join(f"{family}={share}" for family, share in targets.items())
            lines.append(f"Targets: {shown}; tolerance={report.get('tolerance')}")
            if report.get("selection_basis") == "accepted_shares":
                part = report["participation"]
                lines.append("Accepted work preview: " + ", ".join(
                    f"{f} {pct:g}%" for f, pct in part["actual"].items()))
                if report["missing_worker_families"]:
                    lines.append("Missing accepted work from " + ", ".join(report["missing_worker_families"]))
                outside = [f for f, ok in part["within"].items() if not ok]
                if outside:
                    lines.append("Outside tolerance: " + ", ".join(outside))
                if part["met"]:
                    lines.append("The current mix meets its targets. Full closeout checks still apply.")
            else:
                lines.append("Planning by assignment count. Refresh the contribution audit to check actual shares.")
                if report.get("preview_note"):
                    lines.append(report["preview_note"])
        note = report.get("target_note")
        if note:
            lines.append(note)
        if report.get("error"):
            lines.append(f"Mix error: {report['error']}")
    if report["scan_truncated"]:
        lines.append("Scan limit reached; counts may be incomplete.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument(
        "--size", choices=("tiny", "small", "medium", "large"), default="small"
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parents[1]
    try:
        report = balance_report(root, args.run, args.size)
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        print(json.dumps({"error": message}) if args.as_json else message)
        return 2
    print(json.dumps(report, indent=2) if args.as_json else render(report))
    return 0 if report["worker"] is not None else 2


if __name__ == "__main__":
    raise SystemExit(main())
