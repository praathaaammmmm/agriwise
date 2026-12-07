"""Deterministic forecast wording (real mode). A forecast, clearly labelled, never advice."""

from __future__ import annotations

from app.providers.forecast import openmeteo as om


def answer(question: str, lang: str, client) -> dict:
    hi = lang == "hi"
    try:
        d = client.latest()
    except om.ForecastError:
        return {"text": ("मौसम का पूर्वानुमान अभी नहीं मिल सका।" if hi else "The weather forecast could not be fetched right now."),
                "reason": "FORECAST_UNAVAILABLE"}
    days = d["days"][:3]
    if hi:
        parts = [f"{x['date']}: अधिकतम {x['temperature_2m_max']} °C, न्यूनतम {x['temperature_2m_min']} °C, बारिश {x['precipitation_sum']} मिमी "
                 f"(संभावना {x['precipitation_probability_max']}%)" for x in days]
        text = ("पूर्वानुमान (Open-Meteo, ECMWF मॉडल, लगभग 25 किमी ग्रिड, पूरे इलाके के लिए): " + "; ".join(parts) +
                "। यह पूर्वानुमान है, पक्का नहीं; खेत का मौसम अलग हो सकता है।")
    else:
        parts = [f"{x['date']}: high {x['temperature_2m_max']} °C, low {x['temperature_2m_min']} °C, rain {x['precipitation_sum']} mm "
                 f"(chance {x['precipitation_probability_max']}%)" for x in days]
        text = ("Forecast (Open-Meteo, ECMWF model, about a 25 km grid, for the area): " + "; ".join(parts) +
                ". This is a forecast, not certain, and your field may differ.")
    return {"text": text, "entry": {"data_type": "weather_forecast", "status": "available", "provenance": "real",
                                    "label": "Model forecast for a ~25 km grid cell; not certain", "source": d["source"],
                                    "credit": d["credit"], "values": {"days": d["days"], "units": d["units"],
                                                                      "grid_point": d["grid_point"]}}}
