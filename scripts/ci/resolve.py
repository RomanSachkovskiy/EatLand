"""One retry for Maven Central throttling during Gradle configuration only."""
import random
import re
import subprocess
import sys
import time


TELEGRAM_ROOT = "A problem occurred configuring root project 'eatland-telegram'."


CENTRAL_429 = re.compile(
    r"Could not (?:HEAD|GET) 'https://repo\.maven\.apache\.org/maven2/[^'\s]+'"
    r"\. Received status code 429 from server: Too Many Requests\.?\s*$"
)


def throttled(log, root=TELEGRAM_ROOT):
    # Only a recognized pre-task plugin classpath failure. A multi-cause
    # failure, a second Gradle failure block or any task execution fails closed.
    if len(re.findall(r"(?m)^FAILURE: Build failed with an exception\.$", log)) != 1:
        return False
    _, found, detail = log.partition("* What went wrong:\n")
    if not found or re.search(
        r"(?im)^\s*(?:> Task\b|\d+: Task failed|Execution failed for task|e: )"
        r"|verification failed|security check failed|checksum|\bTLS\b|PKIX|compilation (?:error|failed)"
        r"|tests? failed|handshake|corrupt|zip exception",
        log,
    ):
        return False
    detail, end, _ = detail.partition("\n* Try:")
    if not end:
        return False
    causes = [line.strip().removeprefix("> ").strip() for line in detail.splitlines() if line.strip()]
    if not causes or causes.pop(0) != root:
        return False
    allowed = (
        r"A problem occurred configuring project '[^']+'\.?",
        r"Could not resolve all artifacts for configuration '[^']*classpath'\.",
        r"Could not resolve [\w.:-]+\.",
        r"Repository [\w .-]+ is disabled due to earlier error below:",
        r"Could not parse POM https://[^\s]+",
        r"Could not get resource 'https://(?:plugins\.gradle\.org|repo\.maven\.apache\.org)/[^'\s]+'\.",
        r"Required by:",
        r"root project : > [\w.:-]+",
        r"(?:buildscript of )?project '[^']+'",
        r"There (?:is|are) \d+ more failures? with identical causes\.",
    )
    return (
        any("configuration '" in line and "classpath'" in line for line in causes)
        and any(CENTRAL_429.fullmatch(line) for line in causes)
        and all(CENTRAL_429.fullmatch(line) or any(re.fullmatch(rule, line) for rule in allowed)
                for line in causes)
    )


def run_with_retry(command):
    for attempt in range(2):
        result = subprocess.run(command, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        print(result.stdout, flush=True)
        if result.returncode <= 0 or attempt or not throttled(result.stdout):
            return result.returncode if result.returncode >= 0 else 128 - result.returncode
        print("Maven Central HTTP 429 before task execution. Retrying once.", flush=True)
        time.sleep(random.uniform(30, 45))


if __name__ == "__main__":
    sys.exit(run_with_retry(sys.argv[1:]))
