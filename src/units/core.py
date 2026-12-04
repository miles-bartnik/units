"""Small, dependency-free unit parsing and conversion.

The public API intentionally mirrors the original pandas/DuckDB
implementation.  ``Unit.sub_units`` and ``get_conversion_plan()`` return
lightweight record tables supporting the access patterns used by callers:

    table.empty
    table.iloc[0]
    table.iterrows()
    table.sort_values(["exponent", "symbol"], ascending=False)
    table["unit_name"].iloc[0]
    table.unit_type.unique()
    table["apply_prefix"].product()

No pandas, DuckDB, or other third-party package is imported.
"""

from dataclasses import dataclass
from functools import lru_cache
import math
import re
import types
import warnings

from . import supported


# Kept as a public module attribute for compatibility with the original
# implementation.  The characters are also part of the unit-symbol regex.
currencies = list(
    "$¢£¤¥֏৲৳৻૱௹฿៛₠₡₢₣₤₥₦₧₨₩₪₫€₭₮₯₰₱₲₳₴₵₶₷₸₺₻₼₽₾₿﹩＄￠￡￥￦"
)

_UNIT_RE = re.compile(
    rf"(?P<symbol>[′°A-Za-z{re.escape(''.join(currencies))}]+?)"
    rf"\^(?P<exponent>-?(?:\d+(?:\.\d*)?|\.\d+))"
)

# name, symbol, base-10 exponent.  Order matches the original implementation.
_SI_PREFIXES = [
    ("queta", "Q", 30),
    ("ronna", "R", 27),
    ("yotta", "Y", 24),
    ("zetta", "Z", 21),
    ("exa", "E", 18),
    ("peta", "P", 15),
    ("tera", "T", 12),
    ("giga", "G", 9),
    ("mega", "M", 6),
    ("kilo", "k", 3),
    ("hecta", "h", 2),
    ("deca", "da", 1),
    ("", "", 0),
    ("quecto", "q", -30),
    ("ronto", "r", -27),
    ("yocto", "y", -24),
    ("zepto", "z", -21),
    ("atto", "a", -18),
    ("femto", "f", -15),
    ("pico", "p", -12),
    ("nano", "n", -9),
    ("micro", "μ", -6),
    ("milli", "m", -3),
    ("centi", "c", -2),
    ("deci", "d", -1),
]


class Record(dict):
    """A dict whose keys are also readable as attributes."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


def _values_equal(left, right):
    """Value equality with pandas' same-position NaN semantics."""
    try:
        if math.isnan(left) and math.isnan(right):
            return True
    except TypeError:
        pass
    return left == right


class _ILoc:
    __slots__ = ("_values",)

    def __init__(self, values):
        self._values = values

    def __getitem__(self, index):
        return self._values[index]


class Column:
    """The small part of a pandas Series used by the original API."""

    __slots__ = ("_values",)

    def __init__(self, values):
        self._values = list(values)

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return Column(self._values[index])
        return self._values[index]

    @property
    def iloc(self):
        return _ILoc(self._values)

    def product(self):
        # pandas' default product() skips NaN/None.  Keeping that behaviour
        # matters for conversion plans containing an unknown unit.
        result = 1.0
        for value in self._values:
            if value is None:
                continue
            try:
                if math.isnan(value):
                    continue
            except TypeError:
                pass
            result *= value
        return result

    def unique(self):
        result = []
        for value in self._values:
            if value not in result:
                result.append(value)
        return result

    def equals(self, other):
        return all(
            _values_equal(left, right)
            for left, right in zip(self, other)
        ) and len(self) == len(other)

    def tolist(self):
        return list(self._values)

    def __repr__(self):
        return repr(self._values)


class RecordTable(list):
    """A tiny, list-backed stand-in for the DataFrame operations we used."""

    def __init__(self, rows=()):
        super().__init__(
            row if isinstance(row, Record) else Record(row) for row in rows
        )

    @property
    def empty(self):
        return len(self) == 0

    @property
    def iloc(self):
        return _ILoc(self)

    def iterrows(self):
        yield from enumerate(self)

    def sort_values(self, by, ascending=True):
        keys = [by] if isinstance(by, str) else list(by)
        return RecordTable(
            sorted(
                self,
                key=lambda row: tuple(row.get(key) for key in keys),
                reverse=not ascending,
            )
        )

    def __getitem__(self, key):
        if isinstance(key, str):
            return Column(row.get(key) for row in self)
        if isinstance(key, list):
            return RecordTable(
                {column: row.get(column) for column in key} for row in self
            )
        if isinstance(key, slice):
            return RecordTable(super().__getitem__(key))
        return super().__getitem__(key)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return Column(row.get(name) for row in self)

    def equals(self, other):
        if not isinstance(other, RecordTable) or len(self) != len(other):
            return False
        for left, right in zip(self, other):
            if left.keys() != right.keys():
                return False
            if not all(_values_equal(left[key], right[key]) for key in left):
                return False
        return True


