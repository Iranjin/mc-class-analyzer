# MC Class Analyzer

A Python tool that parses a JSON symbol file (demangled C++ symbols) and generates C++ class stub implementations with function trampolines for reverse engineering purposes.

## Features

- Parses demangled C++ symbol files in JSON format
- Generates class definitions with method stubs that call functions by address
- Supports constructors, destructors, static methods, and template specializations
- Handles inner/nested classes automatically
- Detects and comments out duplicate method definitions
- Infers return types for common method naming patterns (`isX`, `hasX`, `getXCount`, `getInstance`, operators, etc.)
- Supports multiple code styles

## Requirements

- Python 3.10+
- [`orjson`](https://github.com/ijl/orjson) *(optional, for faster JSON parsing)*

## Installation

```bash
pip install orjson  # optional but recommended
```

## Usage

```bash
python main.py \
  --symbol-file symbols.json \
  --class-name MyClassName \
  [--commentout-duplicated-method] \
  [--inline] \
  [--class-size SIZE] \
  [--default-return-type TYPE] \
  [--code-style STYLE]
```

### Arguments

| Argument | Type | Default | Description |
|---|---|---|---|
| `--symbol-file` | `str` | *(required)* | Path to the `symbols.json` input file |
| `--class-name` | `str` | *(required)* | The class name to generate stubs for |
| `--commentout-duplicated-method` | flag | `False` | Comment out duplicate method definitions |
| `--inline` | flag | `False` | Add the `inline` keyword to generated methods |
| `--class-size` | `int` | `0` | Total size of the class in bytes (used to emit padding fields and `MC_CHECK_SIZE`) |
| `--default-return-type` | `str` | *(style-dependent)* | Default return type for methods without an inferred type |
| `--code-style` | `str` | `basic` | Output code style (see below) |

### Code Styles

| Value | Description |
|---|---|
| `basic` | Classic C-style function pointer cast: `((ReturnType(*)(Args...))0xADDRESS)(...)` |
| `new` | Same cast style as `basic`, but uses a newline before `{` |
| `codelib` | Uses a `code::Func<>` template helper: `code::Func<ReturnType, 0xADDRESS, Class, Args...>()(...)` |

### Default Return Types

Available values for `--default-return-type`:

`unsigned int`, `void`, `bool`, `int`, `uint32_t`, `void*`

If not specified, the default is:
- `unsigned int` for `basic` / `new` styles
- `uint32_t` for `codelib` style

## Input Format

`symbols.json` must be a JSON array of objects with at least the following fields:

```json
[
  {
    "address": 134512640,
    "symbol": "_ZN7MyClass6methodEv",
    "demangled_symbol": "MyClass::method()"
  }
]
```

Symbols prefixed with `__ghs_thunk__` are automatically ignored.

## Output

The tool outputs a C++ class definition to stdout. Example:

```cpp
class MyClass {
public:
    unsigned int method() {
        return ((unsigned int(*)(MyClass*))0x080500C0)(this);
    }
};
```

When `--class-size` is provided, padding fields and a size assertion macro are emitted:

```cpp
class MyClass {
public:
    unsigned int field_0x0;
    unsigned int field_0x4;

    unsigned int method() { ... }
};
MC_CHECK_SIZE(MyClass, 0x8);
```

## Programmatic Usage

You can also import and call `parse()` directly:

```python
from main import parse, CodeStyle, ReturnType

result = parse(
    symbols_json="symbols.json",
    specified_class_name="MyClass",
    commentout_duplicated_method=True,
    inline=True,
    default_return_type=ReturnType.void,
    class_size=0x40,
    code_style=CodeStyle.New
)
print(result)
```

## Notes

- Return types are automatically inferred for methods matching common patterns:
  - `is*`, `has*`, `can*`, `should*`, `contains*`, `*Exists`, `may*` → `bool`
  - `get*Count` → `int`
  - `getInstance` → `ClassName*`
  - Arithmetic/assignment operators → `ClassName&`
  - Comparison/logical operators → `bool`
  - `operator new` / `operator new[]` → `void*`
  - `operator delete` / `operator delete[]` → `void`
- Some STL types are automatically replaced with project-specific equivalents (e.g., `std::basic_string<char, ...>` → `mstd::string`).
- Template class members are detected and emitted as explicit template specializations.

## License

This project does not include a license file. Please contact the author for usage terms.
