# Statistiky našeho Minecraft serveru

- `docs/` je samotný web.
- `api/data.py` čte statistiky ze serveru přes SFTP.
- GitHub: workflow `update.yml` ukládá statistiky do větve `data` a GitHub Pages zveřejňuje `docs/`.
- Vercel: dočasně, dokud neběží verze na GitHubu. Statistiky čte přímo přes `/api/data`.
