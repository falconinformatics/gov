"""The subjects gov sorts every dataset into, whatever the portal calls them."""

import re
from typing import Dict, List, NamedTuple, Optional, Pattern, Tuple


class Category(NamedTuple):
    key: str
    name: str
    #: Search words by language. English words also classify titles.
    words: Dict[str, Tuple[str, ...]]
    #: Theme code used by data.europa.eu, if it has a matching one.
    eu_theme: Optional[str] = None


def _words(en: str, **others: str) -> Dict[str, Tuple[str, ...]]:
    return {"en": tuple(en.split("|")), **{lang: tuple(text.split("|")) for lang, text in others.items()}}


CATEGORIES: Tuple[Category, ...] = (
    Category("economy", "Economy", _words(
        "economy|economic|gdp|gross domestic|trade|export|import|industry|industrial|inflation|prices|price index|business|manufacturing|tourism|enterprise|gni",
        es="economía|comercio|industria", fr="économie|commerce|industrie", pt="economia|comércio|indústria",
        de="wirtschaft|handel|industrie", it="economia|commercio|industria", ja="経済|産業"), "econ"),
    Category("finance", "Finance & budget", _words(
        "finance|financial|budget|expenditure|spending|tax|taxation|revenue|debt|bank|banking|procurement|loan|aid|credit|investment",
        es="presupuesto|gasto|impuestos", fr="budget|dépenses|finances", pt="orçamento|despesas|receitas",
        de="haushalt|finanzen|steuern", it="bilancio|spesa|finanze", ja="予算|財政"), "econ"),
    Category("population", "Population", _words(
        "population|census|demographic|birth|births|fertility|migration|migrant|household|marriage|refugee|displaced|ageing|urbanization|life expectancy",
        es="población|censo|demografía", fr="population|recensement|démographie", pt="população|censo|demografia",
        de="bevölkerung|zensus|demografie", it="popolazione|censimento|demografia", ja="人口|国勢調査"), "soci"),
    Category("health", "Health", _words(
        "health|hospital|disease|mortality|death|deaths|medical|vaccine|vaccination|vaccinated|immunization|malaria|hiv|covid|cancer|nutrition|smoking|tuberculosis|doctors|physicians|maternal|obesity|alcohol",
        es="salud|hospital|enfermedad", fr="santé|hôpital|maladie", pt="saúde|hospital|doença",
        de="gesundheit|krankenhaus|krankheit", it="salute|sanità|ospedale", ja="医療|健康"), "heal"),
    Category("education", "Education", _words(
        "education|school|schools|student|students|literacy|university|teacher|teachers|enrolment|enrollment|pupils|tertiary|learning|schooling",
        es="educación|escuela|estudiantes", fr="éducation|école|étudiants", pt="educação|escola|estudantes",
        de="bildung|schule|studierende", it="istruzione|scuola|studenti", ja="教育|学校"), "educ"),
    Category("environment", "Environment & climate", _words(
        "environment|environmental|climate|emission|emissions|pollution|air quality|water|rainfall|weather|temperature|forest|biodiversity|waste|co2|greenhouse|flood|drought|disaster|earthquake|sanitation|wildfire",
        es="medio ambiente|clima|agua", fr="environnement|climat|eau", pt="ambiente|clima|água",
        de="umwelt|klima|wasser", it="ambiente|clima|acqua", ja="環境|気象"), "envi"),
    Category("agriculture", "Agriculture & food", _words(
        "agriculture|agricultural|crop|crops|farm|farmers|food|livestock|irrigation|fishery|fisheries|fertilizer|cereal|rice|wheat|harvest|soil|hunger|undernourishment",
        es="agricultura|cultivos|alimentos", fr="agriculture|cultures|alimentation", pt="agricultura|alimentos|pecuária",
        de="landwirtschaft|ernährung|ernte", it="agricoltura|alimenti|colture", ja="農業|食品"), "agri"),
    Category("energy", "Energy", _words(
        "energy|electricity|power plant|solar|wind power|coal|oil|natural gas|fuel|renewable|petroleum|nuclear",
        es="energía|electricidad|combustible", fr="énergie|électricité|carburant", pt="energia|eletricidade|combustível",
        de="energie|strom|kraftstoff", it="energia|elettricità|carburante", ja="エネルギー|電力"), "ener"),
    Category("transport", "Transport", _words(
        "transport|transportation|road|roads|traffic|railway|rail|bus|vehicle|vehicles|airport|aviation|port|ports|bicycle|parking|freight|metro",
        es="transporte|tráfico|carreteras", fr="transport|trafic|routes", pt="transporte|trânsito|rodovias",
        de="verkehr|straße|fahrzeuge", it="trasporti|traffico|strade", ja="交通|道路"), "tran"),
    Category("geography", "Maps & places", _words(
        "boundaries|boundary|administrative|map|maps|geographic|geospatial|land use|land cover|address|addresses|elevation|parcels|settlements|coordinates|gis|buildings",
        es="límites|mapa|geografía", fr="limites|carte|géographie", pt="limites|mapa|geografia",
        de="grenzen|karte|geodaten", it="confini|mappa|geografia", ja="地図|境界"), "regi"),
    Category("government", "Government & law", _words(
        "government|election|elections|parliament|public administration|governance|corruption|legislation|court|courts|municipal|policy|democracy|rights|civil service",
        es="gobierno|elecciones|administración", fr="gouvernement|élections|administration", pt="governo|eleições|administração",
        de="regierung|wahl|verwaltung", it="governo|elezioni|amministrazione", ja="行政|選挙"), "gove"),
    Category("work", "Jobs & income", _words(
        "employment|unemployment|labour|labor|wage|wages|jobs|worker|workers|workforce|occupation|poverty|income|inequality|salary|salaries|pension|earnings|working|employed|unemployed|gini",
        es="empleo|desempleo|salarios", fr="emploi|chômage|salaires", pt="emprego|desemprego|salários",
        de="beschäftigung|arbeitslosigkeit|löhne", it="occupazione|disoccupazione|salari", ja="雇用|賃金"), "soci"),
    Category("safety", "Safety & crime", _words(
        "crime|crimes|police|accident|accidents|fire|violence|homicide|conflict|prison|terrorism|emergency|victims|traffic deaths|weapons|safety",
        es="delitos|policía|accidentes", fr="criminalité|police|accidents", pt="crime|polícia|acidentes",
        de="kriminalität|polizei|unfälle", it="criminalità|polizia|incidenti", ja="犯罪|事故"), "just"),
    Category("technology", "Science & technology", _words(
        "technology|internet|science|research|innovation|patent|patents|mobile|broadband|telecommunication|telecom|digital|artificial intelligence|ict|r&d|telephone",
        es="tecnología|ciencia|internet", fr="technologie|science|internet", pt="tecnologia|ciência|internet",
        de="technologie|wissenschaft|internet", it="tecnologia|scienza|internet", ja="科学|技術"), "tech"),
)

