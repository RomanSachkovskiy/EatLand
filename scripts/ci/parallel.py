"""Run independent Linux setup commands and join process groups before return."""
import os
import signal
import subprocess
import time


def cancel(signum, frame):
    raise SystemExit(128 + signum)


def run(commands):
    children = []
    try:
        for command in commands:
            children.append(subprocess.Popen(command, start_new_session=True))
        while True:
            states = [child.poll() for child in children]
            if any(code for code in states):
                raise SystemExit("Setup failed: " + str(states))
            if None not in states:
                return
            time.sleep(.1)
    finally:
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(sig, signal.SIG_IGN)
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for child in children:
                try:
                    os.killpg(child.pid, sig)
                except ProcessLookupError:
                    pass
            for child in children:
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    if sig == signal.SIGKILL:
                        raise


if __name__ == "__main__":
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, cancel)
    commands = [["scripts/setup-ci", "java"]]
    if os.getenv("EATLAND_JAVA_ONLY") != "true":
        commands.append(["scripts/setup-ci", "flutter"])
    if os.getenv("EATLAND_GENERATE") == "true":
        commands.append(["scripts/setup-ci", "generator"])
    if os.getenv("GITHUB_JOB") == "android":
        commands.extend([["scripts/ci/ndk.sh"], ["scripts/ci/android-tools.sh"]])
    run(commands)
