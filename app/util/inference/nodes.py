"""Overzicht van welke services op welke host draaien."""

import asyncio

from app.util import litesqldb
from app.util.inference import imagegen, ollama, toolkit


async def services():
    """Checkt alle hosts en slaat het op (litesqldb.services() geeft de laatste check terug).

    Bv. {"http://10.0.0.5": {"imagegen": True, "ollama": True, "toolkit": False}}.
    """

    async def one(n):
        up = await asyncio.gather(imagegen.health(n), ollama.available(n), toolkit.available(n))
        return imagegen.HOSTS[n], dict(zip(("imagegen", "ollama", "toolkit"), up))

    result = dict(await asyncio.gather(*(one(n) for n in imagegen.NODES)))
    litesqldb.save_services(result)
    return result
