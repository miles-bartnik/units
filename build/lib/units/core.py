import pandas as pd
from typing import List
import re
import math
import duckdb
import warnings

_unit_regex = r"(?P<symbol>[°A-Za-z]+?)\^(?P<exponent>-?[\.\d]+?)"

_supported_units = pd.DataFrame.from_records(
    [
        {
            "name": "second",
            "SI_equivalent": "s^1",
            "conversion_factor": 1,
            "symbol": "s",
        },
        {
            "name": "minute",
            "SI_equivalent": "s^1",
            "conversion_factor": 60,
            "symbol": "min",
        },
        {
            "name": "hour",
            "SI_equivalent": "s^1",
            "conversion_factor": 3600,
            "symbol": "h",
        },
        {
            "name": "day",
            "SI_equivalent": "s^1",
            "conversion_factor": 86400,
            "symbol": "day",
        },
        {
            "name": "solar day",
            "SI_equivalent": "s^1",
            "conversion_factor": 86400,
            "symbol": "solar_day",
        },
        {
            "name": "month",
            "SI_equivalent": "month^1",
            "conversion_factor": 1,
            "symbol": "month",
        },
        {
            "name": "metre",
            "SI_equivalent": "m^1",
            "conversion_factor": 1,
            "symbol": "m",
        },
        {
            "name": "inch",
            "SI_equivalent": "m^1",
            "conversion_factor": 0.0254,
            "symbol": "in",
        },
        {
            "name": "foot",
            "SI_equivalent": "m^1",
            "conversion_factor": 0.3048,
            "symbol": "foot",
        },
        {
            "name": "mile",
            "SI_equivalent": "m^1",
            "conversion_factor": 1609.344,
            "symbol": "mi",
        },
        {
            "name": "gram",
            "SI_equivalent": "g^1",
            "conversion_factor": 1,
            "symbol": "g",
        },
        {
            "name": "pound",
            "SI_equivalent": "g^1",
            "conversion_factor": 453.59237,
            "symbol": "lb",
        },
        {
            "name": "ounce",
            "SI_equivalent": "g^1",
            "conversion_factor": 28.349523125,
            "symbol": "oz",
        },
        {
            "name": "troy_pound",
            "SI_equivalent": "g^1",
            "conversion_factor": 373.2417216,
            "symbol": "lbt",
        },
        {
            "name": "troy_ounce",
            "SI_equivalent": "g^1",
            "conversion_factor": 31.1034768,
            "symbol": "ozt",
        },
        {
            "name": "ampere",
            "SI_equivalent": "A^1",
            "conversion_factor": 1,
            "symbol": "A",
        },
        {
            "name": "kelvin",
            "SI_equivalent": "K^1",
            "conversion_factor": 1,
            "symbol": "K",
        },
        {
            "name": "mole",
            "SI_equivalent": "mol^1",
            "conversion_factor": 1,
            "symbol": "mol",
        },
        {
            "name": "candela",
            "SI_equivalent": "cd^1",
            "conversion_factor": 1,
            "symbol": "cd",
        },
        {
            "name": "tonne",
            "SI_equivalent": "g^1",
            "conversion_factor": 10**6,
            "symbol": "t",
        },
        {
            "name": "fahrenheit",
            "SI_equivalent": "K^1",
            "conversion_factor": round(5 / 9, 10),
            "symbol": "°F",
        },
        {
            "name": "celcius",
            "SI_equivalent": "K^1",
            "conversion_factor": 1,
            "symbol": "°C",
        },
        {
            "name": "joule",
            "SI_equivalent": "kg^1m^2s^-2",
            "conversion_factor": 1,
            "symbol": "J",
        },
        {
            "name": "british thermal unit",
            "SI_equivalent": "kg^1m^2s^-2",
            "conversion_factor": 1055.05585262,
            "symbol": "Btu",
        },
        {
            "name": "volt",
            "SI_equivalent": "kg^1m^2s^-3A^-1",
            "conversion_factor": 1,
            "symbol": "V",
        },
        {
            "name": "hertz",
            "SI_equivalent": "s^-1",
            "conversion_factor": 1,
            "symbol": "Hz",
        },
        {
            "name": "revolutions_per_minute",
            "SI_equivalent": "s^-1",
            "conversion_factor": round(1 / 60, 10),
            "symbol": "rpm",
        },
        {
            "name": "litre",
            "SI_equivalent": "m^3",
            "conversion_factor": 1,
            "symbol": "L",
        },
        {
            "name": "newton",
            "SI_equivalent": "kg^1m^1s^-2",
            "conversion_factor": 1,
            "symbol": "N",
        },
        {
            "name": "pound-force",
            "SI_equivalent": "kg^1m^1s^-2",
            "conversion_factor": 4.448222,
            "symbol": "lbf",
        },
        {
            "name": "pascal",
            "SI_equivalent": "kg^1m^-1s^-2",
            "conversion_factor": 1,
            "symbol": "Pa",
        },
        {
            "name": "pound-force per square inch",
            "SI_equivalent": "kg^1m^-1s^-2",
            "conversion_factor": 6894.757,
            "symbol": "psi",
        },
        {
            "name": "coulumb",
            "SI_equivalent": "A^1s^1",
            "conversion_factor": 1,
            "symbol": "C",
        },
        {
            "name": "radian",
            "SI_equivalent": "rad^1",
            "conversion_factor": 1,
            "symbol": "rad",
        },
        {
            "name": "degree",
            "SI_equivalent": "rad^1",
            "conversion_factor": 180 / math.pi,
            "symbol": "deg",
        },
        {
            "name": "knot",
            "SI_equivalent": "m^1s^-1",
            "conversion_factor": 0.514444,
            "symbol": "kn",
        },
    ]
)

