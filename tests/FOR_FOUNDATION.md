# For-loop foundation acceptance

Current syntax and semantics are specified in [the language specification](../docs/language-specification.md). Permanent
tests live in [test_for.py](test_for.py). Its native test compiles
[for_foundation.my](programs/for_foundation.my) through the CLI, assembles and
links without a standard library, then executes with result 42.

| Capability | Coverage |
| --- | --- |
| Keyword boundaries and dedicated AST/location | Lexer/AST tests |
| Every combination of omitted clauses | Optional-clause parameterization |
| Initialized variable, const, constexpr, aggregate, pointer headers | Valid-header tests; native program |
| Boolean conditions and unconditional loops | Outcome tests; native program |
| Condition checked before body; initializer once | Native side-effect trace and false-condition loop |
| Continue runs update; break/return skip it | Assembly target test; native counters |
| Nearest loop across nested while/for and blocks | Native nested-loop cases |
| Initializer scope and body shadowing | Scope tests; native outer/header/body names |
| Body names unavailable to headers; no post-loop leakage | Invalid-scope tests |
| Once-only initialization with outer-name lookup | Native shadowed initializer |
| Constexpr visibility and cached array sizes | Header tests; native nested constexpr/array scopes |
| Calls in initializer, condition, update, and body | Frame tests; native traced calls |
| Aggregate header temporaries and value copies | Native array/struct initializers and updates |
| Pointer, volatile, atomic, and fence actions | Valid-header tests; native memory-operation cases |
| Stack-passed arguments and call alignment | Native eight-argument update call |
| Infinite-loop/return/fallthrough outcomes | Valid and invalid return-path tests |
| Unreachable clauses/bodies still checked | Invalid-header tests |
| Truncated delimiters/declarations/calls/bodies | Hostile parser tests |
| No implicit numeric conditions, comma operator, or ++ | Invalid semantic/parser cases |
| No optional body braces or header control-flow statements | Unsupported-syntax tests |

This milestone does not add foreach iteration, ranges, break values, labeled
loop control, new operators, or a runtime iterator protocol.
