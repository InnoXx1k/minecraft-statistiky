"""Stáhne statistiky hráčů ze serveru přes SFTP do data.json, spouští ho GitHub Actions."""
import base64
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import paramiko

HOST = "play.minecrafthost.cz"
PORT = 2022
HOST_KEY_TYPE = "ssh-ed25519"
HOST_KEY = "AAAAC3NzaC1lZDI1NTE5AAAAILCRawTc2HqyqmD2kdR06F6KtZrZSsEiTrzV1VQWuixf"
# Offline režim používá UUID verze 3 (třetí skupina začíná trojkou). Staré online záznamy se nepočítají.
PLAYER_FILE = re.compile(r"^([0-9a-f]{8}-[0-9a-f]{4}-3[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12})\.json$")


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
    """Vrátí {uuid: cesta} pro soubory hráčů z offline režimu ve složce."""
    return {m[1]: f"{folder}/{m[0]}" for f in sftp.listdir(folder) if (m := PLAYER_FILE.match(f))}


def read_advancements(sftp, path):
    """Vrátí {id: datum dokončení} hotových pokroků, bez receptů."""
    done = {}
    for name, progress in read_json(sftp, path).items():
        if name == "DataVersion" or ":recipes/" in name or not progress["done"]:
            continue
        finished = max(progress["criteria"].values())
        done[name] = datetime.strptime(finished, "%Y-%m-%d %H:%M:%S %z").isoformat()
    return done


def read_players(sftp, world):
    names = {u["uuid"]: u["name"] for u in read_json(sftp, "usercache.json")}
    stats = list_players(sftp, f"{world}/players/stats")
    advancements = list_players(sftp, f"{world}/players/advancements")
    if not stats:
        raise RuntimeError(f"Ve složce {world}/players/stats nejsou žádné statistiky.")
    return [
        {
            "uuid": uuid,
            "name": names.get(uuid, f"Hráč {uuid[:8]}"),
            "stats": read_json(sftp, path)["stats"],
            "advancements": read_advancements(sftp, advancements[uuid]) if uuid in advancements else {},
        }
        for uuid, path in stats.items()
    ]


def collect():
    """Vrátí JSON se statistikami všech hráčů."""
    with connect() as client, client.open_sftp() as sftp:
        players = read_players(sftp, "world")
    updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return json.dumps({"updated": updated, "players": players}, ensure_ascii=False)


if __name__ == "__main__":
    Path("data.json").write_text(collect(), encoding="utf-8")
