"""Río Shopping publica tarifas y pases dinámicos. No se simulan compras."""

from datetime import date

HOME = "https://ocinerioshopping.es/"
PRICES = HOME + "precios-y-promociones"


def price(day: date) -> dict:
    return {
        "fuente": PRICES,
        "condiciones": "Sin dato. Comprueba en OCINE Río Shopping las tarifas de la fecha, los suplementos y las condiciones para socios.",
    }
