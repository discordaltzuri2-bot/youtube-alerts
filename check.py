"""Checks YouTube once and DMs new uploads. Run on a schedule by GitHub Actions."""
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

TOKEN = os.environ["DISCORD_TOKEN"]
USER_ID = os.environ["DISCORD_USER_ID"]

HANDLES = ["wemmbumc", "FlameFragsMC", "ParrotX2", "Spokeishere"]
STATE_FILE = Path("seen.json")
NS = {"a": "http://www.w3.org/2005/Atom",
      "yt": "http://www.youtube.com/xml/schemas/2015"}


def request(url, headers, data=None):
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()


def youtube(url):
    # The cookie skips YouTube's consent page
    return request(url, {"User-Agent": "Mozilla/5.0", "Cookie": "SOCS=CAI"})


def discord(path, body):
    reply = request(
        "https://discord.com/api/v10" + path,
        {"Authorization": f"Bot {TOKEN}", "Content-Type": "application/json",
         "User-Agent": "DiscordBot (https://github.com, 1.0)"},
        json.dumps(body).encode())
    return json.loads(reply)


def channel_id(handle):
    match = re.search(
        r'(?:rel="canonical" href="https://www\.youtube\.com/channel/|'
        r'feeds/videos\.xml\?channel_id=)(UC[\w-]{22})',
        youtube(f"https://www.youtube.com/@{handle}"))
    if not match:
        raise RuntimeError("couldn't find the channel ID")
    return match.group(1)


def main():
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    dm = discord("/users/@me/channels", {"recipient_id": USER_ID})["id"]
    send = lambda text: discord(f"/channels/{dm}/messages", {"content": text})
    if not state:
        send("Upload alerts are set up.")
    failed = False

    for handle in HANDLES:
        try:
            info = state.get(handle) or {"id": channel_id(handle), "seen": None}
            feed = ET.fromstring(youtube(
                "https://www.youtube.com/feeds/videos.xml?channel_id=" + info["id"]))
            entries = feed.findall("a:entry", NS)
            ids = [e.findtext("yt:videoId", namespaces=NS) for e in entries]

            if info["seen"] is None:  # first run: don't DM old videos
                info["seen"] = ids
                state[handle] = info
                print(f"@{handle}: now watching")
                continue

            for entry, video in reversed(list(zip(entries, ids))):
                if video not in info["seen"]:
                    title = entry.findtext("a:title", namespaces=NS)
                    send(f"**{handle}** uploaded: {title}\n"
                         f"https://www.youtube.com/watch?v={video}")
                    info["seen"] = (info["seen"] + [video])[-200:]
        except Exception as error:
            failed = True
            print(f"@{handle}: {type(error).__name__}: {error}")

    STATE_FILE.write_text(json.dumps(state))
    if failed:
        raise SystemExit(1)


main()
