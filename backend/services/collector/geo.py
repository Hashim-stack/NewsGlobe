"""Works out which countries a story is ABOUT from its text. Independent of who published it."""
import re

from common.countries import iso_countries

# Extra words (demonyms, capitals, cities, institutions) on top of the official country name.
EXTRA = {
    "IN": "Indian,Indians,New Delhi,Delhi,Mumbai,Bengaluru,Bangalore,Chennai,Kolkata,Hyderabad,Lok Sabha,Rajya Sabha,Sensex,Nifty,Rupee,Kerala,Tamil Nadu,Maharashtra,Gujarat,Punjab",
    "US": "USA,American,Americans,Washington,New York,White House,Pentagon,Capitol Hill,Wall Street,California,Texas,Florida,Silicon Valley,Federal Reserve",
    "GB": "Britain,British,Britons,England,Scotland,Wales,London,Manchester,Downing Street,Westminster,Bank of England,NHS",
    "AE": "UAE,Emirati,Dubai,Abu Dhabi,Sharjah",
    "CA": "Canadian,Canadians,Ottawa,Toronto,Vancouver,Montreal,Quebec,Ontario,Alberta",
    "AU": "Australian,Australians,Sydney,Melbourne,Canberra,Queensland",
    "CN": "Chinese,Beijing,Shanghai,Shenzhen", "JP": "Japanese,Tokyo,Osaka", "DE": "German,Germans,Berlin,Bundestag",
    "FR": "French,Paris,Elysee", "IT": "Italian,Italians,Rome,Milan", "ES": "Spanish,Madrid,Barcelona",
    "RU": "Russian,Russians,Moscow,Kremlin", "UA": "Ukrainian,Ukrainians,Kyiv,Kiev", "IL": "Israeli,Israelis,Jerusalem,Tel Aviv",
    "PS": "Palestinian,Palestinians,Gaza,West Bank", "IR": "Iranian,Tehran", "IQ": "Iraqi,Baghdad", "SA": "Saudi,Riyadh",
    "QA": "Qatari,Doha", "PK": "Pakistani,Islamabad,Karachi,Lahore", "BD": "Bangladeshi,Dhaka", "LK": "Sri Lankan,Colombo",
    "NP": "Nepali,Kathmandu", "AF": "Afghan,Kabul", "KR": "South Korean,Seoul", "KP": "North Korean,Pyongyang",
    "TR": "Turkiye,Türkiye,Turkish,Ankara,Istanbul", "EG": "Egyptian,Cairo", "ZA": "South African,Johannesburg,Pretoria,Cape Town",
    "NG": "Nigerian,Abuja,Lagos", "KE": "Kenyan,Nairobi", "BR": "Brazilian,Brasilia,Sao Paulo,Rio de Janeiro",
    "MX": "Mexican,Mexico City", "AR": "Argentine,Argentinian,Buenos Aires", "VE": "Venezuelan,Caracas",
    "SG": "Singaporean", "MY": "Malaysian,Kuala Lumpur", "ID": "Indonesian,Jakarta", "TH": "Thai,Bangkok",
    "VN": "Vietnamese,Hanoi", "PH": "Filipino,Philippine,Manila", "NZ": "New Zealander,Auckland,Wellington",
    "IE": "Irish,Dublin", "NL": "Dutch,Amsterdam,The Hague", "BE": "Belgian,Brussels", "CH": "Swiss,Geneva,Zurich",
    "SE": "Swedish,Stockholm", "NO": "Norwegian,Oslo", "PL": "Polish government,Warsaw", "GR": "Greek,Athens",
    "PT": "Portuguese,Lisbon", "AT": "Austrian,Vienna", "DK": "Danish,Copenhagen", "FI": "Finnish,Helsinki",
    "SY": "Syrian,Damascus", "LB": "Lebanese,Beirut", "YE": "Yemeni,Sanaa", "SD": "Sudanese,Khartoum",
    "ET": "Ethiopian,Addis Ababa", "MM": "Burmese,Naypyidaw,Yangon", "CU": "Cuban,Havana", "CO": "Colombian,Bogota",
    "CL": "Chilean,Santiago de Chile", "PE": "Peruvian,Lima", "HK": "Hongkong", "TW": "Taiwanese,Taipei",
}
CASE_SENSITIVE = {"US": "US,U.S.", "GB": "UK,U.K."}
AMBIGUOUS = {"GE", "JO", "TD"}  # Georgia, Jordan, Chad: also common personal/place names
EXTRA.update({"GE": "Tbilisi", "JO": "Jordanian,Amman", "TD": "N'Djamena"})
HINDI = {"IN": "भारत,भारतीय,दिल्ली,मुंबई", "US": "अमेरिका,अमेरिकी", "GB": "ब्रिटेन,ब्रिटिश,लंदन",
         "CN": "चीन,बीजिंग", "PK": "पाकिस्तान,पाकिस्तानी", "RU": "रूस,रूसी,मॉस्को", "UA": "यूक्रेन",
         "PS": "फ़लस्तीन,फलस्तीन,फ़लस्तीनी,फलस्तीनी,ग़ज़ा,गज़ा,गाज़ा,गाजा", "IL": "इसराइल,इसराइली,इज़राइल,इज़रायल",
         "BD": "बांग्लादेश", "NP": "नेपाल", "LK": "श्रीलंका", "AE": "दुबई,यूएई", "CA": "कनाडा", "AU": "ऑस्ट्रेलिया",
         "IR": "ईरान", "JP": "जापान", "FR": "फ्रांस", "DE": "जर्मनी", "AF": "अफ़ग़ानिस्तान,अफगानिस्तान"}
for _iso, _words in HINDI.items():
    EXTRA[_iso] = f"{EXTRA.get(_iso, '')},{_words}"
IGNORE = re.compile(r"Indian Ocean|West Indies|Latin Americans?|South Americans?|Central Americans?|Native Americans?|"
                    r"New South Wales|New England|Gulf of Mexico|New Mexico", re.I)

_patterns = []
for name, iso2, *_ in iso_countries():
    words = [] if iso2 in AMBIGUOUS else [name]
    words += [w for w in EXTRA.get(iso2, "").split(",") if w]
    _patterns += [(w, iso2, re.I) for w in words]
    _patterns += [(w, iso2, 0) for w in CASE_SENSITIVE.get(iso2, "").split(",") if w]
# Longest first so "South Sudan" wins over "Sudan" and "Papua New Guinea" over "Guinea".
_patterns.sort(key=lambda p: -len(p[0]))
_compiled = [(re.compile(rf"(?<![\w\u0900-\u097F]){re.escape(w)}(?![\w\u0900-\u097F])", f), iso) for w, iso, f in _patterns]


def detect(title, summary=""):
    """Return [(iso2, score)] sorted by score; a title mention counts 3, a summary mention 1."""
    scores = {}
    for text, weight in ((title, 3), (summary, 1)):
        text = IGNORE.sub(" ", text)
        for pattern, iso in _compiled:
            text, n = pattern.subn(" ", text)
            if n:
                scores[iso] = scores.get(iso, 0) + weight * n
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
