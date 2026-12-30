# Statistiky našeho Minecraft serveru

Web běží na Vercelu.

- `public/` je samotný web.
- `api/data.py` stáhne statistiky ze serveru přes SFTP, nejvýš jednou za hodinu.
- Přihlášení je v nastavení projektu na Vercelu jako `SFTP_USER` a `SFTP_PASSWORD`.
