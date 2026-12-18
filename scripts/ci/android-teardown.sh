# Sourced by the Android smoke step and exercised by the local CI tests.
adb_listener() {
  timeout --kill-after=1 2 ss -Hltnp "sport = :$adb_port"
}

# Read back the owned process group, including children of an exited leader.
# Return 2 if the process table could not be inspected.
owned_running() {
  local processes
  processes=$(ps -eo pid=,pgid=,stat=) || return 2
  awk -v owner="$1" '
    ($1 == owner || $2 == owner) && $3 !~ /^Z/ { alive = 1 }
    END { exit !alive }
  ' <<< "$processes"
}

stop_owned() {
  local owner=$1 signal probe
  [[ -n $owner ]] || return 0
  for signal in TERM KILL done; do
    for _ in {1..10}; do
      probe=0
      owned_running "$owner" || probe=$?
      case $probe in
        0) ;;
        1) wait "$owner" 2>/dev/null || true; return 0 ;;
        *) return 1 ;;
      esac
      sleep .1
    done
    [[ $signal != done ]] || return 1
    # The leader may still be entering its new session. Target only that
    # individual launched child if the owned group does not yet exist.
    kill -s "$signal" -- "-$owner" 2>/dev/null ||
      kill -s "$signal" -- "$owner" 2>/dev/null || true
  done
}

stop_adb() {
  local listener attempt stopped=1
  [[ -n $adb_pid ]] || return 0
  # Query the socket without using an adb command that could start a server.
  # Only send an adb shutdown to a listener owned by the process we started.
  for attempt in 1 2; do
    listener=$(adb_listener) || break
    if [[ -z $listener ]]; then
      stopped=0
      break
    fi
    [[ $listener == *"pid=$adb_pid,"* ]] || break
    if timeout --kill-after=1 3 "$adb" kill-server >/dev/null 2>&1; then
      stopped=0
      break
    fi
    sleep .2
  done
  stop_owned "$adb_pid" || return 1
  listener=$(adb_listener) || return 1
  [[ $stopped == 0 && -z $listener ]]
}

finish() {
  local code=$?
  trap - EXIT
  trap '' HUP INT TERM
  if ! stop_owned "$pid"; then
    echo 'Could not confirm emulator teardown.' >&2
    code=1
    stage=cleanup
  fi
  if ! stop_adb; then
    echo 'Could not confirm ADB teardown.' >&2
    code=1
    stage=cleanup
  fi
  if ! rm -rf -- "$temporary" || [[ -e $temporary ]]; then
    code=1
    stage=cleanup
  fi
  if [[ $code == 0 && $stage == complete ]]; then
    mark cleanup
    printf 'PASS\n' > "$evidence/result.txt"
  else
    [[ $code != 0 ]] || code=1
    printf 'FAIL\n' > "$evidence/result.txt"
  fi
  printf 'stage=%s\nexit=%s\nscenarios=1\nchecks_passed=%s\nboot_timeout_seconds=240\nui_timeout_seconds=75\nobservation_seconds=15\nobserved_nanoseconds=%s\n' \
    "$stage" "$code" "$checks" "$observed_ns" > "$evidence/execution.txt"
  exit "$code"
}
