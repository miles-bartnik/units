import pandas as pd
from typing import List
import re
import math
import duckdb
import warnings
from datetime import datetime
from . import supported
import unicodedata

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

_supported_units = pd.DataFrame.from_records(
    [{"type": "angular"} | unit for unit in supported.angular.units]
    + [{"type": "currency"} | unit for unit in supported.currency.units]
    + [{"type": "distance"} | unit for unit in supported.distance.units]
    + [
        {"type": "electrical_current"} | unit
        for unit in supported.electrical_current.units
    ]
    + [
        {"type": "electrical_charge"} | unit
        for unit in supported.electrical_charge.units
    ]
    + [{"type": "energy"} | unit for unit in supported.energy.units]
    + [{"type": "force"} | unit for unit in supported.force.units]
    + [{"type": "frequency"} | unit for unit in supported.frequency.units]
    + [{"type": "luminosity"} | unit for unit in supported.luminosity.units]
    + [{"type": "mass"} | unit for unit in supported.mass.units]
    + [{"type": "pressure"} | unit for unit in supported.pressure.units]
    + [{"type": "quantity"} | unit for unit in supported.quantity.units]
    + [{"type": "speed"} | unit for unit in supported.speed.units]
    + [{"type": "temperature"} | unit for unit in supported.temperature.units]
    + [{"type": "time"} | unit for unit in supported.time.units]
    + [{"type": "volume"} | unit for unit in supported.volume.units]
)