_SI_prefixes = pd.DataFrame.from_records(
    [
        {"name": "queta", "symbol": "Q", "exponent": 30},
        {"name": "ronna", "symbol": "R", "exponent": 27},
        {"name": "yotta", "symbol": "Y", "exponent": 24},
        {"name": "zetta", "symbol": "Z", "exponent": 21},
        {"name": "exa", "symbol": "E", "exponent": 18},
        {"name": "peta", "symbol": "P", "exponent": 15},
        {"name": "tera", "symbol": "T", "exponent": 12},
        {"name": "giga", "symbol": "G", "exponent": 9},
        {"name": "mega", "symbol": "M", "exponent": 6},
        {"name": "kilo", "symbol": "k", "exponent": 3},
        {"name": "hecta", "symbol": "h", "exponent": 2},
        {"name": "deca", "symbol": "da", "exponent": 1},
        {"name": "", "symbol": "", "exponent": 0},
        {"name": "quecto", "symbol": "q", "exponent": -30},
        {"name": "ronto", "symbol": "r", "exponent": -27},
        {"name": "yocto", "symbol": "y", "exponent": -24},
        {"name": "zepto", "symbol": "z", "exponent": -21},
        {"name": "atto", "symbol": "a", "exponent": -18},
        {"name": "femto", "symbol": "f", "exponent": -15},
        {"name": "pico", "symbol": "p", "exponent": -12},
        {"name": "nano", "symbol": "n", "exponent": -9},
        {"name": "micro", "symbol": "μ", "exponent": -6},
        {"name": "milli", "symbol": "m", "exponent": -3},
        {"name": "centi", "symbol": "c", "exponent": -2},
        {"name": "deci", "symbol": "d", "exponent": -1},
    ]
)


def _fahrenheit_rankine(unit_value):
    unit_value = unit_value + 459.67
    return unit_value


def _rankine_fahrenheit(unit_value):
    unit_value = unit_value - 459.67
    return unit_value


def _celcius_kelvin(unit_value):
    unit_value = unit_value + 273.15
    return unit_value


def _kelvin_celcius(unit_value):
    unit_value = unit_value - 273.15
    return unit_value


def _rankine_kelvin(unit_value):
    return unit_value * 5 / 9


def _kelvin_rankine(unit_value):
    return unit_value * 9 / 5