@dataclass(frozen=True)
class _UnitDefinition:
    unit_type: str
    name: str
    symbol: str
    root_unit: str
    conversion_factor: float
    prefix_name: str
    prefix_symbol: str
    prefix_exponent: int
    is_si: bool

    @property
    def prefixed_name(self):
        return f"{self.prefix_name}{self.name}"

    @property
    def prefixed_symbol(self):
        return f"{self.prefix_symbol}{self.symbol}"


def _is_si_prefixable(conversion_factor):
    """The original registry's power-of-ten test, without DuckDB."""
    try:
        factor = float(conversion_factor)
    except (TypeError, ValueError):
        return False
    if factor <= 0:
        return False
    log_value = math.log10(factor)
    fractional = log_value - math.floor(log_value)
    return -1e-10 <= fractional <= 1e-10


def _build_unit_registry():
    supported_units = []
    for unit_type, module in vars(supported).items():
        if not isinstance(module, types.ModuleType):
            continue
        for unit in getattr(module, "units", []):
            supported_units.append((unit_type, unit))

    si_units = []
    non_si_units = []
    for unit_type, unit in supported_units:
        target = (
            si_units
            if unit_type != "currency"
            and _is_si_prefixable(unit["conversion_factor"])
            else non_si_units
        )
        target.append((unit_type, unit))

    registry = {}
    for unit_type, unit in si_units:
        for prefix_name, prefix_symbol, prefix_exponent in _SI_PREFIXES:
            definition = _UnitDefinition(
                unit_type=unit_type,
                name=unit["name"],
                symbol=unit["symbol"],
                root_unit=unit["root_unit"],
                conversion_factor=unit["conversion_factor"],
                prefix_name=prefix_name,
                prefix_symbol=prefix_symbol,
                prefix_exponent=prefix_exponent,
                is_si=True,
            )
            registry.setdefault(definition.prefixed_symbol, definition)

    for unit_type, unit in non_si_units:
        definition = _UnitDefinition(
            unit_type=unit_type,
            name=unit["name"],
            symbol=unit["symbol"],
            root_unit=unit["root_unit"],
            conversion_factor=unit["conversion_factor"],
            prefix_name="",
            prefix_symbol="",
            prefix_exponent=0,
            is_si=False,
        )
        registry.setdefault(definition.prefixed_symbol, definition)

    return registry


_UNIT_REGISTRY = _build_unit_registry()


def _format_exponent(value):
    value = float(value)
    return str(int(value)) if value.is_integer() else str(value)


def _sql_unit_expression(symbol, exponent):
    # DuckDB rendered an exponent of exactly 1 as "1" and other FLOAT values
    # with their decimal suffix (2 -> "2.0").  Keep that representation so
    # conversion-plan rows remain compatible with existing callers.
    rendered = "1" if exponent == 1 else str(float(exponent))
    return f"{symbol or ''}^{rendered}"


def _nan():
    return float("nan")


