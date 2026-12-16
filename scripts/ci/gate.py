"""One mandatory result for this run including the APK consumed by the device."""
import json
import os

JOBS = {"public-tree", "android", "web", "telegram", "runtime", "audit"}


def validate(jobs):
    if set(jobs) != JOBS or any(job["result"] != "success" for job in jobs.values()):
        raise ValueError("Missing or unsuccessful required job")
    sent = jobs["android"]["outputs"]["apk"]
    if not sent or sent != jobs["runtime"]["outputs"]["received"]:
        raise ValueError("Runtime did not consume the producer APK")


if __name__ == "__main__":
    validate(json.loads(os.environ["REQUIRED_JOBS"]))
    print("Full checks completed for", os.environ["GITHUB_SHA"])
