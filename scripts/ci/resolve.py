"""One retry for Maven Central throttling during Gradle configuration only."""
import random
import re
import subprocess
import sys
import time


def throttled(log):
    return (re.search(r"Could not (?:HEAD|GET) 'https://repo\.maven\.apache\.org/[^']+'[^\n]*status code 429\b", log)
            and not re.search(r"(?im)^> Task |verification failed|checksum|tests failed|compilation error", log))


if __name__ == "__main__":
    for attempt in range(2):
        result = subprocess.run(sys.argv[1:], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        print(result.stdout, flush=True)
        if result.returncode <= 0 or attempt or not throttled(result.stdout):
            sys.exit(result.returncode)
        print("Maven Central HTTP 429 before task execution. Retrying once.", flush=True)
        time.sleep(random.uniform(15, 25))
