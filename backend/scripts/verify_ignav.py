"""Script de verificación manual de Fase 1 contra la API real de Ignav.

Uso (desde la carpeta backend con .venv activo):
    python scripts/verify_ignav.py
    python scripts/verify_ignav.py --full   # Prueba también round-trip y booking-links
"""

import asyncio
import sys
from datetime import date

from app.core.config import settings
from app.providers.ignav import IgnavClient, IgnavError


async def main() -> None:
    if not settings.ignav_api_key:
        print("Error: falta IGNAV_API_KEY en el archivo .env de la raíz.")
        return

    run_full = "--full" in sys.argv
    client = IgnavClient()

    print("1) Consultando Cheapest Dates real: EZE -> GIG (marzo 2027, 4 adultos)...")
    try:
        res = await client.search_cheapest_dates(
            origin="EZE",
            destination="GIG",
            start_date=date(2027, 3, 10),
            end_date=date(2027, 3, 15),
            stay_days=14,
            adults=4,
            market="US",
        )
    except IgnavError as exc:
        print(f"Error al consultar Cheapest Dates: {exc}")
        return

    print(f"Resultados recibidos: {len(res.items)} fechas (observed_at={res.observed_at})")
    for item in res.items:
        print(
            f"  {item.departure_date} -> {item.return_date} | "
            f"status={item.availability_status} | "
            f"precio={item.total_price} {item.currency} | "
            f"verificacion={item.verification_status.value}"
        )

    if not run_full:
        print("\nPara probar también round-trip y booking-links ejecutá: python scripts/verify_ignav.py --full")
        return

    priced = [i for i in res.items if i.availability_status == "priced" and i.return_date]
    if not priced:
        print("\nNo hubo fechas con precio para probar round-trip.")
        return

    best = min(priced, key=lambda i: i.total_price or 0)
    print(f"\n2) Consultando Round Trip Fares real: {best.origin} -> {best.destination} ({best.departure_date} a {best.return_date})...")
    try:
        rt = await client.search_round_trip_fares(
            origin=best.origin,
            destination=best.destination,
            departure_date=best.departure_date,
            return_date=best.return_date,
            adults=4,
            market="US",
        )
    except IgnavError as exc:
        print(f"Error al consultar Round Trip Fares: {exc}")
        return

    print(f"Ofertas recibidas: {len(rt.offers)}")
    if rt.offers:
        print(f"Claves reales del primer itinerario: {list(rt.offers[0].raw_payload.keys())}")
        print(f"Campo 'bags' real: {rt.offers[0].raw_payload.get('bags')}")
    for idx, offer in enumerate(rt.offers[:3], start=1):
        print(
            f"  [{idx}] {offer.total_price} {offer.currency} "
            f"(~{offer.price_per_adult}/adulto) | {offer.verification_status.value} | "
            f"ida={offer.outbound.carrier} ({offer.outbound.stops_count} escalas, {offer.outbound.duration_minutes}m) | "
            f"vuelta={offer.return_leg.carrier} ({offer.return_leg.stops_count} escalas, {offer.return_leg.duration_minutes}m) | "
            f"ignav_id={offer.ignav_id}"
        )

    if rt.offers:
        first_id = rt.offers[0].ignav_id
        print(f"\n3) Consultando Booking Links real para ignav_id={first_id}...")
        try:
            links_res = await client.get_fare_booking_links(first_id)
        except IgnavError as exc:
            print(f"Error al consultar Booking Links: {exc}")
            return

        print(f"found={links_res.found} | enlaces={len(links_res.links)}")
        for link in links_res.links[:5]:
            print(f"  - {link.provider_name} ({link.provider_type}): {link.url}")


if __name__ == "__main__":
    asyncio.run(main())
