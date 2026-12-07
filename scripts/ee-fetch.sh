#!/bin/sh
# Operator-only Google Earth Engine steps for AgriWise (PLAN.md 5e). Runs entirely in the fetch image.
#   scripts/ee-fetch.sh auth        sign in once (interactive; opens a Google URL, paste the code back)
#   scripts/ee-fetch.sh preflight   offline yes/no readiness check (no Google contact)
#   scripts/ee-fetch.sh fetch       fetch the approved Padhāna area into data/snapshots/staging/
# Credentials live only in ./secrets/earthengine (git-ignored), mounted read-only for preflight/fetch.
# The project ID comes from ./config/ee.env (git-ignored): AGRIWISE_EE_PROJECT=<your-project-id>.
# Nothing here prints credentials or the project ID. The AgriWise API never calls Google.
set -eu
cd "$(dirname "$0")/.."
IMAGE=agriwise-fetch:local
CREDS="$PWD/secrets/earthengine"
mkdir -p "$CREDS" data/snapshots/staging
chmod 700 secrets "$CREDS"
ENVFILE=""
[ -f config/ee.env ] && ENVFILE="--env-file config/ee.env"
case "${1:-}" in
  auth)
    docker run -it --rm -v "$CREDS:/root/.config/earthengine" --entrypoint earthengine "$IMAGE" \
      authenticate --auth_mode=notebook --force
    ;;
  preflight)
    # shellcheck disable=SC2086
    docker run --rm --network none $ENVFILE -v "$CREDS:/root/.config/earthengine:ro" "$IMAGE" --preflight
    ;;
  fetch)
    [ -n "$ENVFILE" ] || { echo "config/ee.env with AGRIWISE_EE_PROJECT is required" >&2; exit 2; }
    # shellcheck disable=SC2086
    KEY=""
    [ -f secrets/ee-key.json ] && KEY="-e GOOGLE_APPLICATION_CREDENTIALS=/run/ee-key.json -v $PWD/secrets/ee-key.json:/run/ee-key.json:ro"
    # shellcheck disable=SC2086
    docker run --rm $ENVFILE $KEY -v "$CREDS:/root/.config/earthengine:ro" -v "$PWD/api:/agriwise-api:ro" \
      -v "$PWD/data/snapshots/staging:/out" "$IMAGE" /out/padhana-9978709.json
    ;;
  *) echo "usage: $0 auth|preflight|fetch" >&2; exit 2 ;;
esac
