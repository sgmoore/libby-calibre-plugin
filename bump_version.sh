#!/usr/bin/env bash
# Helper bash script to update versions and prompt for commands to run - macOS and Linux/WSL
# Does not commit to git because we usually have to also update screenshots, readme, changelog, etc
if [[ -z "$1" ]]; then
  echo "Please specify a version number, e.g. 0.1.2"
  exit 1
fi

version="$1"

# "-i.bak" (suffix attached) is the one in-place form that works with both BSD (macOS) and GNU sed
python3 bump_version.py "$version" && \
sed -i.bak -e "s/'[0-9]*\.[0-9]*\.[0-9]*'/'${version}'/g" translate.sh && \
rm -f translate.sh.bak && \
bash translate.sh "$version"
