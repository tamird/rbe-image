#!/usr/bin/env bash
# Prints the workspace status that //image:push uses to tag the image with the
# commit that it was built from.
set -euo pipefail
echo "STABLE_GIT_COMMIT $(git rev-parse HEAD)"
