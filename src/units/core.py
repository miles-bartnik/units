import pandas as pd
from typing import List
import re
import math
import duckdb
import warnings
from datetime import datetime
from . import supported
import unicodedata

_supported_units = pd.DataFrame.from_records(
    supported.angular.units
    + supported.currency.units
    + supported.distance.units
    + supported.electrical_current.units
    + supported.electrical_charge.units
    + supported.energy.units
    + supported.force.units
    + supported.frequency.units
    + supported.luminosity.units
    + supported.mass.units
    + supported.quantity.units
    + supported.speed.units
    + supported.temperature.units
    + supported.time.units
    + supported.volume.units
)

currencies = [
    "\$",
    "\¢",
    "\£",
    "\¤",
    "\¥",
    "\֏",
    "\৲",
    "\৳",
    "\৻",
    "\૱",
    "\௹",
    "\฿",
    "\៛",
    "\₠",
    "\₡",
    "\₢",
    "\₣",
    "\₤",
    "\₥",
    "\₦",
    "\₧",
    "\₨",
    "\₩",
    "\₪",
    "\₫",
    "\€",
    "\₭",
    "\₮",
    "\₯",
    "\₰",
    "\₱",
    "\₲",
    "\₳",
    "\₴",
    "\₵",
    "\₶",
    "\₷",
    "\₸",
    "\₺",
    "\₻",
    "\₼",
    "\₽",
    "\₾",
    "\₿",
    "\﹩",
    "\＄",
    "\￠",
    "\￡",
    "\￥",
    "\￦",
]


_unit_regex = rf"(?P<symbol>[°A-Za-z{''.join(currencies)}]+?)\^(?P<exponent>-?[\.\d]+?)"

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
               si_units.root_unit,
               si_units.conversion_factor,
               si_prefixes.prefix_name,
               si_prefixes.prefix_exponent,
               si_prefixes.prefix_symbol 
        FROM si_units CROSS JOIN si_prefixes
        ),
    combined_non_si_units AS ( 
        SELECT non_si_units.name,
               non_si_units.symbol,
               non_si_units.root_unit,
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
               root_unit,
               conversion_factor,
               prefix_name,
               prefix_exponent, 
               prefix_symbol, 
               TRUE AS is_si,
        FROM combined_si_units 
        UNION 
        SELECT name,
               symbol,
               root_unit,
               conversion_factor,
               prefix_name,
               prefix_exponent, 
               prefix_symbol, 
               FALSE AS is_si 
        FROM combined_non_si_units
        )
SELECT CONCAT(prefix_name, name) AS prefixed_unit_name,
       CONCAT(prefix_symbol, symbol) AS prefixed_unit_symbol,
       name AS unit_name,
       symbol AS unit_symbol, 
       root_unit AS unit_root_unit,
       conversion_factor AS unit_conversion_factor,
       prefix_exponent AS unit_prefix_exponent, 
       is_si AS unit_is_si
