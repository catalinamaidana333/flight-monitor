from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Airport, PassengerConfiguration, SearchConfig

INITIAL_AIRPORTS = [
    # Orígenes
    ("CNQ", "Aeropuerto Internacional Doctor Fernando Piragine Niveyro", "Corrientes", "Argentina", "ORIGIN"),
    ("RES", "Aeropuerto Internacional de Resistencia", "Resistencia", "Argentina", "ORIGIN"),
    ("AEP", "Aeroparque Jorge Newbery", "Buenos Aires", "Argentina", "ORIGIN"),
    ("EZE", "Aeropuerto Internacional Ministro Pistarini", "Buenos Aires", "Argentina", "ORIGIN"),
    ("ASU", "Aeropuerto Internacional Silvio Pettirossi", "Asunción", "Paraguay", "ORIGIN"),
    ("AGT", "Aeropuerto Internacional Guaraní", "Ciudad del Este", "Paraguay", "ORIGIN"),
    ("IGU", "Aeropuerto Internacional de Foz do Iguaçu", "Foz do Iguaçu", "Brasil", "ORIGIN"),
    # Destinos
    ("GIG", "Aeropuerto Internacional Galeão", "Río de Janeiro", "Brasil", "DESTINATION"),
    ("SDU", "Aeropuerto Santos Dumont", "Río de Janeiro", "Brasil", "DESTINATION"),
]


def ensure_initial_data(db: Session) -> None:
    """Siembra aeropuertos, configuración de pasajeros y búsqueda inicial de forma idempotente."""
    existing_codes = set(db.scalars(select(Airport.iata_code)).all())
    for iata_code, name, city, country, role in INITIAL_AIRPORTS:
        if iata_code not in existing_codes:
            db.add(
                Airport(
                    iata_code=iata_code,
                    name=name,
                    city=city,
                    country=country,
                    role=role,
                    is_active=True,
                )
            )

    if db.scalar(select(PassengerConfiguration).limit(1)) is None:
        db.add(
            PassengerConfiguration(
                adults=4,
                children=0,
                infants=0,
                cabin_class="economy",
                require_personal_item=True,
                require_carry_on=True,
                require_checked_bag=False,
            )
        )

    if db.scalar(select(SearchConfig).limit(1)) is None:
        db.add(
            SearchConfig(
                budget_total_usd=Decimal("800.00"),
                budget_per_adult_usd=Decimal("200.00"),
                market="US",
                window_start_date=date(2027, 3, 1),
                window_end_date=date(2027, 3, 31),
                preferred_departure_start=date(2027, 3, 12),
                preferred_departure_end=date(2027, 3, 13),
                preferred_return_start=date(2027, 3, 26),
                preferred_return_end=date(2027, 3, 27),
                min_stay_days=10,
                max_stay_days=16,
                max_exact_validations=10,
                scheduler_enabled=True,
                schedule_hour=9,
                schedule_minute=0,
                timezone="America/Argentina/Cordoba",
                telegram_enabled=False,
            )
        )

    db.commit()
