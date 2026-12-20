"""Own assembleDebug retries instead of using Flutter's broad error handlers."""
from pathlib import Path
import random
import subprocess
import sys
import time


from resolve import throttled


ANDROID_ROOT = "Error resolving plugin [id: 'dev.flutter.flutter-plugin-loader', version: '1.0.0']"


def retryable(log):
    return throttled(log, ANDROID_ROOT)


def assemble(command, log):
    for attempt in (1, 2):
        with log.open("wb") as stream:
            result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT)
        if result.returncode == 0:
            return 0
        if attempt == 1 and result.returncode > 0 and retryable(log.read_text(errors="replace")):
            print("EatLand CI confirmed Maven Central HTTP 429 in Gradle plugin resolution. Retrying once.", flush=True)
            time.sleep(random.uniform(15, 25))
            continue
        # Flutter sees only this message. The outer build script prints the real
        # error after Flutter exits, so Flutter cannot trigger another retry.
        print("EatLand CI Gradle invocation failed. See the following build diagnostics.", flush=True)
        return result.returncode if result.returncode > 0 else 128 - result.returncode


if __name__ == "__main__":
    wrapper, log, *args = sys.argv[1:]
    if args and args[-1] == "assembleDebug":
        sys.exit(assemble([wrapper, "--dependency-verification", "strict", "--console=plain", *args], Path(log)))
    sys.exit(subprocess.run([wrapper, *args]).returncode)