FROM combined_units
"""
).df()

_shift_factors = pd.DataFrame.from_records(
    [
        {
            "source_unit": "°C",
            "target_unit": "K",
            "pre_shift_factor": 273.15,
            "conversion_factor": 1,
            "post_shift_factor": 0,
        },
        {
            "source_unit": "°C",
            "target_unit": "°R",
            "pre_shift_factor": 273.15,
            "conversion_factor": 9 / 5,
            "post_shift_factor": 0,
        },
        {
            "source_unit": "°C",
            "target_unit": "°F",
            "pre_shift_factor": 273.15,
            "conversion_factor": 9 / 5,
            "post_shift_factor": -459.67,
        },
        {
            "source_unit": "°F",
            "target_unit": "°R",
            "pre_shift_factor": 459.67,
            "conversion_factor": 1,
            "post_shift_factor": 0,
        },
        {
            "source_unit": "°F",
            "target_unit": "K",
            "pre_shift_factor": 459.67,
            "conversion_factor": 5 / 9,
            "post_shift_factor": 0,
        },
        {
            "source_unit": "°F",
            "target_unit": "°C",
            "pre_shift_factor": 459.67,
            "conversion_factor": 5 / 9,
            "post_shift_factor": -273.15,
        },
        {
            "source_unit": "K",
            "target_unit": "°R",
            "pre_shift_factor": 0,
            "conversion_factor": 9 / 5,
            "post_shift_factor": 0,
        },
        {
            "source_unit": "K",
            "target_unit": "°F",
            "pre_shift_factor": 0,
            "conversion_factor": 9 / 5,
            "post_shift_factor": 459.67,
        },
        {
            "source_unit": "K",
            "target_unit": "°C",
            "pre_shift_factor": 0,
            "conversion_factor": 1,
            "post_shift_factor": -273.15,
        },
        {
            "source_unit": "°R",
            "target_unit": "K",
            "pre_shift_factor": 0,
            "conversion_factor": 5 / 9,
            "post_shift_factor": 0,
        },
        {
            "source_unit": "°R",
            "target_unit": "°C",
            "pre_shift_factor": 0,
            "conversion_factor": 9 / 5,
            "post_shift_factor": -273.15,
        },
        {
            "source_unit": "°R",
            "target_unit": "°F",
            "pre_shift_factor": -459.67,
            "conversion_factor": 1,
            "post_shift_factor": 0,
        },
    ]
)

_harvestman.close()


class Unit:
    def __init__(
        self,
        unit: str = "",
        date_vector: pd.Series = pd.Series(
            data={"date": datetime.now().strftime("%d-%m-%Y")}
        ),
        macro_group: str = "",
    ):
        self.sub_units = pd.DataFrame()
        self.date_vector = date_vector
        self.macro_group = macro_group

        # Holy fuck I need to comment here on how fucking terribly pandas handles nan
        if (unit) and (type(unit) is str):
            if unit.lower() != "nan":
                sub_units = (
                    pd.DataFrame.from_records(
                        [match.groupdict() for match in re.finditer(_unit_regex, unit)]
                    )
                    .reset_index()
                    .rename(columns={"index": "order"})
                )
                if not sub_units.empty:
                    if "ft" in sub_units.symbol.unique():
                        warnings.warn(
                            "WARNING: 'ft' defaults to femtoton. If imperial foot is required, it must be specified as 'foot'"
                        )

                    _harvestman = duckdb.connect(":memory:")

                    try:
                        self.sub_units = _harvestman.execute(
                            rf"""
                        WITH base AS (
                        SELECT sub_units.order + 1 AS sub_unit_order,
                               sub_units.symbol AS sub_unit_symbol, 
                               CAST(sub_units.exponent AS FLOAT) AS sub_unit_exponent,
                               _combined_units.unit_name AS base_unit_name,
                               _combined_units.unit_symbol AS base_unit_symbol,
                               _combined_units.prefixed_unit_name AS base_prefixed_unit_name,
                               _combined_units.prefixed_unit_symbol AS base_prefixed_unit_symbol,
                               _combined_units.unit_root_unit AS base_unit_root_unit,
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
                               FIRST(base_prefixed_unit_name) AS base_prefixed_unit_name,
                               FIRST(base_prefixed_unit_symbol) AS base_prefixed_unit_symbol,
                               FIRST(base_unit_root_unit) AS base_unit_root_unit,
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
                               base_prefixed_unit_name,
                               base_prefixed_unit_symbol,
                               base_unit_root_unit,
                               conversion_factor,
                               prefix_exponent
                        FROM ordered
                        """
                        ).df()

                        _harvestman.close()

                    except:
                        self.sub_units = pd.DataFrame()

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

            self.root_unit_name = "".join(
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

        self._node_data = {
            "label": self.name,
            "type": type(self),
            "base": type(self).__bases__[0],
            "macro_group": self.macro_group,
        }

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

    def _inbound_edge_data(self):
        return {}

    def _outbound_edge_data(self):
        return {}


_combined_units["unit_root_unit_as_unit"] = _combined_units.apply(
    lambda row: Unit(row["unit_root_unit"]), axis=1
)


def value_to_si(value, unit):
    sub_units = unit.sub_units

    _harvestman = duckdb.connect(":memory:")

    sub_units = _harvestman.execute(
        rf"""
        WITH shift_values AS (
            SELECT CASE WHEN sub_unit_symbol == '°C' THEN (SELECT ) WHEN sub_unit_symbol == '°F' THEN  END AS pre_shift
            FROM sub_units
        )
        
        
    SELECT * FROM 
    (SELECT base_unit_root_unit, SUM(sub_unit_exponent) AS sub_unit_exponent, POWER(PRODUCT(conversion_factor*POWER(10, prefix_exponent)), SUM(sub_unit_exponent)) AS conversion_factor FROM sub_units GROUP BY base_unit_root_unit)
    WHERE sub_unit_exponent!=0
    ORDER BY sub_unit_exponent DESC, base_unit_root_unit ASC
    """
    ).df()

    _harvestman.close()

    conversion_factor = sub_units["conversion_factor"].product()

    root_unit = "".join(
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
                            row["base_unit_root_unit"],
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

    return value * conversion_factor, Unit(root_unit)


def convert_unit_value(value, source_unit, target_unit):
    si_value, si_unit = value_to_si(value, source_unit)

    if si_unit.sub_units.empty and source_unit.sub_units.empty:
        return value, target_unit

    if (
        not si_unit.sub_units[["sub_unit_exponent", "base_unit_root_unit"]]
        .sort_values(["sub_unit_exponent", "base_unit_root_unit"], ascending=False)
        .equals(
            value_to_si(0, target_unit)[1]
            .sub_units[["sub_unit_exponent", "base_unit_root_unit"]]
            .sort_values(["sub_unit_exponent", "base_unit_root_unit"], ascending=False)
        )
    ):
        raise ValueError(
            rf"""
        SI base not equivalent
        """
        )

    sub_units = target_unit.sub_units

    _harvestman = duckdb.connect(":memory:")

    sub_units = _harvestman.execute(
        rf"""
        SELECT * FROM (
                       SELECT base_unit_root_unit,
                              SUM(sub_unit_exponent) AS sub_unit_exponent,
                              POWER(PRODUCT((1/conversion_factor)*POWER(10, -prefix_exponent)),
                              -SUM(sub_unit_exponent)) AS conversion_factor 
                       FROM sub_units GROUP BY base_unit_root_unit)
                       WHERE sub_unit_exponent!=0
        ORDER BY sub_unit_exponent DESC, base_unit_root_unit ASC
        """
    ).df()

    _harvestman.close()

    conversion_factor = 1 / sub_units["conversion_factor"].product()

    # root_unit = "".join(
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
    #                         row["base_unit_root_unit"],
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
