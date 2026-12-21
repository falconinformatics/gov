"""Common demographic and economic indicators. Percentages are returned as 0-100."""

from ._validation import require_non_negative, require_number, require_positive

Number = float


def rate_per(count: Number, population: Number, per: Number = 100_000) -> float:
    """Events per `per` people, e.g. cases per 100,000 residents."""
    return require_non_negative(count, "count") * require_positive(per, "per") / require_positive(population, "population")


def per_capita(total: Number, population: Number) -> float:
    """`total` divided evenly across the population, e.g. spending per resident."""
    # total may be negative (a deficit or net outflow), so only population is constrained.
    return require_number(total, "total") / require_positive(population, "population")


def dependency_ratio(young: Number, old: Number, working_age: Number) -> float:
    """Dependants (young plus old) per 100 people of working age."""
    dependants = require_non_negative(young, "young") + require_non_negative(old, "old")
    return dependants * 100 / require_positive(working_age, "working_age")


def sex_ratio(males: Number, females: Number) -> float:
    """Males per 100 females."""
    return require_non_negative(males, "males") * 100 / require_positive(females, "females")


def average_household_size(population: Number, households: Number) -> float:
    """People per household."""
    return require_non_negative(population, "population") / require_positive(households, "households")


def unemployment_rate(unemployed: Number, labour_force: Number) -> float:
    """Unemployed people as a percentage of the labour force."""
    jobless = require_non_negative(unemployed, "unemployed")
    workforce = require_positive(labour_force, "labour_force")
    if jobless > workforce:
        raise ValueError("unemployed cannot exceed labour_force.")
    return jobless * 100 / workforce


def cagr(start: Number, end: Number, periods: Number) -> float:
    """Compound annual growth rate between two values, as a percentage."""
    begin = require_positive(start, "start")
    finish = require_non_negative(end, "end")
    return ((finish / begin) ** (1 / require_positive(periods, "periods")) - 1) * 100
