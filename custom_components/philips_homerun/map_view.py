"""Stabilní URL mapy pro dashboard.

Image entita servíruje PNG přes ``/api/image_proxy`` s tokenem v URL, což se
do karty nehodí (token se mění, cache drží starý obrázek). Tahle view vrací
aktuální mapu na stálé adrese ``/api/philips_homerun/map`` bez cache, takže
``picture-elements`` v dashboardu vždy ukáže poslední staženou mapu.
"""

from __future__ import annotations

import logging

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

MAP_URL = f"/api/{DOMAIN}/map"
_VIEW_FLAG = f"{DOMAIN}_map_view"


class HomerunMapView(HomeAssistantView):
    """Aktuální mapa robota jako PNG."""

    url = MAP_URL
    name = f"api:{DOMAIN}:map"
    requires_auth = True

    async def get(self, request: web.Request, **kwargs: object) -> web.Response:
        """Vrátí PNG; když mapa chybí, zkusí ji stáhnout z cloudu."""
        hass: HomeAssistant = request.app["hass"]
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            coordinator = entry.runtime_data
            png = coordinator.map_png
            if not png and coordinator.cloud_configured:
                await coordinator.async_update_map()
                png = coordinator.map_png
            if png:
                return web.Response(
                    body=png,
                    content_type="image/png",
                    headers={"Cache-Control": "no-store, max-age=0"},
                )
            return web.Response(status=404, text="Mapa zatím není k dispozici")
        return web.Response(status=404, text="Integrace není načtená")


def async_register_map_view(hass: HomeAssistant) -> None:
    """Zaregistruje view jednou pro celou doménu."""
    if hass.data.get(_VIEW_FLAG):
        return
    hass.http.register_view(HomerunMapView())
    hass.data[_VIEW_FLAG] = True
