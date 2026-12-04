import math
from pathlib import Path
import pickle
import subprocess
import sys
import unittest
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from units import (
    Unit,
    add_subtract,
    conversion_factor,
    convert_unit_value,
    divide,
    exponent,
    get_conversion_plan,
    multiply,
    round_to_n_sf,
)
from units.lite import conversion_factor as lite_conversion_factor


class UnitTests(unittest.TestCase):
    def test_metre_kilometre_factor(self):
        self.assertAlmostEqual(conversion_factor("m^1", "km^1"), 0.001)
        self.assertAlmostEqual(conversion_factor("km^1", "m^1"), 1000.0)
        self.assertAlmostEqual(lite_conversion_factor("m^1", "km^1"), 0.001)

    def test_conversion_round_trip(self):
        metres = Unit("m^1")
        kilometres = Unit("km^1")
        value = convert_unit_value(1234.0, metres, kilometres)
        self.assertAlmostEqual(value, 1.234)
        self.assertAlmostEqual(
            convert_unit_value(value, kilometres, metres), 1234.0
        )

    def test_prefixed_subunit_metadata(self):
        row = Unit("km^1").sub_units.iloc[0]
        self.assertEqual(row.unit_name, "kilometre")
        self.assertEqual(row.non_prefixed_name, "metre")
        self.assertEqual(row.non_prefixed_symbol, "m")
        self.assertEqual(row.unit_type, "distance")
        self.assertEqual(row.prefix_symbol, "k")
        self.assertEqual(row.prefix_exponent, 3)

    def test_compound_and_duplicate_symbols(self):
        self.assertEqual(Unit("m^1s^-1").name, "m^1s^-1")
        duplicate = Unit("m^1m^1")
        self.assertEqual(len(duplicate.sub_units), 1)
        self.assertEqual(duplicate.sub_units.iloc[0].exponent, 2.0)
        self.assertEqual(Unit("m^1s^1m^-1").name, "s^1")

    def test_unknown_symbol_is_preserved(self):
        unit = Unit("bogus^1")
        self.assertEqual(unit.name, "bogus^1")
        self.assertIsNone(unit.sub_units.iloc[0].unit_type)
        self.assertTrue(unit.sub_units.equals(Unit("bogus^1").sub_units))
        self.assertEqual(
            add_subtract(Unit("bogus^1"), Unit("bogus^1")).name, "bogus^1"
        )

    def test_fractional_exponent_name(self):
        # The old non-greedy regex parsed only "m^1" here.
        self.assertEqual(Unit("m^1.5").name, "m^1.5")
        self.assertEqual(Unit("m^1.5").reciprocal().name, "m^-1.5")

    def test_temperature_uses_shift_terms(self):
        celsius = Unit("°C^1")
        kelvin = Unit("K^1")
        self.assertAlmostEqual(convert_unit_value(1.0, celsius, kelvin), 274.15)
        self.assertAlmostEqual(convert_unit_value(1.0, kelvin, celsius), -272.15)
        with self.assertRaises(ValueError):
            conversion_factor("°C^1", "K^1")

    def test_ft_and_kt_warnings(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            Unit("ft^1")
            Unit("kt^1")
        self.assertEqual(len(caught), 2)

    def test_unit_equality(self):
        self.assertEqual(Unit("m^1"), Unit("m^1"))
        self.assertNotEqual(Unit("m^1"), Unit("km^1"))
        self.assertEqual(Unit(), Unit())

    def test_pickle_round_trip(self):
        restored = pickle.loads(pickle.dumps(Unit("km^1")))
        self.assertEqual(restored, Unit("km^1"))
        self.assertEqual(restored.sub_units.iloc[0].unit_name, "kilometre")

    def test_unit_arithmetic_helpers(self):
        self.assertEqual(add_subtract(Unit("m^1"), Unit("m^1")).name, "m^1")
        with self.assertRaises(AttributeError):
            add_subtract(Unit("m^1"), Unit("s^1"))
        self.assertEqual(multiply(Unit("m^1"), Unit("s^-1")).name, "m^1s^-1")
        self.assertEqual(divide(Unit("m^1"), Unit("s^1")).name, "m^1s^-1")
        self.assertEqual(exponent(Unit("m^1"), 2).name, "m^2")

    def test_round_to_n_sf(self):
        self.assertEqual(round_to_n_sf(1234.5, 3), 1230.0)


class CompatibilityTests(unittest.TestCase):
    def test_record_table_access_patterns(self):
        unit = Unit("km^1")
        self.assertFalse(unit.sub_units.empty)
        self.assertEqual(unit.sub_units.iloc[0]["unit_name"], "kilometre")
        self.assertEqual(unit.sub_units.iloc[0].unit_name, "kilometre")
        self.assertEqual(unit.sub_units["unit_name"].iloc[0], "kilometre")
        self.assertEqual(unit.sub_units.symbol.unique(), ["km"])

        rows = list(unit.sub_units.iterrows())
        self.assertEqual(rows[0][0], 0)
        self.assertEqual(rows[0][1]["symbol"], "km")

        sorted_rows = unit.sub_units.sort_values(
            ["exponent", "symbol"], ascending=False
        )
        self.assertTrue(sorted_rows.equals(unit.sub_units))

    def test_conversion_plan_access_patterns(self):
        plan = get_conversion_plan(Unit("m^1"), Unit("km^1"))
        self.assertFalse(plan.empty)
        self.assertEqual(plan.unit_type.unique(), ["distance"])
        self.assertAlmostEqual(plan["apply_prefix"].product(), 0.001)
        self.assertAlmostEqual(plan["apply_conversion"].product(), 1.0)
        self.assertEqual(plan.iloc[0].direction, -1)
        self.assertEqual(plan.iloc[1]["target_unit"], "km^1")

    def test_import_does_not_load_pandas_or_duckdb(self):
        src = Path(__file__).resolve().parents[1] / "src"
        code = (
            "import sys; "
            f"sys.path.insert(0, {str(src)!r}); "
            "import units; "
            "assert 'pandas' not in sys.modules; "
            "assert 'duckdb' not in sys.modules"
        )
        subprocess.run([sys.executable, "-S", "-c", code], check=True)


if __name__ == "__main__":
    unittest.main()
