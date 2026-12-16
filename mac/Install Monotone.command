#!/bin/bash
# Installs Monotone into /Applications and opens it.
# Double-click this file in Finder (it sits next to Monotone.app).
cd "$(dirname "$0")"
APP="Monotone.app"
DEST="/Applications/Monotone.app"
echo
echo "  MONOTONE · Developed by J4zz"
echo "  Installing Monotone into Applications…"
echo
if [ ! -d "$APP" ]; then
  echo "  Monotone.app isn't next to this installer. Unzip the whole folder first."; read -n1 -r -p "  Press any key to close."; exit 1
fi
pkill -x Monotone 2>/dev/null && sleep 1
install_it() {
  rm -rf "$DEST" && ditto "$APP" "$DEST" && xattr -cr "$DEST"
}
if [ -w /Applications ]; then
  install_it || { echo "  Couldn't copy Monotone into Applications."; exit 1; }
else
  echo "  Your Mac password is needed to install into Applications."
  sudo bash -c "rm -rf '$DEST' && ditto '$APP' '$DEST' && xattr -cr '$DEST'" || { echo "  Install cancelled."; exit 1; }
fi
echo "  Done. Monotone is in your Applications folder and opening now."
echo "  You can delete the downloaded folder."
open "$DEST"
sleep 2
osascript -e 'tell application "Terminal" to close (every window whose name contains "Install Monotone")' >/dev/null 2>&1 &
exit 0