class Unit:
    def __init__(
        self,
        unit: str = "",
        date_vector=None,
        macro_group: str = "",
    ):
        self.sub_units = RecordTable()
        self.date_vector = date_vector
        self.macro_group = macro_group

        if unit and isinstance(unit, str) and unit.lower() != "nan":
            grouped = {}
            for order, match in enumerate(_UNIT_RE.finditer(unit), start=1):
                symbol = match.group("symbol")
                exponent = float(match.group("exponent"))
                definition = _UNIT_REGISTRY.get(symbol)

                if symbol in grouped:
                    row = grouped[symbol]
                    row["order"] = max(row["order"], order)
                    row["exponent"] += exponent
                    if definition is None:
                        row["conversion_factor"] = _nan()
                        row["prefix_exponent"] = _nan()
                    else:
                        row["conversion_factor"] *= definition.conversion_factor
                        row["prefix_exponent"] += definition.prefix_exponent
                    continue

                if definition is None:
                    grouped[symbol] = Record(
                        order=order,
                        unit_name=None,
                        symbol=symbol,
                        non_prefixed_name=None,
                        non_prefixed_symbol=None,
                        unit_type=None,
                        root_unit=None,
                        conversion_factor=_nan(),
                        exponent=exponent,
                        prefix_exponent=_nan(),
                        prefix_symbol=None,
                    )
                else:
                    grouped[symbol] = Record(
                        order=order,
                        unit_name=definition.prefixed_name,
                        symbol=symbol,
                        non_prefixed_name=definition.name,
                        non_prefixed_symbol=definition.symbol,
                        unit_type=definition.unit_type,
                        root_unit=definition.root_unit,
                        conversion_factor=definition.conversion_factor,
                        exponent=exponent,
                        prefix_exponent=definition.prefix_exponent,
                        prefix_symbol=definition.prefix_symbol,
                    )

            # The old SQL grouped duplicate symbols, discarded zero exponents,
            # ordered by the greatest source position, then numbered from 1.
            rows = [row for row in grouped.values() if row["exponent"] != 0]
            rows.sort(key=lambda row: row["order"])
            for order, row in enumerate(rows, start=1):
                row["order"] = order
            self.sub_units = RecordTable(rows)

            symbols = self.sub_units.symbol.unique()
            if "ft" in symbols:
                warnings.warn(
                    "WARNING: 'ft' defaults to femtoton. If imperial foot "
                    "is required, it must be specified as 'foot'"
                )
            if "kt" in symbols:
                warnings.warn(
                    "WARNING: 'kt' defaults to kiloton. If imperial knot "
                    "is required, it must be specified as 'knot' or 'kn'"
                )

        if self.sub_units:
            ordered = sorted(
                self.sub_units,
                key=lambda row: (row["exponent"], row["symbol"]),
                reverse=True,
            )
            self.name = "".join(
                f"{row['symbol']}^{_format_exponent(row['exponent'])}"
                for row in ordered
            )
            # The original implementation exposed the same formatted value
            # under both names.
            self.root_unit_name = self.name
        else:
            self.name = ""
            self.root_unit_name = ""

        self._node_data = {
            "label": self.name,
            "type": type(self),
            "base": type(self).__bases__[0],
            "macro_group": self.macro_group,
        }

    def reciprocal(self):
        if not self.sub_units:
            return Unit()
        return Unit(
            "".join(
                f"{row['symbol']}^{_format_exponent(-row['exponent'])}"
                for row in self.sub_units
            )
        )

    def _inbound_edge_data(self):
        return {}

    def _outbound_edge_data(self):
        return {}

    def __eq__(self, other):
        if not isinstance(other, Unit):
            return False
        left = sorted(
            (row["exponent"], row["symbol"]) for row in self.sub_units
        )
        right = sorted(
            (row["exponent"], row["symbol"]) for row in other.sub_units
        )
        return left == right

    def __repr__(self):
        return self.name


def _build_shift_factors():
    shifts = {
        ("°C^1", "K^1"): (273.15, 1.0, 0.0),
        ("°F^1", "K^1"): (459.67, 5 / 9, 0.0),
        ("°R^1", "K^1"): (0.0, 5 / 9, 0.0),
    }
    for target, (pre_shift, conversion, post_shift) in list(shifts.items()):
        source_unit, target_unit = target
        shifts[(target_unit, source_unit)] = (
            -post_shift,
            conversion ** -1,
            -pre_shift,
        )
    return shifts


_SHIFT_FACTORS = _build_shift_factors()


