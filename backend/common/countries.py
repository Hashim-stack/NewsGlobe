"""ISO 3166-1 data (via pycountry) with friendly names, slugs and flags."""
import re
import unicodedata

import pycountry

SHORT = {"US": "United States", "GB": "United Kingdom", "AE": "United Arab Emirates", "KR": "South Korea",
         "KP": "North Korea", "RU": "Russia", "IR": "Iran", "VN": "Vietnam", "SY": "Syria", "TZ": "Tanzania",
         "BO": "Bolivia", "VE": "Venezuela", "MD": "Moldova", "LA": "Laos", "BN": "Brunei", "TW": "Taiwan",
         "PS": "Palestine", "CD": "DR Congo", "CG": "Congo", "TR": "Turkey", "FM": "Micronesia", "VA": "Vatican City"}
SLUGS = {"AE": "uae"}


def slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def flag(iso2):
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in iso2)


def iso_countries():
    for c in pycountry.countries:
        name = SHORT.get(c.alpha_2) or getattr(c, "common_name", None) or c.name
        yield (name, c.alpha_2, c.alpha_3, SLUGS.get(c.alpha_2) or slugify(name), flag(c.alpha_2))
