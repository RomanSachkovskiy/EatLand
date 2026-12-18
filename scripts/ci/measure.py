"""Summarize complete first-attempt runs for one SHA and profile, retaining failures."""
import argparse
from datetime import datetime
import json
from statistics import median
import subprocess

from gate import JOBS


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", "repos/RomanSachkovskiy/EatLand/actions/" + path]))


def seconds(start, end):
    return int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())


def sample(run_id, sha):
    path = f"runs/{run_id}"
    run = api(path)
    if (run["head_sha"] != sha or run["head_branch"] != "main" or run["run_attempt"] != 1
            or run["status"] != "completed" or run["path"] != ".github/workflows/checks.yml"):
        raise ValueError("Use fresh completed checks runs for the selected main SHA")
    jobs = api(path + "/jobs")["jobs"]
    expected = JOBS | {"complete"}
    passed = (run["conclusion"] == "success" and len(jobs) == len(expected)
              and {job["name"] for job in jobs} == expected
              and all(job["conclusion"] == "success" for job in jobs))
    artifacts = api(path + "/artifacts")["artifacts"]
    result = dict(id=run_id, sha=sha, title=run["display_title"], attempt=run["run_attempt"],
                  created=run["created_at"], finished=run["updated_at"], conclusion=run["conclusion"],
                  event=run["event"], passed=passed, jobs={},
                  wall=seconds(run["created_at"], run["updated_at"]),
                  artifacts=[(a["name"], a["size_in_bytes"], a.get("digest")) for a in artifacts])
    parents = {"public-tree": [], "audit": ["web", "telegram", "android"],
               "complete": sorted(JOBS)}
    for job in jobs:
        if not job["started_at"] or not job["completed_at"]:
            continue
        steps = [(s["name"], s["conclusion"], seconds(s["started_at"], s["completed_at"]))
                 for s in job["steps"] if s["started_at"] and s["completed_at"]]
        result["jobs"][job["name"]] = dict(id=job["id"], duration=seconds(job["started_at"], job["completed_at"]),
                                            start=seconds(run["created_at"], job["started_at"]),
                                            end=seconds(run["created_at"], job["completed_at"]), steps=steps)
    result["runner_minutes"] = sum(j["duration"] for j in result["jobs"].values()) / 60
    if passed:
        for name, row in result["jobs"].items():
            deps = parents.get(name, ["public-tree"])
            row["ready_delay"] = row["start"] - max(
                (result["jobs"][dep]["end"] for dep in deps), default=0)
        path = ["complete"]
        while path[-1] != "public-tree":
            path.append(max(parents.get(path[-1], ["public-tree"]),
                            key=lambda dep: result["jobs"][dep]["end"]))
        result["critical_path"] = list(reversed(path))
        result["strict_seconds"] = result["jobs"]["audit"]["end"]
        result["runtime_seconds"] = result["jobs"]["runtime"]["end"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sha")
    parser.add_argument("runs", type=int, nargs="+")
    args = parser.parse_args()
    if len(set(args.runs)) != len(args.runs):
        parser.error("Duplicate sample")
    samples = [sample(run, args.sha) for run in args.runs]
    ordered = sorted(samples, key=lambda row: row["created"])
    overlap = any(a["finished"] > b["created"] for a, b in zip(ordered, ordered[1:]))
    values = [s["wall"] for s in samples if s["passed"]]
    report = dict(samples=samples, overlapping=overlap,
                  total_runner_minutes=sum(s["runner_minutes"] for s in samples), failed=len(samples) - len(values))
    if values:
        middle = median(values)
        report.update(minimum=min(values), median=middle, maximum=max(values),
                      saved_seconds=518 - middle, percent=100 * (518 - middle) / 518,
                      factor=518 / middle)
    print(json.dumps(report, indent=2))
