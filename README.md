# Heart Song feedback page

Second Heart Song page for public feedback. Mirrors the songs.3uppro.com showcase, without the song-creation studio.

- Page: site/index.html
- Server: server.py (Python standard library only)
- Build command: none needed (or `pip install -r requirements.txt`)
- Start command: `python3 server.py`

Environment variables:
- DATA_DIR: folder for tracking files (events.jsonl, comments.jsonl). Point it at a persistent disk to keep data across restarts.
- STATS_PASSWORD: password for /stats (basic auth, user "ken"). Stats are disabled if unset.
- JOIN_URL: Join 3Up Pro destination. Default https://3uppro.com/r.php?ref=teambuild2027. The button links to /join, which counts the click and redirects.
- SHARE_POST_URL: optional Facebook post URL for the share buttons.
