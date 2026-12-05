from app.models.analytics import Notification, PriceHistory, Recommendation
from app.models.config import Airport, PassengerConfiguration, SearchConfig
from app.models.offers import (
    Airline,
    BaggageAllowance,
    BookingLink,
    CheapestDateResult,
    FlightOffer,
    FlightSegment,
    SearchRun,
)

__all__ = [
    "Airline",
    "Airport",
    "BaggageAllowance",
    "BookingLink",
    "CheapestDateResult",
    "FlightOffer",
    "FlightSegment",
    "Notification",
    "PassengerConfiguration",
    "PriceHistory",
    "Recommendation",
    "SearchConfig",
    "SearchRun",
]