_harvestman = duckdb.connect(":memory:")

_combined_units = _harvestman.execute(
    rf"""
WITH supported_units AS (
        SELECT *, 
               CASE 
                    WHEN (LOG(conversion_factor)-FLOOR(LOG(conversion_factor))) BETWEEN -POW(10, -10) AND POW(10, -10) 
                    THEN TRUE 
                    ELSE FALSE 
               END AS conversion_factor_check
        FROM _supported_units
        ),
    si_units AS (
        SELECT * FROM supported_units 
        WHERE conversion_factor_check IS TRUE
        ),
    non_si_units AS (
        SELECT * FROM supported_units 
        WHERE NOT conversion_factor_check IS TRUE
    ),
    si_prefixes AS (
        SELECT name AS prefix_name, symbol AS prefix_symbol, exponent AS prefix_exponent FROM _SI_prefixes
        ),
    combined_si_units AS (
        SELECT si_units.name,
               si_units.symbol,
               si_units.si_equivalent,
               si_units.conversion_factor,
               si_prefixes.prefix_name,
               si_prefixes.prefix_exponent,
               si_prefixes.prefix_symbol 
        FROM si_units CROSS JOIN si_prefixes
        ),
    combined_non_si_units AS ( 
        SELECT non_si_units.name,
               non_si_units.symbol,
               non_si_units.si_equivalent,
               non_si_units.conversion_factor,
               si_prefixes.prefix_name,
               si_prefixes.prefix_exponent,
               si_prefixes.prefix_symbol 
        FROM non_si_units 
        CROSS JOIN 
        (SELECT * FROM si_prefixes WHERE prefix_name='') AS si_prefixes
        ),
    combined_units AS (
        SELECT name,
               symbol,
               si_equivalent,
               conversion_factor,
               prefix_name,
               prefix_exponent, 
               prefix_symbol, 
               TRUE AS is_si,
        FROM combined_si_units 
        UNION 
        SELECT name,
               symbol,
               si_equivalent,
               conversion_factor,
               prefix_name,
               prefix_exponent, 
               prefix_symbol, 
               FALSE AS is_si 
        FROM combined_non_si_units
        )
SELECT CONCAT(prefix_name, name) AS unit_name,
       CONCAT(prefix_symbol, symbol) AS unit_symbol,
       si_equivalent AS unit_si_equivalent,
       conversion_factor AS unit_conversion_factor,
       prefix_exponent AS unit_prefix_exponent, 
       is_si AS unit_is_si
FROM combined_units
"""
).df()

_harvestman.close()


