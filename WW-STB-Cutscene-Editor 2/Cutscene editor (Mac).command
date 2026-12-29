#!/bin/bash
cd "$(dirname "$0")"
clear
echo "WW-STB-Cutscene-Editor"
echo
if ! python3 --version >/dev/null 2>&1; then
  echo "This tool needs Python. You can get it for free at python.org, then start this again."
else
  python3 "program files/cutscene_editor.py" "$@"
fi
echo
read -n 1 -s -r -p "Press any key to close."
echo