#: One or two search words per category, in the order above, for portals in other languages.
_MORE_LANGUAGES = {
    "nl": "economie,begroting,bevolking,gezondheid,onderwijs,milieu,landbouw,energie,verkeer,kaart,overheid,werk,veiligheid,technologie",
    "da": "økonomi,budget,befolkning,sundhed,skole,miljø,landbrug,energi,trafik,kort,kommune,beskæftigelse,sikkerhed,teknologi",
    "fi": "talous,talousarvio,väestö,terveys,koulu,ympäristö,maatalous,energia,liikenne,kartta,hallinto,työllisyys,turvallisuus,teknologia",
    "lv": "ekonomika,budžets,iedzīvotāji,veselība,izglītība,vide,lauksaimniecība,enerģija,transports,karte,pašvaldība,nodarbinātība,drošība,tehnoloģija",
    "hr": "gospodarstvo,proračun,stanovništvo,zdravstvo,obrazovanje,okoliš,poljoprivreda,energija,promet,karta,uprava,zapošljavanje,sigurnost,tehnologija",
    "sl": "gospodarstvo,proračun,prebivalstvo,zdravstvo,izobraževanje,okolje,kmetijstvo,energija,promet,karta,uprava,zaposlitev,varnost,tehnologija",
    "sr": "привреда,буџет,становништво,здравство,образовање,животна средина,пољопривреда,енергија,саобраћај,мапа,управа,запошљавање,безбедност,технологија",
    "mk": "економија,буџет,население,здравство,образование,животна средина,земјоделство,енергија,сообраќај,мапа,управа,вработување,безбедност,технологија",
    "ro": "economie,buget,populație,sănătate,educație,mediu,agricultură,energie,transport,hartă,administrație,ocupare,siguranță,tehnologie",
    "tr": "ekonomi,bütçe,nüfus,sağlık,eğitim,çevre,tarım,enerji,ulaşım,harita,belediye,istihdam,güvenlik,teknoloji",
    "he": "כלכלה,תקציב,אוכלוסייה,בריאות,חינוך,סביבה,חקלאות,אנרגיה,תחבורה,מפה,ממשלה,תעסוקה,משטרה,טכנולוגיה",
}
for _language, _line in _MORE_LANGUAGES.items():
    for _category, _word in zip(CATEGORIES, _line.split(",")):
        _category.words[_language] = (_word,)

OTHER = "other"
_BY_KEY = {category.key: category for category in CATEGORIES}


def _pattern(category: Category) -> Pattern[str]:
    words = {word for language in category.words.values() for word in language}
    spaced = sorted((re.escape(w) for w in words if w.isascii() or ord(w[0]) < 0x3000), key=len, reverse=True)
    unspaced = [re.escape(w) for w in words if ord(w[0]) >= 0x3000]  # Japanese has no word boundaries
    return re.compile(r"\b(?:" + "|".join(spaced) + r")\b" + "".join("|" + w for w in unspaced), re.IGNORECASE)


_PATTERNS = {category.key: _pattern(category) for category in CATEGORIES}


def get_category(key: str) -> Category:
    """Return a category by key or by name ("health", "Finance & budget")."""
    wanted = key.strip().lower()
    for category in CATEGORIES:
        if wanted in (category.key, category.name.lower()):
            return category
    raise ValueError(f"Unknown category {key!r}. Choose from: {', '.join(_BY_KEY)}.")


_UNIT = re.compile(r"\([^)]*\)|% of .*|\bper (?:capita|person|[\d,]+)\b.*", re.IGNORECASE)


def classify(title: str, extra: str = "") -> str:
    """Best category for a dataset, judged from its title first, then its tags or description.

    "Access to electricity (% of population)" is about electricity, so units count for less,
    and when two subjects tie the one named first wins.
    """
    subject = _UNIT.sub(" ", title)
    best, best_rank = OTHER, (0.0, 0)
    for key, pattern in _PATTERNS.items():
        found = list(pattern.finditer(subject))
        score = 3.0 * len(found) + 0.5 * len(pattern.findall(title)) + min(len(pattern.findall(extra[:600])), 3)
        rank = (score, -found[0].start() if found else -len(title))
        if score and rank > best_rank or score > best_rank[0]:
            best, best_rank = key, rank
    return best


def search_words(key: str, language: str = "en") -> List[str]:
    """A few words that find this category on a portal in the given language."""
    words = _BY_KEY[key].words
    return list(words.get(language, words["en"])[:4])
