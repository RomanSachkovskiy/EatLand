# Keep ADB in a foreground process group on a dedicated loopback listener.
adb_port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
configure_adb_socket
stage=adb
listener=$(adb_listener)
[[ -z $listener ]]
setsid "$adb" -L "$ADB_SERVER_SOCKET" nodaemon server > "$temporary/adb.log" 2>&1 &
adb_pid=$!
start_deadline=$((SECONDS + 15))
while :; do
  listener=$(adb_listener)
  if [[ $listener == *"pid=$adb_pid,"* ]]; then break; fi
  if [[ -n $listener ]]; then
    record_adb_start_failure foreign-listener
    exit 1
  elif ! kill -0 "$adb_pid" 2>/dev/null; then
    record_adb_start_failure process-exited
    exit 1
  elif (( SECONDS >= start_deadline )); then
    record_adb_start_failure readiness-timeout
    exit 1
  fi
  sleep .1
done