def get_conversion_plan(source_unit, target_unit):
    """Return the ordered conversion steps from ``source_unit`` to target.

    Each step is a record with the same fields as the original DataFrame:
    source_unit, target_unit, unit_type, direction, apply_prefix,
    apply_conversion, apply_pre_shift, apply_post_shift.
    """
    if source_unit.sub_units.empty:
        return RecordTable()

    plan = RecordTable()
    for direction, unit in ((-1, source_unit), (1, target_unit)):
        for row in unit.sub_units:
            unit_expression = _sql_unit_expression(
                row["non_prefixed_symbol"], row["exponent"]
            )
            if direction == 1:
                source = row["root_unit"]
                target = unit_expression
            else:
                source = unit_expression
                target = row["root_unit"]

            # Shift rows are keyed by the unprefixed unit expression, exactly
            # as the original SQL joined them before adding prefix symbols to
            # the displayed source/target columns.
            shift = _SHIFT_FACTORS.get((source, target))

            if direction == -1:
                source = f"{row['prefix_symbol'] or ''}{source}"
            else:
                target = f"{row['prefix_symbol'] or ''}{target}"

            try:
                apply_prefix = 10.0 ** (-direction * row["prefix_exponent"])
            except (TypeError, ValueError):
                apply_prefix = _nan()
            try:
                apply_conversion = row["conversion_factor"] ** direction
            except (TypeError, ValueError):
                apply_conversion = _nan()

            if shift is None:
                pre_shift = 0.0
                post_shift = 0.0
            else:
                pre_shift, apply_conversion, post_shift = shift

            plan.append(
                Record(
                    source_unit=source,
                    target_unit=target,
                    unit_type=row["unit_type"],
                    direction=direction,
                    apply_prefix=apply_prefix,
                    apply_conversion=apply_conversion,
                    apply_pre_shift=pre_shift,
                    apply_post_shift=post_shift,
                )
            )
    return plan


@lru_cache(maxsize=1024)
def _cached_conversion_factor(source_unit, target_unit):
    plan = get_conversion_plan(Unit(source_unit), Unit(target_unit))
    if any(
        row["apply_pre_shift"] or row["apply_post_shift"] for row in plan
    ):
        raise ValueError(
            "Offset units do not have a single conversion factor; "
            "use convert_unit_value() instead"
        )
    return plan["apply_prefix"].product() * plan["apply_conversion"].product()


def conversion_factor(source_unit, target_unit):
    """Return the multiplicative factor between two linear units.

    String inputs are cached.  For offset units such as Celsius and
    Fahrenheit, use ``convert_unit_value`` because no single factor exists.
    """
    if isinstance(source_unit, str) and isinstance(target_unit, str):
        return _cached_conversion_factor(source_unit, target_unit)
    plan = get_conversion_plan(source_unit, target_unit)
    if any(
        row["apply_pre_shift"] or row["apply_post_shift"] for row in plan
    ):
        raise ValueError(
            "Offset units do not have a single conversion factor; "
            "use convert_unit_value() instead"
        )
    return plan["apply_prefix"].product() * plan["apply_conversion"].product()


def round_to_n_sf(value, n: int):
    return float("{:g}".format(float("{:.{p}g}".format(value, p=n))))


def convert_unit_value(value, source_unit, target_unit, precision=None):
    conversion_plan = get_conversion_plan(source_unit, target_unit)

    unit_types = conversion_plan.unit_type.unique()
    if len(unit_types) == 1 and unit_types[0] == "temperature":
        for _index, row in conversion_plan.iterrows():
            value = (
                value * row["apply_prefix"] + row["apply_pre_shift"]
            ) * row["apply_conversion"] + row["apply_post_shift"]
    else:
        value = (
            value
            * conversion_plan["apply_prefix"].product()
            * conversion_plan["apply_conversion"].product()
        )

    if precision:
        if precision[-2:] == "dp":
            value = round(value, int(precision[:-2]))
        elif precision[-2:] == "sf":
            value = round_to_n_sf(value, int(precision[:-2]))

    return value


def add_subtract(left, right):
    if left.sub_units.empty and right.sub_units.empty:
        return Unit()
    if left.sub_units.empty:
        raise AttributeError(
            rf"Units are not the same: left: {left.name}, right: {right.name}"
        )
    if right.sub_units.empty:
        raise AttributeError(
            rf"Units are not the same: left: {left.name}, right: {right.name}"
        )

    left_key = left.sub_units[["exponent", "symbol"]].sort_values(
        ["exponent", "symbol"]
    )
    right_key = right.sub_units[["exponent", "symbol"]].sort_values(
        ["exponent", "symbol"]
    )
    if left_key.equals(right_key):
        return left
    raise AttributeError(
        rf"Units are not the same: left: {left.name}, right: {right.name}"
    )


def multiply(left, right):
    return Unit(left.name + right.name)


def divide(left, right):
    return Unit(left.name + right.reciprocal().name)


def exponent(unit, exponent):
    return Unit(
        "".join(
            f"{row['symbol']}^{row['exponent'] * exponent}"
            for row in unit.sub_units
        )
    )