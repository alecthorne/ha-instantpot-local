#!/bin/sh
# Copy the library into the integration. HACS only installs files that are
# inside custom_components, so the integration carries its own unmodified copy.
set -e
cd "$(dirname "$0")/.."
for f in __init__ client protocol sst transport; do
  cp "instantpot_local/$f.py" "custom_components/instantpot_local/vendor/instantpot_local/$f.py"
done
