#!/bin/bash
cd "$(dirname "$0")"
/bin/bash build_macos.sh
result=$?
read -r -p "Press Return to close this window."
exit "$result"
