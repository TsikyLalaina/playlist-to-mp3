# Playlist → MP3

Download a YouTube playlist (or a single video) and convert every track to MP3,
with title/artist tags and cover art embedded.

## Requirements
- Python 3.9+
- ffmpeg (`brew install ffmpeg`)
- Recommended: a JavaScript runtime (Node or Deno) on your PATH, which YouTube now requires for some formats

## Run

```sh
./run.sh                                   # opens the window
./run.sh "https://www.youtube.com/playlist?list=..."            # command line
./run.sh "https://www.youtube.com/playlist?list=..." -o ~/Music/Mix -b 320
```

`run.sh` creates a local `.venv` on first launch and updates `yt-dlp` each time,
because YouTube changes often and an old yt-dlp is the most common cause of failures.

## Output

Files are saved to `~/Music/YouTube` by default:

```
~/Music/YouTube/
├── <Playlist name>/
│   ├── 01 - First song.mp3
│   └── 02 - Second song.mp3
└── Singles/
    └── Some video.mp3
```

- Private, removed or region-blocked videos are skipped; the rest still download.
- Re-running the same playlist only downloads new tracks. Downloaded IDs are
  tracked in `.downloaded.txt` in the output folder; delete it to force a full re-download.

Only download content you have the rights to (your own uploads, Creative Commons
or public-domain material, etc.). YouTube's Terms of Service restrict downloading.
