"""Stáhne statistiky hráčů ze serveru přes SFTP a pošle je webu jako JSON."""
import base64
import json
import os
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler

import paramiko

HOST = "play.minecrafthost.cz"
PORT = 2022
HOST_KEY_TYPE = "ssh-ed25519"
HOST_KEY = "AAAAC3NzaC1lZDI1NTE5AAAAILCRawTc2HqyqmD2kdR06F6KtZrZSsEiTrzV1VQWuixf"
PLAYER_FILE = re.compile(r"^([0-9a-f-]{36})\.json$")


def connect():
    client = paramiko.SSHClient()
    client.get_host_keys().add(
        f"[{HOST}]:{PORT}",
        HOST_KEY_TYPE,
        paramiko.PKey.from_type_string(HOST_KEY_TYPE, base64.b64decode(HOST_KEY)),
    )
    client.connect(HOST, PORT, os.environ["SFTP_USER"], os.environ["SFTP_PASSWORD"],
                   allow_agent=False, look_for_keys=False)
    return client


def read_json(sftp, path):
    with sftp.open(path) as f:
        return json.load(f)


def list_players(sftp, folder):
    """Vrátí {uuid: cesta} pro soubory <uuid>.json ve složce, od nejstarší změny po nejnovější."""
    files = sorted(sftp.listdir_attr(folder), key=lambda f: f.st_mtime)
    return {m[1]: f"{folder}/{m[0]}" for f in files if (m := PLAYER_FILE.match(f.filename))}


def read_advancements(sftp, path):
    """Vrátí {id: datum dokončení} hotových pokroků, bez receptů."""
    done = {}
    for name, progress in read_json(sftp, path).items():
        if name == "DataVersion" or ":recipes/" in name or not progress["done"]:
            continue
        finished = max(progress["criteria"].values())
        done[name] = datetime.strptime(finished, "%Y-%m-%d %H:%M:%S %z").isoformat()
    return done


def merge(older, newer):
    """Spojí dva záznamy téhož hráče. Vznikly přepnutím serveru mezi online a offline režimem."""
    stats = {category: dict(values) for category, values in older["stats"].items()}
    for category, values in newer["stats"].items():
        target = stats.setdefault(category, {})
        for key, value in values.items():
            # "Čas od poslední smrti" a "bdění" se nesčítají, platí novější údaj.
            target[key] = value if key.startswith("minecraft:time_since_") else target.get(key, 0) + value
    advancements = dict(newer["advancements"])
    for key, date in older["advancements"].items():
        advancements[key] = min(date, advancements.get(key, date), key=datetime.fromisoformat)
    return {**newer, "stats": stats, "advancements": advancements}


def read_players(sftp, world):
    names = {u["uuid"]: u["name"] for u in read_json(sftp, "usercache.json")}
    stats = list_players(sftp, f"{world}/players/stats")
    advancements = list_players(sftp, f"{world}/players/advancements")
    if not stats:
        raise RuntimeError(f"Ve složce {world}/players/stats nejsou žádné statistiky.")
    players = {}
    for uuid, path in stats.items():
        player = {
            "uuid": uuid,
            "name": names.get(uuid, f"Hráč {uuid[:8]}"),
            "stats": read_json(sftp, path)["stats"],
            "advancements": read_advancements(sftp, advancements[uuid]) if uuid in advancements else {},
        }
        name = player["name"]
        players[name] = merge(players[name], player) if name in players else player
    return list(players.values())


def collect():
    """Vrátí JSON se statistikami všech hráčů."""
    with connect() as client, client.open_sftp() as sftp:
        players = read_players(sftp, "world")
    updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return json.dumps({"updated": updated, "players": players}, ensure_ascii=False)


class handler(BaseHTTPRequestHandler):
    """Vercel zavolá funkci nejvýš jednou za hodinu, jinak posílá uloženou odpověď."""

    def do_GET(self):
        # Adresa s parametry by obešla uloženou odpověď a zbytečně zatěžovala server.
        if self.path != "/api/data":
            self.send_error(404)
            return
        body = collect().encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800")
        self.end_headers()
        self.wfile.write(body)
