"""Stáhne statistiky hráčů ze serveru přes SFTP a uloží je do site/data.json."""
import base64
import json
import os
import re
from datetime import datetime, timezone

import paramiko

PLAYER_FILE = re.compile(r"^([0-9a-f-]{36})\.json$")


def connect():
    host, port = os.environ["SFTP_HOST"], int(os.environ["SFTP_PORT"])
    key_type, key = os.environ["SFTP_HOST_KEY"].split()[-2:]  # řádek z ssh-keyscan: "host typ klíč"
    client = paramiko.SSHClient()
    client.get_host_keys().add(
        f"[{host}]:{port}" if port != 22 else host,
        key_type,
        paramiko.PKey.from_type_string(key_type, base64.b64decode(key)),
    )
    client.connect(host, port, os.environ["SFTP_USER"], os.environ["SFTP_PASSWORD"],
                   allow_agent=False, look_for_keys=False)
    return client


def read_json(sftp, path):
    with sftp.open(path) as f:
        return json.load(f)


def list_players(sftp, folder):
    """Vrátí {uuid: cesta} pro soubory <uuid>.json ve složce."""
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
        for uuid, path in sorted(stats.items())
    ]


def main():
    with connect() as client, client.open_sftp() as sftp:
        players = read_players(sftp, os.environ["WORLD_DIR"])
    data = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "players": players}
    with open("site/data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
