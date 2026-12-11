#!/bin/zsh
# Sets up a local virtualenv on first run, then launches the app.
# Pass a URL to use command-line mode: ./run.sh "https://www.youtube.com/playlist?list=..."
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
fi
.venv/bin/pip install -q -U yt-dlp   # YouTube changes often; keep yt-dlp current
exec .venv/bin/python playlist_to_mp3.py "$@"