class Unit:
    def __init__(self, unit: str = ""):
        self.sub_units = pd.DataFrame()

        if unit:
            sub_units = (
                pd.DataFrame.from_records(
                    [match.groupdict() for match in re.finditer(_unit_regex, unit)]
                )
                .reset_index()
                .rename(columns={"index": "order"})
            )

            if "ft" in sub_units.symbol.unique():
                warnings.warn(
                    "WARNING: 'ft' defaults to femtoton. If imperial foot is required, it must be specified as 'foot'"
                )

            _harvestman = duckdb.connect(":memory:")

            self.sub_units = _harvestman.execute(
                rf"""
            WITH base AS (
            SELECT sub_units.order + 1 AS sub_unit_order,
                   sub_units.symbol AS sub_unit_symbol, 
                   CAST(sub_units.exponent AS FLOAT) AS sub_unit_exponent,
                   _combined_units.unit_name AS base_unit_name,
                   _combined_units.unit_symbol AS base_unit_symbol,
                   _combined_units.unit_si_equivalent AS base_unit_si_equivalent,
                   _combined_units.unit_conversion_factor AS conversion_factor,
                   _combined_units.unit_prefix_exponent AS prefix_exponent
            FROM sub_units
            LEFT JOIN _combined_units
            ON sub_units.symbol = _combined_units.unit_symbol
            ),
            ordered AS (
            SELECT MAX(sub_unit_order) AS sub_unit_order,
                   sub_unit_symbol,
                   SUM(sub_unit_exponent) AS sub_unit_exponent,
                   FIRST(base_unit_name) AS base_unit_name,
                   FIRST(base_unit_symbol) AS base_unit_symbol,
                   FIRST(base_unit_si_equivalent) AS base_unit_si_equivalent,
                   PRODUCT(conversion_factor) AS conversion_factor,
                   SUM(prefix_exponent) AS prefix_exponent
            FROM base GROUP BY sub_unit_symbol
            HAVING SUM(sub_unit_exponent) != 0
            )
            SELECT ROW_NUMBER() OVER (ORDER BY sub_unit_order ASC) AS sub_unit_order,
                   sub_unit_symbol,
                   sub_unit_exponent,
                   base_unit_name,
                   base_unit_symbol,
                   base_unit_si_equivalent,
                   conversion_factor,
                   prefix_exponent
            FROM ordered
            """
            ).df()

            _harvestman.close()

        if not self.sub_units.empty:
            self.name = "".join(
                [
                    (
                        rf"{row['sub_unit_symbol']}^{int(row['sub_unit_exponent'])}"
                        if math.isclose(
                            row["sub_unit_exponent"],
                            math.floor(row["sub_unit_exponent"]),
                            rel_tol=1e10,
                            abs_tol=0,
                        )
                        else rf"{row['sub_unit_symbol']}^{float(row['sub_unit_exponent'])}"
                    )
                    for index, row in self.sub_units.sort_values(
                        ["sub_unit_exponent", "sub_unit_symbol"], ascending=False
                    ).iterrows()
                ]
            )

            self.si_equivalent_name = "".join(
                [
                    (
                        rf"{row['sub_unit_symbol']}^{int(row['sub_unit_exponent'])}"
                        if math.isclose(
                            row["sub_unit_exponent"],
                            math.floor(row["sub_unit_exponent"]),
                            rel_tol=1e10,
                            abs_tol=0,
                        )
                        else rf"{row['sub_unit_symbol']}^{float(row['sub_unit_exponent'])}"
                    )
                    for index, row in self.sub_units.sort_values(
                        ["sub_unit_exponent", "sub_unit_symbol"], ascending=False
                    ).iterrows()
                ]
            )

        else:
            self.name = ""

    def reciprocal(self):
        if not self.sub_units.empty:
            return Unit(
                "".join(
                    [
                        (
                            rf"{row['sub_unit_symbol']}^{int(-row['sub_unit_exponent'])}"
                            if math.isclose(
                                -row["sub_unit_exponent"],
                                math.floor(-row["sub_unit_exponent"]),
                                rel_tol=1e10,
                                abs_tol=0,
                            )
                            else rf"{row['sub_unit_symbol']}^{float(-row['sub_unit_exponent'])}"
                        )
                        for index, row in self.sub_units.sort_values(
                            ["sub_unit_exponent", "sub_unit_symbol"], ascending=False
                        ).iterrows()
                    ]
                )
            )
        else:
            return Unit()

    def _node_data(self):
        return {
            "label": self.name,
            "type": type(self),
            "base": type(self).__bases__[0],
        }

    def _inbound_edge_data(self):
        return {}

    def _outbound_edge_data(self):
        return {}


_combined_units["unit_si_equivalent_as_unit"] = _combined_units.apply(
    lambda row: Unit(row["unit_si_equivalent"]), axis=1
)


