#!/bin/zsh
# Run the built app with a separate, persistent local profile. Your normal profile is unchanged.
set -eu
cd "${0:A:h}"
if /usr/bin/pgrep -x Vistle >/dev/null; then
    echo "Quit Vistle from the menu bar first so two copies don't listen at once."
    exit 1
fi
export VISTLE_DATA_DIR="$HOME/Library/Application Support/Vistle Onboarding Trial"
mkdir -p "$VISTLE_DATA_DIR"
echo "Vistle will use its separate trial profile in $VISTLE_DATA_DIR."
echo "To stop Vistle, choose Exit in its menu bar menu."
exec /usr/bin/open -n --env "VISTLE_DATA_DIR=$VISTLE_DATA_DIR" "$PWD/Vistle.app"
