# units

Small, dependency-free unit parsing and conversion for Python 3.8+.

## Usage

```python
from units import Unit, conversion_factor, convert_unit_value

metres = Unit("m^1")
kilometres = Unit("km^1")

assert conversion_factor("m^1", "km^1") == 0.001
assert convert_unit_value(1234.0, metres, kilometres) == 1.234
```

`conversion_factor` is for linear units and caches string inputs. Offset units
such as Celsius and Fahrenheit must use `convert_unit_value`, which applies
their shift terms. `units.lite` re-exports the small conversion API for callers
that want an explicit lightweight entry point.

## Compatibility

The original implementation used pandas DataFrames and DuckDB internally.
Those dependencies are gone. The public functions and the DataFrame-style
access patterns used by existing callers are preserved through lightweight
`RecordTable`, `Column`, and `Record` types:

```python
unit.sub_units.empty
unit.sub_units.iloc[0].unit_name
unit.sub_units["unit_name"].iloc[0]
unit.sub_units.sort_values(["exponent", "symbol"], ascending=False)

plan = get_conversion_plan(source, target)
plan.empty
plan.unit_type.unique()
plan["apply_prefix"].product()
for index, row in plan.iterrows():
    row["apply_conversion"]
```

`RecordTable` is a normal list of dict-like records, so it can also be consumed
directly without any compatibility helpers.

## Development

```bash
python -m unittest discover -s tests
```

The test suite uses only the standard library.