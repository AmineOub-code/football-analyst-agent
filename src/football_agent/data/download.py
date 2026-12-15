"""Téléchargement des données ouvertes StatsBomb (matchs, événements, compositions).

Les fichiers sont mis en cache dans data/raw : relancer la commande ne retélécharge rien.
Usage : python -m football_agent.data.download
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

import httpx

from football_agent.config import COMPETITIONS, get_settings

log = logging.getLogger(__name__)


async def _fetch(client: httpx.AsyncClient, url: str, dest: Path, sem: asyncio.Semaphore) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    async with sem:
        for attempt in range(4):
            try:
                r = await client.get(url, timeout=60)
                r.raise_for_status()
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(".part")
                tmp.write_bytes(r.content)
                tmp.replace(dest)
                return
            except httpx.HTTPError as exc:
                wait = 2**attempt
                log.warning("échec %s (%s), nouvel essai dans %ss", url, exc, wait)
                await asyncio.sleep(wait)
        raise RuntimeError(f"impossible de télécharger {url}")


async def download_all(raw_dir: Path | None = None, concurrency: int = 8) -> list[int]:
    """Télécharge tout ce qu'il faut et renvoie la liste des identifiants de match."""
    s = get_settings()
    raw = raw_dir or s.data_dir / "raw"
    sem = asyncio.Semaphore(concurrency)
    match_ids: list[int] = []
    async with httpx.AsyncClient(follow_redirects=True) as client:
        await _fetch(client, f"{s.statsbomb_base_url}/competitions.json", raw / "competitions.json", sem)
        for comp_id, season_id, _ in COMPETITIONS:
            dest = raw / "matches" / f"{comp_id}_{season_id}.json"
            await _fetch(client, f"{s.statsbomb_base_url}/matches/{comp_id}/{season_id}.json", dest, sem)
            match_ids += [m["match_id"] for m in json.loads(dest.read_text(encoding="utf-8"))]
        tasks = []
        for mid in match_ids:
            for kind in ("events", "lineups"):
                tasks.append(
                    _fetch(client, f"{s.statsbomb_base_url}/{kind}/{mid}.json", raw / kind / f"{mid}.json", sem)
                )
        log.info("%d matchs, %d fichiers à vérifier", len(match_ids), len(tasks))
        await asyncio.gather(*tasks)
    return match_ids


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ids = asyncio.run(download_all())
    print(f"{len(ids)} matchs téléchargés")


if __name__ == "__main__":
    main()