def value_to_si(value, unit):
    if not unit.name:
        return value, unit
    elif unit.name == "°F^1":
        return _rankine_kelvin(_fahrenheit_rankine(value)), Unit("K^1")
    elif unit.name == "°C^1":
        return _celcius_kelvin(value), Unit("K^1")
    elif unit.name == "°R^1":
        return _rankine_kelvin(value), Unit("K^1")
    else:
        sub_units = unit.sub_units

        _harvestman = duckdb.connect(":memory:")

        sub_units = _harvestman.execute(
            rf"""
        SELECT * FROM 
        (SELECT base_unit_si_equivalent, SUM(sub_unit_exponent) AS sub_unit_exponent, POWER(PRODUCT(conversion_factor*POWER(10, prefix_exponent)), SUM(sub_unit_exponent)) AS conversion_factor FROM sub_units GROUP BY base_unit_si_equivalent)
        WHERE sub_unit_exponent!=0
        ORDER BY sub_unit_exponent DESC, base_unit_si_equivalent ASC
        """
        ).df()

        _harvestman.close()

        conversion_factor = sub_units["conversion_factor"].product()

        si_equivalent = "".join(
            [
                rf"{row['symbol']}^{row['exponent']}"
                for index, row in pd.DataFrame.from_records(
                    [
                        {
                            "symbol": unit["symbol"],
                            "exponent": float(unit["exponent"])
                            * float(row["sub_unit_exponent"]),
                        }
                        for index, row in sub_units.iterrows()
                        for unit in [
                            match.groupdict()
                            for match in re.finditer(
                                _unit_regex,
                                row["base_unit_si_equivalent"],
                            )
                        ]
                    ]
                )
                .groupby("symbol")
                .sum()
                .reset_index()
                .sort_values(["exponent", "symbol"], ascending=False)
                .iterrows()
            ]
        )

        return value * conversion_factor, Unit(si_equivalent)


def convert_unit_value(value, source_unit, target_unit):
    si_value, si_unit = value_to_si(value, source_unit)

    if si_unit.sub_units.empty and source_unit.sub_units.empty:
        return value, target_unit

    if (
        not si_unit.sub_units[["sub_unit_exponent", "base_unit_si_equivalent"]]
        .sort_values(["sub_unit_exponent", "base_unit_si_equivalent"], ascending=False)
        .equals(
            value_to_si(0, target_unit)[1]
            .sub_units[["sub_unit_exponent", "base_unit_si_equivalent"]]
            .sort_values(
                ["sub_unit_exponent", "base_unit_si_equivalent"], ascending=False
            )
        )
    ):
        raise ValueError(
            rf"""
        SI base not equivalent
        """
        )

    if target_unit.name == "°F^1":
        return _rankine_fahrenheit(_kelvin_rankine(si_value)), target_unit
    elif target_unit.name == "°C^1":
        return _kelvin_celcius(si_value), target_unit
    elif target_unit.name == "°R^1":
        return (
            _kelvin_rankine(si_value),
            target_unit,
        )
    elif target_unit.name == "K^1":
        return si_value, target_unit
    else:
        sub_units = target_unit.sub_units

        _harvestman = duckdb.connect(":memory:")

        sub_units = _harvestman.execute(
            rf"""
            SELECT * FROM 
            (SELECT base_unit_si_equivalent, SUM(sub_unit_exponent) AS sub_unit_exponent, POWER(PRODUCT((1/conversion_factor)*POWER(10, -prefix_exponent)), -SUM(sub_unit_exponent)) AS conversion_factor FROM sub_units GROUP BY base_unit_si_equivalent)
            WHERE sub_unit_exponent!=0
            ORDER BY sub_unit_exponent DESC, base_unit_si_equivalent ASC
            """
        ).df()

        _harvestman.close()

        conversion_factor = 1 / sub_units["conversion_factor"].product()

        # si_equivalent = "".join(
        #     [
        #         rf"{row['symbol']}^{row['exponent']}"
        #         for index, row in pd.DataFrame.from_records(
        #             [
        #                 {
        #                     "symbol": unit["symbol"],
        #                     "exponent": float(unit["exponent"])
        #                     * float(row["sub_unit_exponent"]),
        #                 }
        #                 for index, row in sub_units.iterrows()
        #                 for unit in [
        #                     match.groupdict()
        #                     for match in re.finditer(
        #                         _unit_regex,
        #                         row["base_unit_si_equivalent"],
        #                     )
        #                 ]
        #             ]
        #         )
        #         .groupby("symbol")
        #         .sum()
        #         .reset_index()
        #         .sort_values(["exponent", "symbol"], ascending=False)
        #         .iterrows()
        #     ]
        # )

        return si_value * conversion_factor, target_unit
