#!/bin/sh
set -eu
exec "$(dirname "$0")/entry" verify --report "${1:?Supply the preflight evidence directory}"