_supported_units["root_unit_symbol"] = _supported_units.apply(
    lambda row: re.match(_unit_regex, row["root_unit"]).groupdict()["symbol"], axis=1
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

_harvestman = duckdb.connect(":memory:")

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
            "source_unit": "°F",
            "target_unit": "K",
            "pre_shift_factor": 459.67,
            "conversion_factor": 5 / 9,
            "post_shift_factor": 0,
        },
        {
            "source_unit": "°R",
            "target_unit": "K",
            "pre_shift_factor": 0,
            "conversion_factor": 5 / 9,
            "post_shift_factor": 0,
        },
    ]
)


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
            AND type NOT IN ['currency']
        ),
    non_si_units AS (
        SELECT * FROM supported_units 
        WHERE NOT conversion_factor_check IS TRUE
            OR type IN ['currency']
    ),
    si_prefixes AS (
        SELECT name AS prefix_name, symbol AS prefix_symbol, exponent AS prefix_exponent FROM _SI_prefixes
        ),
    combined_si_units AS (
        SELECT si_units.name,
               si_units.symbol,
               si_units.root_unit,
               si_units.root_unit_symbol,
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
               non_si_units.root_unit_symbol,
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
               root_unit_symbol,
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
               root_unit_symbol,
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
       root_unit AS root_unit,
       root_unit_symbol AS root_unit_symbol,
       0 AS pre_conversion_shift,
       conversion_factor AS conversion_factor,
       0 AS post_conversion_shift,
       prefix_exponent AS prefix_exponent, 
       is_si AS unit_is_si
FROM combined_units 
--LEFT JOIN _shift_factors
"""
).df()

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
                                           _combined_units.unit_name AS non_prefixed_unit_name,
                                           _combined_units.unit_symbol AS non_prefixed_unit_symbol,
                                           _combined_units.prefixed_unit_name AS unit_name,
                                           _combined_units.root_unit AS root_unit,
                                           _combined_units.conversion_factor AS conversion_factor,
                                           _combined_units.prefix_exponent AS prefix_exponent,
                                    FROM sub_units
                                    LEFT JOIN _combined_units
                                    ON sub_units.symbol = _combined_units.prefixed_unit_symbol
                                    ),
                                    ordered AS (
                                    SELECT MAX(sub_unit_order) AS sub_unit_order,
                                           FIRST(non_prefixed_unit_symbol) AS sub_unit_symbol,
                                           FIRST(non_prefixed_unit_name) AS sub_unit_name,
                                           SUM(sub_unit_exponent) AS sub_unit_exponent,
                                           FIRST(root_unit) AS root_unit,
                                           PRODUCT(conversion_factor) AS conversion_factor,
                                           SUM(prefix_exponent) AS prefix_exponent,
                                    FROM base GROUP BY sub_unit_symbol
                                    HAVING SUM(sub_unit_exponent) != 0
                                    )
                            SELECT ROW_NUMBER() OVER (ORDER BY sub_unit_order ASC) AS order,
                                   sub_unit_name AS unit_name,
                                   sub_unit_symbol AS symbol,
                                   root_unit AS root_unit,
                                   conversion_factor,
                                   sub_unit_exponent AS exponent,
                                   prefix_exponent,
                            FROM ordered
                            """
                        ).df()

                        _harvestman.close()

                    except:
                        self.sub_units = pd.DataFrame(
                            columns=[
                                "order",
                                "unit_name",
                                "symbol",
                                "root_unit",
                                "conversion_factor",
                                "exponent",
                                "prefix_exponent",
                            ]
                        )

        if not self.sub_units.empty:
            self.name = "".join(
                [
                    (
                        rf"{row['symbol']}^{int(row['exponent'])}"
                        if math.isclose(
                            row["exponent"],
                            math.floor(row["exponent"]),
                            rel_tol=1e10,
                            abs_tol=0,
                        )
                        else rf"{row['symbol']}^{float(row['exponent'])}"
                    )
                    for index, row in self.sub_units.sort_values(
                        ["exponent", "symbol"], ascending=False
                    ).iterrows()
                ]
            )

            self.root_unit_name = "".join(
                [
                    (
                        rf"{row['symbol']}^{int(row['exponent'])}"
                        if math.isclose(
                            row["exponent"],
                            math.floor(row["exponent"]),
                            rel_tol=1e10,
                            abs_tol=0,
                        )
                        else rf"{row['symbol']}^{float(row['exponent'])}"
                    )
                    for index, row in self.sub_units.sort_values(
                        ["exponent", "symbol"], ascending=False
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
                            rf"{row['symbol']}^{int(-row['exponent'])}"
                            if math.isclose(
                                -row["exponent"],
                                math.floor(-row["exponent"]),
                                rel_tol=1e10,
                                abs_tol=0,
                            )
                            else rf"{row['symbol']}^{float(-row['exponent'])}"
                        )
                        for index, row in self.sub_units.sort_values(
                            ["exponent", "symbol"], ascending=False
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


def get_conversion_plan(source_unit, target_unit):
    if source_unit.sub_units.empty:
        print("No sub_units found")
        return pd.DataFrame(
            columns=[
                "symbol",
                "root_unit",
                "apply_prefix",
                "apply_pre_shift",
                "apply_conversion",
                "apply_post_shift",
                "direction",
            ]
        )

    unit_from_sub_units = source_unit.sub_units
    unit_from_sub_units["direction"] = -1

    unit_to_sub_units = target_unit.sub_units
    unit_to_sub_units["direction"] = 1

    conversion_steps = pd.concat([unit_from_sub_units, unit_to_sub_units], axis=0)

    conversion_plan_query = rf"""
        SELECT conversion_steps.symbol AS symbol,
              conversion_steps.exponent AS exponent,
              conversion_steps.root_unit AS root_unit,
              conversion_steps.direction AS direction,
              conversion_steps.prefix_exponent AS prefix_exponent,
              si_prefixes.symbol AS prefix_symbol,
              POWER(10, -conversion_steps.direction*conversion_steps.prefix_exponent) AS apply_prefix,
              CASE 
                    WHEN (
                        _shift_factors.pre_shift_factor 
                        AND 
                        conversion_steps.direction=-1 
                        AND LEN(ARRAY(SELECT symbol FROM unit_from_sub_units))=1) 
                    THEN -conversion_steps.direction*_shift_factors.pre_shift_factor 
                    WHEN (
                        _shift_factors.post_shift_factor 
                        AND conversion_steps.direction=1 
                        AND LEN(ARRAY(SELECT symbol FROM unit_from_sub_units))=1) 
                    THEN conversion_steps.direction*_shift_factors.post_shift_factor 
                    ELSE 0 
                END AS apply_pre_shift,
              CASE 
                WHEN (
                _shift_factors.conversion_factor 
                AND conversion_steps.direction=-1
                ) 
                THEN 
                POWER(
                _shift_factors.conversion_factor, -conversion_steps.direction
                )
                WHEN (
                _shift_factors.conversion_factor 
                AND conversion_steps.direction=1
                ) 
                THEN 
                POWER(
                _shift_factors.conversion_factor, -conversion_steps.direction
                )  
                ELSE POWER(conversion_steps.conversion_factor, -conversion_steps.direction)
                END AS apply_conversion,
              CASE 
                WHEN (
                    _shift_factors.post_shift_factor 
                    AND 
                    conversion_steps.direction=-1 
                    AND 
                    LEN(ARRAY(SELECT symbol FROM unit_from_sub_units))=1
                ) 
                THEN 
                    conversion_steps.direction*_shift_factors.post_shift_factor 
                WHEN (
                    _shift_factors.pre_shift_factor 
                    AND 
                    conversion_steps.direction=1 
                    AND 
                    LEN(ARRAY(SELECT symbol FROM unit_from_sub_units))=1
                ) 
                THEN 
                    -conversion_steps.direction*_shift_factors.pre_shift_factor 
                ELSE 0 
                END AS apply_post_shift,
        FROM conversion_steps
        LEFT JOIN _shift_factors ON conversion_steps.symbol = _shift_factors.source_unit
        LEFT JOIN _SI_prefixes AS si_prefixes ON CAST(conversion_steps.prefix_exponent AS FLOAT) = CAST(si_prefixes.exponent AS FLOAT)
        WHERE conversion_steps.exponent!=0
        """

    _harvestman = duckdb.connect(":memory:")

    conversion_plan = _harvestman.execute(conversion_plan_query).df()

    _harvestman.close()

    return conversion_plan


def convert_unit_value(value, source_unit, target_unit):
    conversion_plan = get_conversion_plan(source_unit, target_unit)

    for index, row in conversion_plan.iterrows():
        if row["direction"] == 1:
            value = (
                (value * row["apply_prefix"] + row["apply_pre_shift"])
                * row["apply_conversion"]
            ) ** row["exponent"] + row["apply_post_shift"]

        else:
            value = (
                ((value + row["apply_pre_shift"]) * row["apply_prefix"])
                * row["apply_conversion"]
            ) ** row["exponent"] + row["apply_post_shift"]

    return value
