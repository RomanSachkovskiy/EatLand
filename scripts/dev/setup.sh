#!/bin/sh
if [ "${1:-}" = --system ]; then
  shift
  "$(dirname "$0")/system.sh" --install || exit $?
fi
exec "$(dirname "$0")/entry" setup "$@"
