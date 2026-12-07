"""The single table of JWST imaging filters and their display colours.

This is the only place filter colours are defined (Constitution Principle III).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

log = logging.getLogger(__name__)

RGB = tuple[float, float, float]


@dataclass(frozen=True)
class Filter:
    name: str
    instrument: str  # "NIRCAM", "MIRI" or "UNKNOWN"
    wavelength_nm: tuple[float, float, float]  # (min, pivot, max)
    colour: RGB

    @property
    def pivot_nm(self) -> float:
        return self.wavelength_nm[1]

    @property
    def bandwidth_nm(self) -> float:
        return self.wavelength_nm[2] - self.wavelength_nm[0]


UNKNOWN_COLOUR: RGB = (0.8, 0.8, 0.8)

# name: (instrument, (min, pivot, max) nm, (r, g, b))
_TABLE: dict[str, tuple[str, tuple[float, float, float], RGB]] = {
    # NIRCam short wavelength
    "F070W": ("NIRCAM", (610, 695, 780), (0.42, 0.40, 0.81)),
    "F090W": ("NIRCAM", (793, 899, 1004), (0.42, 0.40, 0.93)),
    "F115W": ("NIRCAM", (1010, 1146, 1281), (0.43, 0.43, 1.00)),
    "F140M": ("NIRCAM", (1330, 1404, 1479), (0.43, 0.56, 1.00)),
    "F150W": ("NIRCAM", (1331, 1500, 1669), (0.43, 0.61, 1.00)),
    "F150W2": ("NIRCAM", (1000, 1500, 2000), (0.56, 0.79, 0.98)),
    "F162M": ("NIRCAM", (1542, 1627, 1712), (0.43, 0.69, 1.00)),
    "F164N": ("NIRCAM", (1635, 1644, 1653), (0.43, 0.70, 1.00)),
    "F182M": ("NIRCAM", (1721, 1844, 1966), (0.44, 0.81, 1.00)),
    "F187N": ("NIRCAM", (1864, 1875, 1885), (0.44, 0.83, 1.00)),
    "F200W": ("NIRCAM", (1754, 1999, 2274), (0.44, 0.88, 1.00)),
    "F210M": ("NIRCAM", (1991, 2094, 2197), (0.45, 0.95, 0.97)),
    "F212N": ("NIRCAM", (2110, 2120, 2132), (0.46, 0.97, 0.96)),
    # NIRCam long wavelength
    "F250M": ("NIRCAM", (2412, 2504, 2595), (0.59, 1.00, 0.779)),
    "F277W": ("NIRCAM", (2431, 2783, 3136), (0.71, 1.00, 0.67)),
    "F300M": ("NIRCAM", (2831, 2993, 3154), (0.79, 1.00, 0.59)),
    "F322W2": ("NIRCAM", (2434, 3227, 4018), (1.00, 0.95, 0.43)),
    "F323N": ("NIRCAM", (3217, 3236, 3256), (0.89, 1.00, 0.49)),
    "F335M": ("NIRCAM", (3183, 3359, 3534), (0.95, 1.00, 0.45)),
    "F356W": ("NIRCAM", (3138, 3554, 3971), (1.00, 0.88, 0.42)),
    "F360M": ("NIRCAM", (3424, 3617, 3810), (1.00, 0.88, 0.42)),
    "F405N": ("NIRCAM", (4028, 4050, 4073), (0.99, 0.65, 0.42)),
    "F410M": ("NIRCAM", (3878, 4092, 4305), (0.99, 0.65, 0.42)),
    "F430M": ("NIRCAM", (4165, 4282, 4399), (0.99, 0.54, 0.42)),
    "F444W": ("NIRCAM", (3883, 4434, 4994), (0.99, 0.49, 0.42)),
    "F460M": ("NIRCAM", (4511, 4627, 4743), (0.91, 0.41, 0.42)),
    "F466N": ("NIRCAM", (4629, 4655, 4681), (0.89, 0.41, 0.42)),
    "F470N": ("NIRCAM", (4684, 4708, 4732), (0.85, 0.41, 0.42)),
    "F480M": ("NIRCAM", (4656, 4802, 4948), (0.80, 0.41, 0.42)),
    # MIRI imaging
    "F560W": ("MIRI", (5054, 5635, 6171), (0.74, 0.40, 0.84)),
    "F770W": ("MIRI", (6581, 7639, 8687), (0.62, 0.49, 0.87)),
    "F1000W": ("MIRI", (9023, 9953, 10891), (0.37, 0.47, 0.88)),
    "F1130W": ("MIRI", (10953, 11309, 11667), (0.47, 0.62, 0.93)),
    "F1280W": ("MIRI", (11588, 12810, 14115), (0.22, 0.83, 0.83)),
    "F1500W": ("MIRI", (13527, 15064, 16640), (0.35, 0.84, 0.33)),
    "F1800W": ("MIRI", (16519, 17984, 19502), (0.65, 0.83, 0.32)),
    "F2100W": ("MIRI", (18477, 20795, 23159), (1.00, 0.68, 0.20)),
    "F2550W": ("MIRI", (23301, 25365, 26733), (0.81, 0.44, 0.45)),
    # MIRI coronagraphic
    "F1065C": ("MIRI", (10150, 10650, 11150), (0.49, 0.42, 0.82)),
    "F1140C": ("MIRI", (10900, 11400, 11900), (0.40, 0.84, 0.81)),
    "F1550C": ("MIRI", (15100, 15500, 15900), (0.57, 1.00, 0.84)),
    "F2300C": ("MIRI", (22200, 23000, 23800), (1.00, 0.87, 0.20)),
}

FILTERS: dict[str, Filter] = {
    name: Filter(name, inst, wl, colour) for name, (inst, wl, colour) in _TABLE.items()
}

_FILTER_TOKEN = re.compile(r"F\d{3,4}[WMNC]2?", re.IGNORECASE)


def filter_tokens(text: str) -> list[str]:
    """All filter-like tokens in a string, upper case, in order of appearance."""
    return [t.upper() for t in _FILTER_TOKEN.findall(text)]


def choose_filter(tokens: list[str]) -> str | None:
    """Pick the defining filter from tokens like ['F150W2', 'F162M'].

    When a wide filter is paired with a narrower one (NIRCam pupil-wheel filters),
    the narrowest known filter defines the passband.
    """
    known = [t for t in tokens if t in FILTERS]
    if known:
        return min(known, key=lambda t: FILTERS[t].bandwidth_nm)
    return tokens[0] if tokens else None


def lookup(name: str, instrument: str | None = None) -> Filter:
    """Find a filter by name; tolerant of CLEAR-/-BRIGHTSKY decorations and case.

    Unknown filters log a warning and get a neutral grey colour.
    """
    chosen = choose_filter(filter_tokens(name or ""))
    if chosen and chosen in FILTERS:
        return FILTERS[chosen]
    label = chosen or (name or "").upper() or "UNKNOWN"
    log.warning("Unknown filter %r: using neutral grey %s", name, UNKNOWN_COLOUR)
    return Filter(label, (instrument or "UNKNOWN").upper(), (0.0, 0.0, 0.0), UNKNOWN_COLOUR)


def from_header(filter_value: str | None, pupil_value: str | None, instrument: str | None) -> Filter:
    """Resolve the filter from FITS header values (FILTER, PUPIL, INSTRUME)."""
    tokens = filter_tokens(f"{filter_value or ''} {pupil_value or ''}")
    if not tokens:
        return lookup(filter_value or "", instrument)
    return lookup(choose_filter(tokens) or "", instrument)
