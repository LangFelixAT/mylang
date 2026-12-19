"""Validate meaning that cannot be checked by the parser alone."""

from dataclasses import dataclass, field
from enum import Enum, auto

from compiler.types import (
    ConstType,
    unqualified,
    qualified,
    can_initialize,
    BOOL,
    BUILTIN_TYPES,
    I64,
    U8,
    U32,
    U64,
    ArrayType,
    BoolType,
    EnumType,
    IntegerType,
    PointerType,
    FunctionType,
    StructField,
    StructLayout,
    StructType,
    SliceType,
    Type,
    format_type,
    resolve_type_syntax,
)
from compiler.constants import (
    ConstantValue,
    ScalarConstant,
    ConstantEvaluationError,
    evaluate_constant,
)

from compiler.ast import (
    ForStatement,
    CharacterLiteral,
    StringLiteral,
    ConstTypeSyntax,
    ConstantDeclaration,
    AtomicCompareExchangeExpression,
    AtomicExchangeExpression,
    AtomicFetchExpression,
    AtomicFetchOperator,
    AtomicLoadExpression,
    AtomicStoreStatement,
    ArrayLiteralExpression,
    AssignmentStatement,
    BinaryExpression,
    BinaryOperator,
    Block,
    BlockStatement,
    BooleanLiteral,
    BreakStatement,
    CallExpression,
    FunctionReference,
    ContinueStatement,
    ConversionExpression,
    ConversionOperator,
    Expression,
    ExpressionStatement,
    ExternalFunctionDeclaration,
    ExternalGlobalDeclaration,
    FieldAccessExpression,
    FenceStatement,
    Function,
    GlobalVariableDeclaration,
    IfStatement,
    IndexExpression,
    IntegerLiteral,
    LayoutOperator,
    LayoutQueryExpression,
    LengthExpression,
    ViewExpression,
    MemoryOrder,
    NameExpression,
    Program,
    ReturnStatement,
    SourceLocation,
    NamedTypeSyntax,
    ArrayTypeSyntax,
    StructDefinition,
    AliasDeclaration,
    SwitchBinding,
    StructLiteralExpression,
    TypeSyntax,
    UnaryExpression,
    UnaryOperator,
    VariableDeclaration,
    VolatileLoadExpression,
    VolatileStoreStatement,
    WhileStatement,
)


Scope = dict[str, Type | ScalarConstant]


class SemanticError(ValueError):
    """Raised when a syntactically valid program has invalid meaning."""


@dataclass(frozen=True, slots=True)
class _FunctionSignature:
    declaration: Function | ExternalFunctionDeclaration
    return_type: Type
    parameter_types: tuple[Type, ...]


@dataclass(frozen=True, slots=True)
class Analysis:
    """Resolved type and layout information produced by semantic analysis."""

    _functions: dict[str, _FunctionSignature]
    _expression_types: dict[int, Type]
    _struct_types: dict[str, StructType]
    _struct_layouts: dict[str, StructLayout]
    _globals: dict[str, Type]
    _global_constants: dict[str, ConstantValue]
    _global_references: set[int]
    _constant_declarations: dict[str, ConstantDeclaration] = field(default_factory=dict)
    _named_constants: dict[str, ScalarConstant] = field(default_factory=dict)
    _constant_references: dict[int, ScalarConstant] = field(default_factory=dict)
    _resolving_constants: set[str] = field(default_factory=set)
    _struct_definitions: dict[str, StructDefinition] = field(default_factory=dict)
    _resolving_layouts: set[str] = field(default_factory=set)
    _enums: dict[str, EnumType] = field(default_factory=dict)
    _aliases: dict[str, AliasDeclaration] = field(default_factory=dict)
    _resolving_aliases: set[str] = field(default_factory=set)
    _resolved_types: dict[int, Type] = field(default_factory=dict)
    _literal_symbols: dict[bytes, str] = field(default_factory=dict)

    # Queries in type expressions can refer to later declarations. Resolve
    # their types lazily, without inspecting function bodies or reading data.
    _global_declarations: dict[
        str, GlobalVariableDeclaration | ExternalGlobalDeclaration
    ] = field(default_factory=dict)
    _function_declarations: dict[
        str, Function | ExternalFunctionDeclaration
    ] = field(default_factory=dict)
    _resolving_signatures: set[str] = field(default_factory=set)

    def global_type(self, name: str) -> Type | None:
        declaration = self._global_declarations.get(name)
        if declaration is None:
            return None
        if name in self._globals:
            return self._globals[name]
        if name in self._resolving_signatures:
            loc = declaration.location
            raise SemanticError(
                f"{loc.line}:{loc.column}: cyclic global type dependency for {name!r}"
            )
        self._resolving_signatures.add(name)
        try:
            return self.resolve(
                declaration.type_syntax,
                initializer=(
                    declaration.initializer
                    if isinstance(declaration, GlobalVariableDeclaration) else None
                ),
            )
        finally:
            self._resolving_signatures.remove(name)

    def signature(self, name: str) -> _FunctionSignature | None:
        function = self._function_declarations.get(name)
        if function is None:
            return None
        if name in self._functions:
            return self._functions[name]
        if name in self._resolving_signatures:
            loc = function.location
            raise SemanticError(
                f"{loc.line}:{loc.column}: cyclic function signature for {name!r}"
            )
        self._resolving_signatures.add(name)
        try:
            return _FunctionSignature(
                declaration=function,
                return_type=self.resolve(function.return_type_syntax),
                parameter_types=tuple(
                    self.resolve(parameter.type_syntax)
                    for parameter in function.parameters
                ),
            )
        finally:
            self._resolving_signatures.remove(name)

    def literal_symbol(self, expression: StringLiteral) -> str:
        """Intern immutable literal bytes in this translation unit."""

        data = expression.value
        if data not in self._literal_symbols:
            self._literal_symbols[data] = f".Lmylang_string_{len(self._literal_symbols)}"
        return self._literal_symbols[data]

    def literal_storage(self) -> tuple[tuple[str, bytes], ...]:
        """Return pooled static byte images in deterministic discovery order."""

        return tuple((symbol, data) for data, symbol in self._literal_symbols.items())

    def constant_reference(self, expression: NameExpression) -> ScalarConstant | None:
        """Return the compile-time value bound to this exact name occurrence."""

        return self._constant_references.get(id(expression))

    def named_constant(self, name: str) -> ScalarConstant | None:
        """Lazily evaluate top-level names, rejecting dependency cycles."""

        if name in self._named_constants:
            return self._named_constants[name]
        declaration = self._constant_declarations.get(name)
        if declaration is None:
            return None
        if name in self._resolving_constants:
            location = declaration.location
            raise SemanticError(
                f"{location.line}:{location.column}: cyclic constexpr dependency "
                f"involving {name!r}"
            )
        self._resolving_constants.add(name)
        try:
            value = _evaluate_constant_declaration(declaration, [], self)
            self._named_constants[name] = value
            return value
        finally:
            self._resolving_constants.remove(name)

    def type_of(self, expression: Expression) -> Type:
        """Return the concrete type resolved for an expression."""

        return unqualified(self.place_type(expression))

    def place_type(self, expression: Expression) -> Type:
        """Return an expression's type including any outer storage permission."""

        return self._expression_types[id(expression)]

    def is_writable(self, type_: Type) -> bool:
        """Whole-object writes must not overwrite a const subobject."""

        if isinstance(type_, ConstType):
            return False
        if isinstance(type_, ArrayType):
            return self.is_writable(type_.element_type)
        if isinstance(type_, StructType):
            return all(
                self.is_writable(field.type)
                for field in self.layout_of(type_).fields
            )
        return True

    def contains_const(self, type_: Type, visited: frozenset[str] = frozenset()) -> bool:
        """Find nested permissions, including behind pointers, without cycling."""

        if isinstance(type_, ConstType):
            return True
        if isinstance(type_, PointerType):
            return self.contains_const(type_.pointee, visited)
        if isinstance(type_, ArrayType):
            return self.contains_const(type_.element_type, visited)
        if isinstance(type_, StructType) and type_.name not in visited:
            return any(
                self.contains_const(field.type, visited | {type_.name})
                for field in self.layout_of(type_).fields
            )
        return False

    def _ensure_alias(self, name: str) -> Type:
        declaration = self._aliases[name]
        if name in self._resolving_aliases:
            loc = declaration.location
            raise SemanticError(
                f"{loc.line}:{loc.column}: cyclic alias involving {name!r}"
            )
        self._resolving_aliases.add(name)
        try:
            # Always resolve the declaration in file scope, even for first use
            # inside a block with shadowing constants.
            return self.resolve(declaration.target)
        finally:
            self._resolving_aliases.remove(name)

    def resolve(
        self,
        type_syntax: TypeSyntax,
        scopes: list[Scope] | None = None,
        initializer: Expression | None = None,
    ) -> Type:
        """Resolve and cache a type in the lexical scope of its source occurrence."""

        key = id(type_syntax)
        if key not in self._resolved_types:
            location = type_syntax.location or SourceLocation(1, 1)
            outer = type_syntax
            while isinstance(outer, ConstTypeSyntax):
                outer = outer.inner
            if isinstance(outer, ArrayTypeSyntax) and outer.length is None:
                if isinstance(initializer, StringLiteral):
                    length = len(initializer.value)
                elif isinstance(initializer, ArrayLiteralExpression):
                    length = (
                        len(initializer.elements) if initializer.repeat_count is None
                        else _evaluate_count(
                            initializer.repeat_count, scopes or [], self, location,
                        )
                    )
                else:
                    raise SemanticError(
                        f"{location.line}:{location.column}: inferred array length "
                        "requires a string, array literal, or repetition initializer "
                        "in a local or global declaration"
                    )
                element = self.resolve(outer.element_type, scopes)
                result: Type = ArrayType(length, unqualified(element))
                if (
                    isinstance(type_syntax, ConstTypeSyntax)
                    or isinstance(element, ConstType)
                ):
                    result = qualified(result)
                self._resolved_types[key] = result
                return result
            if isinstance(type_syntax, NamedTypeSyntax) and type_syntax.name in self._aliases:
                result = self._ensure_alias(type_syntax.name)
            else:
                try:
                    result = resolve_type_syntax(
                        type_syntax,
                        {**self._struct_types, **self._enums},
                        lambda count: _evaluate_count(count, scopes or [], self, location),
                        lambda child: self.resolve(child, scopes),
                    )
                except TypeError:
                    if not isinstance(type_syntax, NamedTypeSyntax):
                        raise
                    raise SemanticError(
                        f"{location.line}:{location.column}: unknown type {type_syntax.name!r}"
                    ) from None
                if isinstance(result, FunctionType) and isinstance(result.result, ConstType):
                    raise SemanticError(
                        f"{location.line}:{location.column}: function pointer return cannot be const"
                    )
            self._resolved_types[key] = result
        return self._resolved_types[key]

    def function_abi(self, name: str) -> str:
        """Return the calling convention used to call a known function."""

        declaration = self._functions[name].declaration
        if isinstance(declaration, ExternalFunctionDeclaration):
            return declaration.abi
        return "mylang"

    def layout_of(self, type_: StructType) -> StructLayout:
        """Return the natural layout of a nominal structure type."""

        if isinstance(type_, SliceType):
            return StructLayout(
                type_,
                (StructField("data", PointerType(type_.element_type), 0),
                 StructField("length", U64, 8)),
                16, 8,
            )
        name = type_.name
        if name in self._struct_layouts:
            return self._struct_layouts[name]
        definition = self._struct_definitions[name]
        if name in self._resolving_layouts:
            location = definition.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"struct {name!r} contains a recursive value or cyclic layout dependency"
            )
        self._resolving_layouts.add(name)
        try:
            offset = 0
            alignment = 1
            fields = []
            for declaration in definition.fields:
                field_type = self.resolve(declaration.type_syntax)
                field_size = self.size_of(field_type)
                field_alignment = self.alignment_of(field_type)
                offset = _align_up(offset, field_alignment)
                fields.append(StructField(declaration.name, field_type, offset))
                offset += field_size
                alignment = max(alignment, field_alignment)
            layout = StructLayout(
                type_, tuple(fields), _align_up(offset, alignment), alignment,
            )
            self._struct_layouts[name] = layout
            return layout
        finally:
            self._resolving_layouts.remove(name)

    def size_of(self, type_: Type) -> int:
        """Return the storage size of a resolved type in bytes."""

        type_ = unqualified(type_)
        if isinstance(type_, IntegerType):
            return type_.width // 8
        if isinstance(type_, BoolType):
            return 1
        if isinstance(type_, PointerType | FunctionType):
            return 8
        if isinstance(type_, ArrayType):
            return type_.length * self.size_of(type_.element_type)
        if isinstance(type_, StructType):
            return self.layout_of(type_).size
        raise TypeError(f"unsupported type: {type(type_).__name__}")

    def alignment_of(self, type_: Type) -> int:
        """Return the natural alignment of a resolved type in bytes."""

        type_ = unqualified(type_)
        if isinstance(type_, IntegerType):
            return type_.width // 8
        if isinstance(type_, BoolType):
            return 1
        if isinstance(type_, PointerType | FunctionType):
            return 8
        if isinstance(type_, ArrayType):
            return self.alignment_of(type_.element_type)
        if isinstance(type_, StructType):
            return self.layout_of(type_).alignment
        raise TypeError(f"unsupported type: {type(type_).__name__}")

    def field_of(self, type_: StructType, name: str) -> StructField | None:
        """Return a resolved field from a structure."""

        if isinstance(type_, SliceType):
            return None
        return self.layout_of(type_).field(name)

    def global_constant(self, name: str) -> ConstantValue:
        """Return the typed compile-time initializer for a global."""

        return self._global_constants[name]

    def is_global_reference(self, expression: NameExpression) -> bool:
        """Return whether a resolved name expression denotes a global variable."""

        return id(expression) in self._global_references


@dataclass(frozen=True, slots=True)
class _ContextualInteger:
    expression: IntegerLiteral
    error_location: SourceLocation
    negated_expression: UnaryExpression | None = None


class _FlowOutcome(Enum):
    FALLTHROUGH = auto()
    RETURN = auto()
    BREAK = auto()
    CONTINUE = auto()


def _align_up(value: int, alignment: int) -> int:
    return (value + alignment - 1) // alignment * alignment


def _register_struct_types(
    definitions: tuple[StructDefinition, ...],
    analysis: Analysis,
) -> None:
    """Register all names before lazily resolving constant-dependent layouts."""

    for definition in definitions:
        if definition.name in BUILTIN_TYPES or definition.name in analysis._struct_types:
            location = definition.location
            raise SemanticError(
                f"{location.line}:{location.column}: duplicate type {definition.name!r}"
            )
        if not definition.fields:
            location = definition.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"struct {definition.name!r} must declare at least one field"
            )
        analysis._struct_types[definition.name] = StructType(definition.name)
        analysis._struct_definitions[definition.name] = definition
        names: set[str] = set()
        for member in definition.fields:
            if member.name in names:
                location = member.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"duplicate field {member.name!r} "
                    f"in struct {definition.name!r}"
                )
            names.add(member.name)


def analyze(program: Program, *, require_main: bool = True) -> Analysis:
    """Validate names and types in a source unit."""

    globals_: dict[str, Type] = {}
    functions: dict[str, _FunctionSignature] = {}
    analysis = Analysis(
        _functions=functions,
        _expression_types={},
        _struct_types={},
        _struct_layouts={},
        _globals=globals_,
        _global_constants={},
        _global_references=set(),
        _global_declarations={g.name: g for g in program.globals},
        _function_declarations={f.name: f for f in program.functions},
    )
    occupied_names = {item.name for item in (*program.globals, *program.functions)}
    for declaration in program.constants:
        if declaration.name in occupied_names:
            location = declaration.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"duplicate top-level name {declaration.name!r}"
            )
        occupied_names.add(declaration.name)
        analysis._constant_declarations[declaration.name] = declaration
    _register_struct_types(program.structs, analysis)
    for enum in program.enums:
        if enum.name in analysis._enums or enum.name in analysis._struct_types:
            loc = enum.location
            raise SemanticError(f"{loc.line}:{loc.column}: duplicate type {enum.name!r}")
        type_ = EnumType(32, False, enum.name, enum.members)
        analysis._enums[enum.name] = type_
        for value, member in enumerate(enum.members):
            analysis._named_constants[f"{enum.name}::{member}"] = ScalarConstant(type_, value)
    for alias in program.aliases:
        if alias.name in analysis._aliases or alias.name in analysis._struct_types or alias.name in analysis._enums:
            loc = alias.location
            raise SemanticError(f"{loc.line}:{loc.column}: duplicate type {alias.name!r}")
        analysis._aliases[alias.name] = alias
    for name in analysis._aliases:
        analysis._ensure_alias(name)
    for name in analysis._constant_declarations:
        analysis.named_constant(name)
    for type_ in analysis._struct_types.values():
        analysis.layout_of(type_)
    for declaration in program.globals:
        if declaration.name in globals_:
            location = declaration.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"duplicate global variable {declaration.name!r}"
            )
        global_type = analysis.global_type(declaration.name)
        assert global_type is not None
        if not isinstance(
            unqualified(global_type),
            IntegerType | BoolType | PointerType | FunctionType | ArrayType | StructType,
        ):
            location = declaration.location
            raise SemanticError(
                f"{location.line}:{location.column}: globals currently require "
                "an integer, 'bool', pointer, array, or struct type, "
                f"found {format_type(global_type)!r}"
            )
        if (
            isinstance(declaration, ExternalGlobalDeclaration)
            and declaration.abi != "mylang"
        ):
            location = declaration.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unsupported external global ABI {declaration.abi!r}; "
                "only 'mylang' is currently supported"
            )
        if (
            isinstance(declaration, GlobalVariableDeclaration)
            and declaration.export_abi is not None
            and declaration.export_abi != "mylang"
        ):
            location = declaration.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unsupported global export ABI {declaration.export_abi!r}; "
                "only 'mylang' is currently supported"
            )
        globals_[declaration.name] = global_type

    for function in program.functions:
        if function.name == "view":
            loc = function.location
            raise SemanticError(
                f"{loc.line}:{loc.column}: view is reserved for slice construction"
            )
        if function.name in globals_:
            location = function.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"top-level name {function.name!r} is already used by a global variable"
            )
        if function.name in functions:
            location = function.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"duplicate function {function.name!r}"
            )
        if isinstance(function, Function) and function.export_abi is not None:
            if function.export_abi != "mylang":
                location = function.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"unsupported export ABI {function.export_abi!r}; "
                    "only 'mylang' is currently supported"
                )
            if function.name == "main":
                location = function.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    "main is exported implicitly and cannot have an explicit export"
                )
        if isinstance(function, ExternalFunctionDeclaration):
            if function.abi not in {"mylang", "win64"}:
                location = function.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"unsupported external ABI {function.abi!r}; "
                    "expected 'mylang' or 'win64'"
                )
            parameter_names: set[str] = set()
            for parameter in function.parameters:
                if parameter.name in parameter_names:
                    location = parameter.location
                    raise SemanticError(
                        f"{location.line}:{location.column}: "
                        f"duplicate parameter {parameter.name!r}"
                    )
                parameter_names.add(parameter.name)
        signature = analysis.signature(function.name)
        assert signature is not None
        if (
            isinstance(function, ExternalFunctionDeclaration)
            and function.abi == "win64"
        ):
            if isinstance(unqualified(signature.return_type), FunctionType):
                location = function.location
                raise SemanticError(f"{location.line}:{location.column}: win64 callback ABI unsupported")
            if isinstance(signature.return_type, StructType | ArrayType):
                location = function.location
                raise SemanticError(
                    f"{location.line}:{location.column}: external ABI 'win64' "
                    "does not yet support aggregate return type "
                    f"{format_type(signature.return_type)!r}"
                )
            for index, (parameter, parameter_type) in enumerate(
                zip(
                    function.parameters,
                    signature.parameter_types,
                    strict=True,
                ),
                start=1,
            ):
                if isinstance(unqualified(parameter_type), FunctionType):
                    loc = parameter.location
                    raise SemanticError(f"{loc.line}:{loc.column}: win64 callback ABI unsupported")
                if isinstance(unqualified(parameter_type), StructType | ArrayType):
                    location = parameter.location
                    raise SemanticError(
                        f"{location.line}:{location.column}: external ABI 'win64' "
                        f"does not yet support aggregate parameter {index} type "
                        f"{format_type(parameter_type)!r}"
                    )
        if (
            isinstance(function, Function)
            and function.name == "main"
            and function.parameters
        ):
            location = function.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                "main function cannot have parameters"
            )
        if (
            isinstance(function, Function)
            and function.name == "main"
            and signature.return_type != I64
        ):
            location = function.location
            raise SemanticError(
                f"{location.line}:{location.column}: main function must return 'i64'"
            )
        if isinstance(signature.return_type, ConstType):
            location = function.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                "function return type cannot have outer const"
            )
        functions[function.name] = signature

    if require_main and (
        "main" not in functions
        or isinstance(functions["main"].declaration, ExternalFunctionDeclaration)
    ):
        raise SemanticError("program must define a 'main' function")

    for declaration in program.globals:
        if isinstance(declaration, GlobalVariableDeclaration):
            _analyze_global_declaration(declaration, analysis)
    for signature in functions.values():
        if isinstance(signature.declaration, Function):
            _analyze_function(signature, analysis)
    return analysis


def _analyze_global_declaration(
    declaration: GlobalVariableDeclaration,
    analysis: Analysis,
) -> None:
    initializer = declaration.initializer
    declared_type = analysis._globals[declaration.name]
    initializer_type = _analyze_expression(
        initializer,
        [],
        analysis,
        declaration.location,
        expected_type=declared_type,
    )
    if not can_initialize(initializer_type, declared_type):
        location = declaration.location
        raise SemanticError(
            f"{location.line}:{location.column}: cannot initialize global "
            f"{declaration.name!r} of type {format_type(declared_type)!r} "
            f"with {format_type(initializer_type)!r}"
        )
    try:
        constant = evaluate_constant(initializer, analysis)
    except ConstantEvaluationError as error:
        location = getattr(error.expression, "location", None) or declaration.location
        raise SemanticError(
            f"{location.line}:{location.column}: global initializer "
            f"is not a constant expression: {error}"
        ) from None
    analysis._global_constants[declaration.name] = constant


def _analyze_function(
    signature: _FunctionSignature,
    analysis: Analysis,
) -> None:
    function = signature.declaration
    if not isinstance(function, Function):
        raise TypeError("cannot analyze a bodyless external function")
    scopes: list[Scope] = [{}]
    for parameter, parameter_type in zip(
        function.parameters,
        signature.parameter_types,
        strict=True,
    ):
        if parameter.name in scopes[-1]:
            location = parameter.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"duplicate parameter {parameter.name!r}"
            )
        scopes[-1][parameter.name] = parameter_type
    for statement in function.body.statements:
        if isinstance(statement, ConstantDeclaration):
            _analyze_local_constant(statement, scopes, analysis)
            continue
        if isinstance(statement, VariableDeclaration):
            _analyze_variable_declaration(statement, scopes, analysis)
            continue
        if isinstance(statement, AssignmentStatement):
            _analyze_assignment(statement, scopes, analysis)
            continue
        if isinstance(statement, ExpressionStatement):
            _analyze_expression_statement(statement, scopes, analysis)
            continue
        if isinstance(statement, VolatileStoreStatement):
            _analyze_volatile_store(statement, scopes, analysis)
            continue
        if isinstance(statement, AtomicStoreStatement):
            _analyze_atomic_store(statement, scopes, analysis)
            continue
        if isinstance(statement, FenceStatement):
            _analyze_fence(statement)
            continue
        if isinstance(statement, BlockStatement):
            _analyze_control_flow_block(
                statement.body,
                scopes,
                analysis,
                signature.return_type,
                loop_depth=0,
            )
            continue
        if isinstance(statement, BreakStatement | ContinueStatement):
            _analyze_loop_control(statement, loop_depth=0)
            continue
        if isinstance(statement, IfStatement):
            _analyze_if_statement(
                statement,
                scopes,
                analysis,
                signature.return_type,
                loop_depth=0,
            )
            continue
        if isinstance(statement, ForStatement):
            _analyze_for_statement(
                statement, scopes, analysis, signature.return_type, loop_depth=0,
            )
            continue
        if isinstance(statement, WhileStatement):
            _analyze_while_statement(
                statement,
                scopes,
                analysis,
                signature.return_type,
                loop_depth=0,
            )
            continue
        if isinstance(statement, ReturnStatement):
            _analyze_return_statement(
                statement,
                signature.return_type,
                scopes,
                analysis,
            )
            continue
        raise TypeError(f"unsupported statement: {type(statement).__name__}")

    if _FlowOutcome.FALLTHROUGH in _block_outcomes(function.body, analysis):
        location = function.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"function {function.name!r} may exit without "
            f"returning {format_type(signature.return_type)!r}"
        )


def _known_boolean(expression: Expression, analysis: Analysis) -> bool | None:
    """Recognize literal and named Boolean constants without general folding."""

    if isinstance(expression, BooleanLiteral):
        return expression.value
    if isinstance(expression, NameExpression):
        value = analysis.constant_reference(expression)
        if value is not None and value.type == BOOL:
            return bool(value.value)
    return None


def _block_outcomes(block: Block, analysis: Analysis) -> set[_FlowOutcome]:
    outcomes = {_FlowOutcome.FALLTHROUGH}
    for statement in block.statements:
        if _FlowOutcome.FALLTHROUGH not in outcomes:
            break
        outcomes.remove(_FlowOutcome.FALLTHROUGH)
        outcomes.update(_statement_outcomes(statement, analysis))
    return outcomes


def _statement_outcomes(statement: object, analysis: Analysis) -> set[_FlowOutcome]:
    if isinstance(statement, BlockStatement):
        return _block_outcomes(statement.body, analysis)
    if isinstance(statement, ReturnStatement):
        return {_FlowOutcome.RETURN}
    if isinstance(statement, BreakStatement):
        return {_FlowOutcome.BREAK}
    if isinstance(statement, ContinueStatement):
        return {_FlowOutcome.CONTINUE}
    if isinstance(statement, IfStatement):
        known = _known_boolean(statement.condition, analysis)
        if known is not None:
            if known:
                return _block_outcomes(statement.then_body, analysis)
            if statement.else_body is None:
                return {_FlowOutcome.FALLTHROUGH}
            return _block_outcomes(statement.else_body, analysis)
        outcomes = _block_outcomes(statement.then_body, analysis)
        if statement.else_body is None:
            outcomes.add(_FlowOutcome.FALLTHROUGH)
        else:
            outcomes.update(_block_outcomes(statement.else_body, analysis))
        return outcomes
    if isinstance(statement, WhileStatement | ForStatement):
        body_outcomes = _block_outcomes(statement.body, analysis)
        outcomes = set()
        known = (
            True if statement.condition is None
            else _known_boolean(statement.condition, analysis)
        )
        if known is not True:
            outcomes.add(_FlowOutcome.FALLTHROUGH)
        if _FlowOutcome.BREAK in body_outcomes:
            outcomes.add(_FlowOutcome.FALLTHROUGH)
        if _FlowOutcome.RETURN in body_outcomes:
            outcomes.add(_FlowOutcome.RETURN)
        return outcomes
    return {_FlowOutcome.FALLTHROUGH}


def _evaluate_required_constant(
    expression: Expression,
    analysis: Analysis,
    location: SourceLocation,
    purpose: str,
) -> ScalarConstant:
    try:
        value = evaluate_constant(expression, analysis)
    except ConstantEvaluationError as error:
        location = getattr(error.expression, "location", None) or location
        raise SemanticError(
            f"{location.line}:{location.column}: {purpose} "
            f"requires a constant expression: {error}"
        ) from None
    if not isinstance(value, ScalarConstant):
        raise SemanticError(
            f"{location.line}:{location.column}: {purpose} requires "
            "an integer or Boolean value known before linking"
        )
    return value


def _evaluate_count(
    count: int | Expression | None,
    scopes: list[Scope],
    analysis: Analysis,
    location: SourceLocation,
) -> int:
    if count is None:
        raise SemanticError(
            f"{location.line}:{location.column}: inferred array length is only "
            "allowed for the outer array in an initialized local or global declaration"
        )
    if isinstance(count, int):
        return count
    location = getattr(count, "location", None) or location
    type_ = _analyze_expression(count, scopes, analysis, location, expected_type=U64)
    if type_ != U64:
        raise SemanticError(
            f"{location.line}:{location.column}: array count must have type 'u64', "
            f"found {format_type(type_)!r}"
        )
    value = _evaluate_required_constant(count, analysis, location, "array count")
    return int(value.value)


def _evaluate_constant_declaration(
    declaration: ConstantDeclaration,
    scopes: list[Scope],
    analysis: Analysis,
) -> ScalarConstant:
    location = declaration.location
    type_ = analysis.resolve(declaration.type_syntax, scopes)
    if not isinstance(type_, IntegerType | BoolType):
        raise SemanticError(
            f"{location.line}:{location.column}: constexpr requires "
            "an unqualified integer or bool type"
        )
    actual = _analyze_expression(
        declaration.initializer, scopes, analysis, location, expected_type=type_,
    )
    if actual != type_:
        raise SemanticError(
            f"{location.line}:{location.column}: cannot initialize constexpr "
            f"{declaration.name!r} of type {format_type(type_)!r} "
            f"with {format_type(actual)!r}"
        )
    return _evaluate_required_constant(
        declaration.initializer, analysis, location, "constexpr initializer",
    )


def _analyze_local_constant(
    declaration: ConstantDeclaration,
    scopes: list[Scope],
    analysis: Analysis,
) -> None:
    if declaration.name in scopes[-1]:
        location = declaration.location
        raise SemanticError(
            f"{location.line}:{location.column}: duplicate variable {declaration.name!r}"
        )
    value = _evaluate_constant_declaration(declaration, scopes, analysis)
    scopes[-1][declaration.name] = value


def _analyze_variable_declaration(
    statement: VariableDeclaration,
    scopes: list[Scope],
    analysis: Analysis,
) -> None:
    current_scope = scopes[-1]
    if statement.name in current_scope:
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: duplicate variable {statement.name!r}"
        )
    if isinstance(statement, SwitchBinding):
        loc = statement.location
        selector = _analyze_expression(statement.initializer, scopes, analysis, loc)
        if isinstance(selector, _ContextualInteger):
            selector = _resolve_contextual_integer(selector, I64, analysis)
        if not isinstance(selector, IntegerType | BoolType):
            raise SemanticError(f"{loc.line}:{loc.column}: switch requires integer, enum or bool")
        seen = set()
        for label in statement.labels:
            pos = getattr(label, "location", None) or loc
            actual = _analyze_expression(label, scopes, analysis, pos, expected_type=selector)
            if actual != selector:
                raise SemanticError(f"{pos.line}:{pos.column}: case type differs from selector")
            value = _evaluate_required_constant(label, analysis, pos, "case label")
            if value.bits in seen:
                raise SemanticError(f"{pos.line}:{pos.column}: duplicate case value")
            seen.add(value.bits)
        analysis._resolved_types[id(statement.type_syntax)] = selector
        current_scope[statement.name] = selector
        return
    declared_type = analysis.resolve(
        statement.type_syntax, scopes, initializer=statement.initializer,
    )
    initializer_type = _analyze_expression(
        statement.initializer,
        scopes,
        analysis,
        statement.location,
        expected_type=declared_type,
    )
    if not can_initialize(initializer_type, declared_type):
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"cannot initialize variable {statement.name!r} "
            f"of type {format_type(declared_type)!r} "
            f"with {format_type(initializer_type)!r}"
        )
    current_scope[statement.name] = declared_type


def _analyze_return_statement(
    statement: ReturnStatement,
    return_type: Type,
    scopes: list[Scope],
    analysis: Analysis,
) -> None:
    expression_type = _analyze_expression(
        statement.expression,
        scopes,
        analysis,
        statement.location,
        expected_type=return_type,
    )
    if not can_initialize(expression_type, return_type):
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"cannot return {format_type(expression_type)!r} "
            f"from a function returning {format_type(return_type)!r}"
        )


def _analyze_expression_statement(
    statement: ExpressionStatement,
    scopes: list[Scope],
    analysis: Analysis,
) -> None:
    if not isinstance(
        statement.expression,
        CallExpression
        | VolatileLoadExpression
        | AtomicLoadExpression
        | AtomicExchangeExpression
        | AtomicCompareExchangeExpression
        | AtomicFetchExpression,
    ):
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            "only function calls and observable memory operations can be used "
            "as expression statements"
        )
    _analyze_expression(
        statement.expression,
        scopes,
        analysis,
        statement.location,
    )


def _is_volatile_value_type(type_: Type) -> bool:
    return isinstance(unqualified(type_), IntegerType | PointerType)


def _is_atomic_value_type(type_: Type) -> bool:
    return isinstance(unqualified(type_), IntegerType | PointerType)


def _memory_order_name(order: MemoryOrder) -> str:
    return order.name.lower()


_ATOMIC_LOAD_ORDERS = frozenset(
    {MemoryOrder.RELAXED, MemoryOrder.ACQUIRE, MemoryOrder.SEQ_CST}
)
_ATOMIC_STORE_ORDERS = frozenset(
    {MemoryOrder.RELAXED, MemoryOrder.RELEASE, MemoryOrder.SEQ_CST}
)
_FENCE_ORDERS = frozenset(
    {
        MemoryOrder.ACQUIRE,
        MemoryOrder.RELEASE,
        MemoryOrder.ACQ_REL,
        MemoryOrder.SEQ_CST,
    }
)
_COMPARE_EXCHANGE_FAILURE_ORDERS = {
    MemoryOrder.RELAXED: frozenset({MemoryOrder.RELAXED}),
    MemoryOrder.ACQUIRE: frozenset({MemoryOrder.RELAXED, MemoryOrder.ACQUIRE}),
    MemoryOrder.RELEASE: frozenset({MemoryOrder.RELAXED}),
    MemoryOrder.ACQ_REL: frozenset({MemoryOrder.RELAXED, MemoryOrder.ACQUIRE}),
    MemoryOrder.SEQ_CST: frozenset(
        {MemoryOrder.RELAXED, MemoryOrder.ACQUIRE, MemoryOrder.SEQ_CST}
    ),
}


def _validate_atomic_order(
    operation: str,
    order: MemoryOrder,
    allowed: frozenset[MemoryOrder],
    location: SourceLocation,
) -> None:
    if order not in allowed:
        raise SemanticError(
            f"{location.line}:{location.column}: {operation} does not support "
            f"memory order {_memory_order_name(order)!r}"
        )


def _analyze_atomic_pointer(
    pointer: Expression,
    operation: str,
    scopes: list[Scope],
    analysis: Analysis,
    location: SourceLocation,
    *,
    integer_only: bool = False,
) -> PointerType:
    pointer_type = _analyze_expression(pointer, scopes, analysis, location)
    if isinstance(pointer_type, _ContextualInteger):
        pointer_type = _resolve_contextual_integer(pointer_type, I64, analysis)
    if not isinstance(pointer_type, PointerType):
        raise SemanticError(
            f"{location.line}:{location.column}: {operation} requires a pointer "
            f"as its first argument, found {format_type(pointer_type)!r}"
        )
    valid_pointee = (
        isinstance(unqualified(pointer_type.pointee), IntegerType)
        if integer_only
        else _is_atomic_value_type(pointer_type.pointee)
    )
    if not valid_pointee:
        expected = "an integer" if integer_only else "an integer or pointer"
        raise SemanticError(
            f"{location.line}:{location.column}: {operation} requires a pointer "
            f"to {expected}, found {format_type(pointer_type)!r}"
        )
    if operation != "atomic_load":
        _require_writable(pointer_type.pointee, analysis, location)
    return pointer_type


def _analyze_volatile_store(
    statement: VolatileStoreStatement,
    scopes: list[Scope],
    analysis: Analysis,
) -> None:
    pointer_type = _analyze_expression(
        statement.pointer,
        scopes,
        analysis,
        statement.location,
    )
    if isinstance(pointer_type, _ContextualInteger):
        pointer_type = _resolve_contextual_integer(pointer_type, I64, analysis)
    if not isinstance(pointer_type, PointerType):
        raise SemanticError(
            f"{statement.location.line}:{statement.location.column}: "
            "volatile_store requires a pointer as its first argument, "
            f"found {format_type(pointer_type)!r}"
        )
    if not _is_volatile_value_type(pointer_type.pointee):
        raise SemanticError(
            f"{statement.location.line}:{statement.location.column}: "
            "volatile_store requires a pointer to an integer or pointer, "
            f"found {format_type(pointer_type)!r}"
        )
    _require_writable(pointer_type.pointee, analysis, statement.location)
    value_type = _analyze_expression(
        statement.value,
        scopes,
        analysis,
        statement.location,
        expected_type=pointer_type.pointee,
    )
    if not can_initialize(value_type, pointer_type.pointee):
        raise SemanticError(
            f"{statement.location.line}:{statement.location.column}: "
            "volatile_store value must have type "
            f"{format_type(pointer_type.pointee)!r}, "
            f"found {format_type(value_type)!r}"
        )


def _analyze_atomic_store(
    statement: AtomicStoreStatement,
    scopes: list[Scope],
    analysis: Analysis,
) -> None:
    _validate_atomic_order(
        "atomic_store",
        statement.order,
        _ATOMIC_STORE_ORDERS,
        statement.location,
    )
    pointer_type = _analyze_atomic_pointer(
        statement.pointer,
        "atomic_store",
        scopes,
        analysis,
        statement.location,
    )
    value_type = _analyze_expression(
        statement.value,
        scopes,
        analysis,
        statement.location,
        expected_type=pointer_type.pointee,
    )
    if not can_initialize(value_type, pointer_type.pointee):
        raise SemanticError(
            f"{statement.location.line}:{statement.location.column}: "
            "atomic_store value must have type "
            f"{format_type(pointer_type.pointee)!r}, "
            f"found {format_type(value_type)!r}"
        )


def _analyze_fence(statement: FenceStatement) -> None:
    if statement.order not in _FENCE_ORDERS:
        raise SemanticError(
            f"{statement.location.line}:{statement.location.column}: "
            "fences do not support memory order 'relaxed'"
        )


def _analyze_loop_control(
    statement: BreakStatement | ContinueStatement,
    loop_depth: int,
) -> None:
    if loop_depth == 0:
        location = statement.location
        keyword = "break" if isinstance(statement, BreakStatement) else "continue"
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"{keyword!r} is only valid inside a loop"
        )


def _known_bound(expression: Expression, analysis: Analysis) -> int | None:
    if isinstance(expression, IntegerLiteral):
        return expression.value
    if isinstance(expression, LengthExpression):
        queried = analysis.type_of(expression.operand)
        if isinstance(queried, ArrayType):
            return queried.length
    if isinstance(expression, NameExpression):
        constant = analysis.constant_reference(expression)
        if constant is not None:
            return int(constant.value)
    return None


def _analyze_view(
    expression: ViewExpression, scopes: list[Scope], analysis: Analysis,
) -> Type:
    location = expression.location
    source = _analyze_expression(expression.source, scopes, analysis, location)
    if isinstance(source, ArrayType):
        # Borrow the original storage, never a temporary returned aggregate.
        place = _analyze_place(expression.source, scopes, analysis, location)
        element = source.element_type
        if isinstance(place, ConstType):
            element = qualified(element)
    elif isinstance(source, SliceType):
        if expression.start is None:
            raise SemanticError(
                f"{location.line}:{location.column}: view of a slice requires start and count"
            )
        element = source.element_type
    else:
        raise SemanticError(
            f"{location.line}:{location.column}: view requires an array or slice"
        )

    if expression.start is not None:
        assert expression.count is not None
        for label, bound in (("start", expression.start), ("count", expression.count)):
            actual = _analyze_expression(bound, scopes, analysis, location, expected_type=U64)
            if actual != U64:
                raise SemanticError(
                    f"{location.line}:{location.column}: view {label} must have type 'u64'"
                )
        if isinstance(source, ArrayType):
            start = _known_bound(expression.start, analysis)
            count = _known_bound(expression.count, analysis)
            if (
                (start is not None and start > source.length)
                or (count is not None and count > source.length)
                or (start is not None and count is not None and count > source.length - start)
            ):
                raise SemanticError(
                    f"{location.line}:{location.column}: view range is outside "
                    f"array type {format_type(source)!r}"
                )

    return _record_expression_type(analysis, expression, SliceType(element))


def _analyze_index_expression(
    expression: IndexExpression,
    scopes: list[Scope],
    analysis: Analysis,
    error_location: SourceLocation,
    *,
    base_must_be_place: bool,
) -> Type:
    base_type = _analyze_expression(
        expression.base,
        scopes,
        analysis,
        error_location,
    )
    if isinstance(base_type, _ContextualInteger):
        base_type = _resolve_contextual_integer(base_type, I64, analysis)
    if isinstance(base_type, ArrayType):
        if base_must_be_place:
            _analyze_place(
                expression.base,
                scopes,
                analysis,
                error_location,
            )
        element_type = base_type.element_type
        if isinstance(analysis.place_type(expression.base), ConstType):
            element_type = qualified(element_type)
        index_kind = "array"
    elif isinstance(base_type, SliceType):
        # Outer const freezes the descriptor. Only the element qualification
        # governs writes through that descriptor.
        element_type = base_type.element_type
        index_kind = "slice"
    elif isinstance(base_type, PointerType):
        element_type = base_type.pointee
        index_kind = "pointer"
    else:
        location = expression.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            "indexing requires an array or pointer, "
            f"found {format_type(base_type)!r}"
        )
    index_type = _analyze_expression(
        expression.index,
        scopes,
        analysis,
        expression.location,
        expected_type=U64,
    )
    if isinstance(index_type, _ContextualInteger):
        index_type = _resolve_contextual_integer(index_type, U64, analysis)
    if index_type != U64:
        location = expression.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"{index_kind} index must have type 'u64', "
            f"found {format_type(index_type)!r}"
        )
    known_index = _known_bound(expression.index, analysis)
    if (
        isinstance(base_type, ArrayType)
        and known_index is not None
        and known_index >= base_type.length
    ):
        location = expression.index.location or expression.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"array index {known_index} is outside "
            f"array type {format_type(base_type)!r}"
        )
    return _record_expression_type(analysis, expression, element_type)


def _analyze_place(
    expression: Expression,
    scopes: list[Scope],
    analysis: Analysis,
    error_location: SourceLocation,
) -> Type:
    if isinstance(expression, StringLiteral):
        analysis.literal_symbol(expression)
        return _record_expression_type(
            analysis, expression, qualified(ArrayType(len(expression.value), U8)),
        )
    if isinstance(expression, NameExpression):
        variable_type = _lookup_variable(expression, scopes, analysis)
        if analysis.constant_reference(expression) is not None:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: constexpr name "
                f"{expression.name!r} has no addressable storage"
            )
        if variable_type is None:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown variable {expression.name!r}"
            )
        return _record_expression_type(analysis, expression, variable_type)
    if isinstance(expression, IndexExpression):
        return _analyze_index_expression(
            expression,
            scopes,
            analysis,
            error_location,
            base_must_be_place=True,
        )
    if isinstance(expression, FieldAccessExpression):
        base_type = _analyze_place(
            expression.base,
            scopes,
            analysis,
            error_location,
        )
        base_is_const = isinstance(base_type, ConstType)
        base_type = unqualified(base_type)
        if not isinstance(base_type, StructType):
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"field access requires a struct, found {format_type(base_type)!r}"
            )
        field = analysis.field_of(base_type, expression.field)
        if field is None:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"struct {base_type.name!r} has no field {expression.field!r}"
            )
        field_type = qualified(field.type) if base_is_const else field.type
        return _record_expression_type(analysis, expression, field_type)
    if (
        isinstance(expression, UnaryExpression)
        and expression.operator is UnaryOperator.DEREFERENCE
    ):
        place_type = _analyze_expression(
            expression,
            scopes,
            analysis,
            error_location,
        )
        if isinstance(place_type, _ContextualInteger):
            raise TypeError("a storage location cannot be a contextual integer")
        return analysis.place_type(expression)
    location = expression.location or error_location
    raise SemanticError(
        f"{location.line}:{location.column}: "
        "assignment target must be an assignable storage location"
    )


def _require_writable(type_: Type, analysis: Analysis, location: SourceLocation) -> None:
    if not analysis.is_writable(type_):
        raise SemanticError(
            f"{location.line}:{location.column}: cannot modify const storage "
            f"of type {format_type(type_)!r}"
        )


def _analyze_assignment(
    statement: AssignmentStatement,
    scopes: list[Scope],
    analysis: Analysis,
) -> None:
    target_type = _analyze_place(
        statement.target,
        scopes,
        analysis,
        statement.location,
    )
    _require_writable(target_type, analysis, statement.location)
    expression_type = _analyze_expression(
        statement.expression,
        scopes,
        analysis,
        statement.location,
        expected_type=target_type,
    )
    if not can_initialize(expression_type, target_type):
        location = statement.location
        if isinstance(statement.target, NameExpression):
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"cannot assign {format_type(expression_type)!r} "
                f"to variable {statement.target.name!r} "
                f"of type {format_type(target_type)!r}"
            )
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"cannot assign {format_type(expression_type)!r} "
            f"to storage of type {format_type(target_type)!r}"
        )


def _analyze_control_flow_block(
    block: Block,
    scopes: list[Scope],
    analysis: Analysis,
    return_type: Type,
    loop_depth: int,
    *,
    new_scope: bool = True,
) -> None:
    if new_scope:
        scopes.append({})
    try:
        for statement in block.statements:
            if isinstance(statement, ConstantDeclaration):
                _analyze_local_constant(statement, scopes, analysis)
                continue
            if isinstance(statement, VariableDeclaration):
                _analyze_variable_declaration(statement, scopes, analysis)
                continue
            if isinstance(statement, AssignmentStatement):
                _analyze_assignment(statement, scopes, analysis)
                continue
            if isinstance(statement, ExpressionStatement):
                _analyze_expression_statement(statement, scopes, analysis)
                continue
            if isinstance(statement, VolatileStoreStatement):
                _analyze_volatile_store(statement, scopes, analysis)
                continue
            if isinstance(statement, AtomicStoreStatement):
                _analyze_atomic_store(statement, scopes, analysis)
                continue
            if isinstance(statement, FenceStatement):
                _analyze_fence(statement)
                continue
            if isinstance(statement, BlockStatement):
                _analyze_control_flow_block(
                    statement.body,
                    scopes,
                    analysis,
                    return_type,
                    loop_depth,
                )
                continue
            if isinstance(statement, BreakStatement | ContinueStatement):
                _analyze_loop_control(statement, loop_depth)
                continue
            if isinstance(statement, IfStatement):
                _analyze_if_statement(
                    statement,
                    scopes,
                    analysis,
                    return_type,
                    loop_depth,
                )
                continue
            if isinstance(statement, ForStatement):
                _analyze_for_statement(
                    statement, scopes, analysis, return_type, loop_depth,
                )
                continue
            if isinstance(statement, WhileStatement):
                _analyze_while_statement(
                    statement,
                    scopes,
                    analysis,
                    return_type,
                    loop_depth,
                )
                continue
            if isinstance(statement, ReturnStatement):
                _analyze_return_statement(
                    statement,
                    return_type,
                    scopes,
                    analysis,
                )
                continue
            raise TypeError(
                f"unsupported control-flow statement: {type(statement).__name__}"
            )
    finally:
        if new_scope:
            scopes.pop()


def _analyze_if_statement(
    statement: IfStatement,
    scopes: list[Scope],
    analysis: Analysis,
    return_type: Type,
    loop_depth: int,
) -> None:
    condition_type = _analyze_expression(
        statement.condition,
        scopes,
        analysis,
        statement.location,
        expected_type=BOOL,
    )
    if condition_type != BOOL:
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            "if condition must have type 'bool', "
            f"found {format_type(condition_type)!r}"
        )
    _analyze_control_flow_block(
        statement.then_body,
        scopes,
        analysis,
        return_type,
        loop_depth,
    )
    if statement.else_body is not None:
        _analyze_control_flow_block(
            statement.else_body,
            scopes,
            analysis,
            return_type,
            loop_depth,
        )


def _analyze_for_statement(
    statement: ForStatement,
    scopes: list[Scope],
    analysis: Analysis,
    return_type: Type,
    loop_depth: int,
) -> None:
    scopes.append({})
    try:
        if statement.initializer is not None:
            _analyze_control_flow_block(
                Block((statement.initializer,)), scopes, analysis, return_type,
                loop_depth, new_scope=False,
            )
        if statement.condition is not None:
            condition_type = _analyze_expression(
                statement.condition, scopes, analysis, statement.location,
                expected_type=BOOL,
            )
            if condition_type != BOOL:
                location = statement.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    "for condition must have type 'bool', "
                    f"found {format_type(condition_type)!r}"
                )
        if statement.update is not None:
            _analyze_control_flow_block(
                Block((statement.update,)), scopes, analysis, return_type,
                loop_depth, new_scope=False,
            )
        _analyze_control_flow_block(
            statement.body, scopes, analysis, return_type, loop_depth + 1,
        )
    finally:
        scopes.pop()


def _analyze_while_statement(
    statement: WhileStatement,
    scopes: list[Scope],
    analysis: Analysis,
    return_type: Type,
    loop_depth: int,
) -> None:
    condition_type = _analyze_expression(
        statement.condition,
        scopes,
        analysis,
        statement.location,
        expected_type=BOOL,
    )
    if condition_type != BOOL:
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            "while condition must have type 'bool', "
            f"found {format_type(condition_type)!r}"
        )
    _analyze_control_flow_block(
        statement.body,
        scopes,
        analysis,
        return_type,
        loop_depth + 1,
    )


def _analyze_expression(
    expression: Expression,
    scopes: list[Scope],
    analysis: Analysis,
    error_location: SourceLocation,
    expected_type: Type | None = None,
) -> Type | _ContextualInteger:
    """Read values without outer storage const, retaining nested permissions."""

    result = _analyze_value(
        expression,
        scopes,
        analysis,
        error_location,
        unqualified(expected_type) if expected_type is not None else None,
    )
    return result if isinstance(result, _ContextualInteger) else unqualified(result)


def _analyze_value(
    expression: Expression,
    scopes: list[Scope],
    analysis: Analysis,
    error_location: SourceLocation,
    expected_type: Type | None = None,
) -> Type | _ContextualInteger:
    if isinstance(expression, CharacterLiteral):
        return _record_expression_type(
            analysis, expression, U8 if expression.is_byte else U32,
        )
    if isinstance(expression, StringLiteral):
        return _analyze_place(expression, scopes, analysis, error_location)
    if isinstance(expression, IntegerLiteral):
        if expected_type is None:
            return _ContextualInteger(
                expression=expression,
                error_location=error_location,
            )
        return _resolve_contextual_integer(
            _ContextualInteger(
                expression=expression,
                error_location=error_location,
            ),
            expected_type if isinstance(expected_type, IntegerType) else I64,
            analysis,
        )

    if isinstance(expression, BooleanLiteral):
        return _record_expression_type(analysis, expression, BOOL)

    if isinstance(expression, NameExpression):
        variable_type = _lookup_variable(expression, scopes, analysis)
        if variable_type is None:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown variable {expression.name!r}"
            )
        return _record_expression_type(analysis, expression, variable_type)

    if isinstance(expression, ArrayLiteralExpression):
        location = expression.location or error_location
        if not isinstance(expected_type, ArrayType):
            raise SemanticError(
                f"{location.line}:{location.column}: "
                "array literal requires an expected array type"
            )
        if expression.repeat_count is None:
            if len(expression.elements) != expected_type.length:
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"array type {format_type(expected_type)!r} requires "
                    f"{expected_type.length} elements, "
                    f"found {len(expression.elements)}"
                )
        else:
            repeat_count = _evaluate_count(
                expression.repeat_count, scopes, analysis, location,
            )
            if repeat_count != expected_type.length:
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"array repetition count {repeat_count} "
                    f"does not match expected length {expected_type.length}"
                )
            if len(expression.elements) != 1:
                raise TypeError("array repetition must have one parsed element")
        for element in expression.elements:
            element_type = _analyze_expression(
                element,
                scopes,
                analysis,
                location,
                expected_type=expected_type.element_type,
            )
            if not can_initialize(element_type, expected_type.element_type):
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"array element requires "
                    f"{format_type(expected_type.element_type)!r}, "
                    f"found {format_type(element_type)!r}"
                )
        return _record_expression_type(analysis, expression, expected_type)

    if isinstance(expression, IndexExpression):
        return _analyze_index_expression(
            expression,
            scopes,
            analysis,
            error_location,
            base_must_be_place=False,
        )

    if isinstance(expression, StructLiteralExpression):
        struct_type = analysis.resolve(expression.type_syntax, scopes)
        if not isinstance(struct_type, StructType) or isinstance(struct_type, SliceType):
            location = expression.location or error_location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"{format_type(struct_type)!r} is not a struct type"
            )
        layout = analysis.layout_of(struct_type)
        provided: set[str] = set()
        for initializer in expression.fields:
            if initializer.name in provided:
                location = initializer.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"duplicate initializer for field {initializer.name!r}"
                )
            provided.add(initializer.name)
            field = layout.field(initializer.name)
            if field is None:
                location = initializer.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"struct {struct_type.name!r} has no field {initializer.name!r}"
                )
            initializer_type = _analyze_expression(
                initializer.expression,
                scopes,
                analysis,
                initializer.location,
                expected_type=field.type,
            )
            if not can_initialize(initializer_type, field.type):
                location = initializer.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"field {initializer.name!r} requires "
                    f"{format_type(field.type)!r}, "
                    f"found {format_type(initializer_type)!r}"
                )
        missing = [field.name for field in layout.fields if field.name not in provided]
        if missing:
            location = expression.location or error_location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"missing initializer for field {missing[0]!r}"
            )
        return _record_expression_type(analysis, expression, struct_type)

    if isinstance(expression, FieldAccessExpression):
        base_type = _analyze_expression(
            expression.base,
            scopes,
            analysis,
            error_location,
        )
        if isinstance(base_type, _ContextualInteger):
            base_type = _resolve_contextual_integer(base_type, I64, analysis)
        if not isinstance(base_type, StructType):
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"field access requires a struct, found {format_type(base_type)!r}"
            )
        field = analysis.field_of(base_type, expression.field)
        if field is None:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"struct {base_type.name!r} has no field {expression.field!r}"
            )
        field_type = (
            qualified(field.type)
            if isinstance(analysis.place_type(expression.base), ConstType)
            else field.type
        )
        return _record_expression_type(analysis, expression, field_type)

    if isinstance(expression, FunctionReference):
        location = expression.location
        signature = analysis.signature(expression.name)
        if signature is None:
            raise SemanticError(
                f"{location.line}:{location.column}: unknown function {expression.name!r}"
            )
        decl = signature.declaration
        if isinstance(decl, ExternalFunctionDeclaration) and decl.abi != "mylang":
            raise SemanticError(
                f"{location.line}:{location.column}: fnref requires the MyLang ABI"
            )
        return _record_expression_type(
            analysis, expression, FunctionType(signature.parameter_types, signature.return_type)
        )

    if isinstance(expression, CallExpression):
        location = expression.location
        if expression.callee is not None:
            callee = _analyze_expression(expression.callee, scopes, analysis, location)
            if not isinstance(callee, FunctionType):
                raise SemanticError(
                    f"{location.line}:{location.column}: invoke requires a function pointer"
                )
            parameters, result = callee.parameters, callee.result
        else:
            signature = analysis.signature(expression.name)
            if signature is None:
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"unknown function {expression.name!r}"
                )
            parameters, result = signature.parameter_types, signature.return_type
        expected_count = len(parameters)
        actual_count = len(expression.arguments)
        if actual_count != expected_count:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"function {expression.name!r} expects "
                f"{expected_count} arguments, found {actual_count}"
            )
        for index, (argument, parameter_type) in enumerate(
            zip(expression.arguments, parameters, strict=True),
            start=1,
        ):
            argument_type = _analyze_expression(
                argument,
                scopes,
                analysis,
                expression.location,
                expected_type=parameter_type,
            )
            if not can_initialize(argument_type, parameter_type):
                location = expression.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"argument {index} to function {expression.name!r} "
                    f"must have type {format_type(parameter_type)!r}, "
                    f"found {format_type(argument_type)!r}"
                )
        return _record_expression_type(
            analysis,
            expression,
            result,
        )

    if isinstance(expression, ViewExpression):
        return _analyze_view(expression, scopes, analysis)

    if isinstance(expression, LengthExpression):
        operand = expression.operand
        if isinstance(operand, StringLiteral):
            # A length-only literal needs no pooled storage or relocation.
            _record_expression_type(
                analysis, operand, qualified(ArrayType(len(operand.value), U8)),
            )
        else:
            array = _analyze_expression(operand, scopes, analysis, expression.location)
            if isinstance(array, _ContextualInteger):
                array = _resolve_contextual_integer(array, I64, analysis)
            if not isinstance(array, ArrayType | SliceType):
                loc = expression.location
                raise SemanticError(
                    f"{loc.line}:{loc.column}: len requires a fixed-size array or slice, "
                    f"found {format_type(array)!r}"
                )
        return _record_expression_type(analysis, expression, U64)

    if isinstance(expression, LayoutQueryExpression):
        operator_location = expression.location or error_location
        queried_type = analysis.resolve(expression.type_syntax, scopes)
        if expression.operator is LayoutOperator.SIZEOF:
            size = analysis.size_of(queried_type)
            if size > U64.maximum:
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"size of {format_type(queried_type)!r} exceeds maximum "
                    f"'u64' value {U64.maximum}"
                )
        else:
            analysis.alignment_of(queried_type)
        return _record_expression_type(analysis, expression, U64)

    if isinstance(expression, VolatileLoadExpression):
        pointer_type = _analyze_expression(
            expression.pointer,
            scopes,
            analysis,
            error_location,
        )
        if isinstance(pointer_type, _ContextualInteger):
            pointer_type = _resolve_contextual_integer(pointer_type, I64, analysis)
        if not isinstance(pointer_type, PointerType):
            raise SemanticError(
                f"{expression.location.line}:{expression.location.column}: "
                "volatile_load requires a pointer, "
                f"found {format_type(pointer_type)!r}"
            )
        if not _is_volatile_value_type(pointer_type.pointee):
            raise SemanticError(
                f"{expression.location.line}:{expression.location.column}: "
                "volatile_load requires a pointer to an integer or pointer, "
                f"found {format_type(pointer_type)!r}"
            )
        return _record_expression_type(analysis, expression, pointer_type.pointee)

    if isinstance(expression, AtomicLoadExpression):
        _validate_atomic_order(
            "atomic_load",
            expression.order,
            _ATOMIC_LOAD_ORDERS,
            expression.location,
        )
        pointer_type = _analyze_atomic_pointer(
            expression.pointer,
            "atomic_load",
            scopes,
            analysis,
            expression.location,
        )
        return _record_expression_type(analysis, expression, pointer_type.pointee)

    if isinstance(expression, AtomicExchangeExpression):
        pointer_type = _analyze_atomic_pointer(
            expression.pointer,
            "atomic_exchange",
            scopes,
            analysis,
            expression.location,
        )
        value_type = _analyze_expression(
            expression.value,
            scopes,
            analysis,
            expression.location,
            expected_type=pointer_type.pointee,
        )
        if not can_initialize(value_type, pointer_type.pointee):
            raise SemanticError(
                f"{expression.location.line}:{expression.location.column}: "
                "atomic_exchange value must have type "
                f"{format_type(pointer_type.pointee)!r}, "
                f"found {format_type(value_type)!r}"
            )
        return _record_expression_type(analysis, expression, pointer_type.pointee)

    if isinstance(expression, AtomicCompareExchangeExpression):
        allowed_failure_orders = _COMPARE_EXCHANGE_FAILURE_ORDERS[
            expression.success_order
        ]
        if expression.failure_order not in allowed_failure_orders:
            raise SemanticError(
                f"{expression.location.line}:{expression.location.column}: "
                "atomic_compare_exchange failure memory order "
                f"{_memory_order_name(expression.failure_order)!r} is not valid "
                "with success memory order "
                f"{_memory_order_name(expression.success_order)!r}"
            )
        pointer_type = _analyze_atomic_pointer(
            expression.pointer,
            "atomic_compare_exchange",
            scopes,
            analysis,
            expression.location,
        )
        for role, value in (
            ("expected", expression.expected),
            ("desired", expression.desired),
        ):
            value_type = _analyze_expression(
                value,
                scopes,
                analysis,
                expression.location,
                expected_type=pointer_type.pointee,
            )
            if not can_initialize(value_type, pointer_type.pointee):
                raise SemanticError(
                    f"{expression.location.line}:{expression.location.column}: "
                    f"atomic_compare_exchange {role} value must have type "
                    f"{format_type(pointer_type.pointee)!r}, "
                    f"found {format_type(value_type)!r}"
                )
        return _record_expression_type(analysis, expression, pointer_type.pointee)

    if isinstance(expression, AtomicFetchExpression):
        operation_names = {
            AtomicFetchOperator.ADD: "atomic_fetch_add",
            AtomicFetchOperator.SUBTRACT: "atomic_fetch_sub",
            AtomicFetchOperator.BITWISE_AND: "atomic_fetch_and",
            AtomicFetchOperator.BITWISE_OR: "atomic_fetch_or",
            AtomicFetchOperator.BITWISE_XOR: "atomic_fetch_xor",
        }
        operation = operation_names[expression.operator]
        pointer_type = _analyze_atomic_pointer(
            expression.pointer,
            operation,
            scopes,
            analysis,
            expression.location,
            integer_only=True,
        )
        operand_type = _analyze_expression(
            expression.operand,
            scopes,
            analysis,
            expression.location,
            expected_type=pointer_type.pointee,
        )
        if operand_type != pointer_type.pointee:
            raise SemanticError(
                f"{expression.location.line}:{expression.location.column}: "
                f"{operation} operand must have type "
                f"{format_type(pointer_type.pointee)!r}, "
                f"found {format_type(operand_type)!r}"
            )
        return _record_expression_type(analysis, expression, pointer_type.pointee)

    if isinstance(expression, ConversionExpression):
        operator_location = expression.location or error_location
        operand_expected_type = (
            U64 if expression.operator is ConversionOperator.FROM_ADDRESS else None
        )
        source_type = _analyze_expression(
            expression.operand,
            scopes,
            analysis,
            error_location,
            expected_type=operand_expected_type,
        )
        if isinstance(source_type, _ContextualInteger):
            source_type = _resolve_contextual_integer(
                source_type,
                operand_expected_type or I64,
                analysis,
            )
        target_type = (
            analysis.resolve(expression.target_type_syntax, scopes)
            if expression.target_type_syntax is not None
            else None
        )
        if expression.operator is ConversionOperator.TO_ADDRESS:
            if not isinstance(source_type, PointerType):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "to_address requires a pointer operand, "
                    f"found {format_type(source_type)!r}"
                )
            return _record_expression_type(analysis, expression, U64)
        if expression.operator is ConversionOperator.FROM_ADDRESS:
            if source_type != U64 or not isinstance(target_type, PointerType):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "from_address requires a 'u64' source and pointer target, "
                    f"found {format_type(source_type)!r} and "
                    f"{format_type(target_type)!r}"
                )
            return _record_expression_type(analysis, expression, target_type)
        if expression.operator is ConversionOperator.PTRCAST:
            if not isinstance(source_type, PointerType) or not isinstance(
                target_type, PointerType
            ):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "ptrcast requires pointer source and target types, "
                    f"found {format_type(source_type)!r} and "
                    f"{format_type(target_type)!r}"
                )
            source_pointee = unqualified(source_type.pointee)
            target_pointee = unqualified(target_type.pointee)
            drops_const = (
                isinstance(source_type.pointee, ConstType)
                and not isinstance(target_type.pointee, ConstType)
            )
            changes_nested_permissions = (
                source_pointee != target_pointee
                and (
                    analysis.contains_const(source_pointee)
                    or analysis.contains_const(target_pointee)
                )
            )
            if drops_const or changes_nested_permissions:
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "ptrcast cannot discard const or reinterpret "
                    "nested const permissions"
                )
            return _record_expression_type(analysis, expression, target_type)
        if target_type is None:
            raise TypeError("integer conversion requires a target type")
        if expression.operator is ConversionOperator.BITCAST:
            if (
                not isinstance(source_type, IntegerType)
                or not isinstance(target_type, IntegerType)
                or source_type.width != target_type.width
            ):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "bitcast requires source and target integer types "
                    "of the same width, "
                    f"found {format_type(source_type)!r} "
                    f"and {format_type(target_type)!r}"
                )
            return _record_expression_type(analysis, expression, target_type)
        if expression.operator is ConversionOperator.WIDEN:
            valid_integer_types = isinstance(source_type, IntegerType) and isinstance(
                target_type, IntegerType
            )
            target_is_wider = (
                valid_integer_types and target_type.width > source_type.width
            )
            target_contains_source = (
                target_is_wider
                and target_type.minimum <= source_type.minimum
                and target_type.maximum >= source_type.maximum
            )
            if not target_contains_source:
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "widen requires a wider integer target whose range contains "
                    "the source type, "
                    f"found {format_type(source_type)!r} "
                    f"and {format_type(target_type)!r}"
                )
            return _record_expression_type(analysis, expression, target_type)
        if expression.operator is ConversionOperator.TRUNCATE:
            if (
                not isinstance(source_type, IntegerType)
                or not isinstance(target_type, IntegerType)
                or target_type.width >= source_type.width
            ):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "truncate requires a narrower integer target, "
                    f"found {format_type(source_type)!r} "
                    f"and {format_type(target_type)!r}"
                )
            return _record_expression_type(analysis, expression, target_type)

    if isinstance(expression, UnaryExpression):
        operator_location = expression.location or error_location
        if expression.operator is UnaryOperator.ADDRESS_OF:

            def is_place_expression(candidate: Expression) -> bool:
                if isinstance(candidate, NameExpression | StringLiteral):
                    return True
                if isinstance(candidate, FieldAccessExpression):
                    return is_place_expression(candidate.base)
                if isinstance(candidate, IndexExpression):
                    return True
                return (
                    isinstance(candidate, UnaryExpression)
                    and candidate.operator is UnaryOperator.DEREFERENCE
                )

            is_place = is_place_expression(expression.operand)
            if not is_place:
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '&' requires an addressable storage location"
                )
            operand_type = _analyze_place(
                expression.operand,
                scopes,
                analysis,
                error_location,
            )
            return _record_expression_type(
                analysis,
                expression,
                PointerType(operand_type),
            )
        if expression.operator is UnaryOperator.DEREFERENCE:
            operand_type = _analyze_expression(
                expression.operand,
                scopes,
                analysis,
                error_location,
            )
            if isinstance(operand_type, _ContextualInteger):
                operand_type = _resolve_contextual_integer(
                    operand_type,
                    I64,
                    analysis,
                )
            if not isinstance(operand_type, PointerType):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '*' requires a pointer operand, "
                    f"found {format_type(operand_type)!r}"
                )
            return _record_expression_type(
                analysis,
                expression,
                operand_type.pointee,
            )
        operand_expected_type = (
            expected_type if isinstance(expected_type, IntegerType) else None
        )
        literal_type = operand_expected_type or I64
        if expression.operator is UnaryOperator.NEGATE and isinstance(
            expression.operand, IntegerLiteral
        ):
            contextual_operand = _ContextualInteger(
                expression=expression.operand,
                error_location=error_location,
                negated_expression=expression,
            )
            if operand_expected_type is None:
                return contextual_operand
            operand_type = _resolve_contextual_integer(
                contextual_operand,
                literal_type,
                analysis,
            )
        else:
            operand_type = _analyze_expression(
                expression.operand,
                scopes,
                analysis,
                error_location,
                expected_type=operand_expected_type,
            )
            if isinstance(operand_type, _ContextualInteger):
                operand_type = _resolve_contextual_integer(
                    operand_type,
                    literal_type,
                    analysis,
                )
        if expression.operator is UnaryOperator.NEGATE:
            if not isinstance(operand_type, IntegerType):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '-' requires an integer operand, "
                    f"found {format_type(operand_type)!r}"
                )
            return _record_expression_type(analysis, expression, operand_type)
        if expression.operator is UnaryOperator.BITWISE_NOT:
            if not isinstance(operand_type, IntegerType):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '~' requires an integer operand, "
                    f"found {format_type(operand_type)!r}"
                )
            return _record_expression_type(analysis, expression, operand_type)
        if expression.operator is UnaryOperator.LOGICAL_NOT:
            if operand_type != BOOL:
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '!' requires a 'bool' operand, "
                    f"found {format_type(operand_type)!r}"
                )
            return _record_expression_type(analysis, expression, BOOL)

    if isinstance(expression, BinaryExpression) and expression.operator in {
        BinaryOperator.SHIFT_LEFT,
        BinaryOperator.SHIFT_RIGHT,
    }:
        operator_location = expression.location or error_location
        left_expected_type = (
            expected_type if isinstance(expected_type, IntegerType) else None
        )
        left_type = _analyze_expression(
            expression.left,
            scopes,
            analysis,
            error_location,
            expected_type=left_expected_type,
        )
        if isinstance(left_type, _ContextualInteger):
            left_type = _resolve_contextual_integer(
                left_type,
                left_expected_type or I64,
                analysis,
            )
        right_type = _analyze_expression(
            expression.right,
            scopes,
            analysis,
            error_location,
            expected_type=U64,
        )
        if isinstance(right_type, _ContextualInteger):
            right_type = _resolve_contextual_integer(
                right_type,
                U64,
                analysis,
            )
        if not isinstance(left_type, IntegerType) or right_type != U64:
            operator = (
                "<<" if expression.operator is BinaryOperator.SHIFT_LEFT else ">>"
            )
            raise SemanticError(
                f"{operator_location.line}:{operator_location.column}: "
                f"operator {operator!r} requires an integer left operand "
                "and a 'u64' shift count, "
                f"found {format_type(left_type)!r} "
                f"and {format_type(right_type)!r}"
            )
        return _record_expression_type(analysis, expression, left_type)

    if isinstance(expression, BinaryExpression):
        operator_location = expression.location or error_location
        operand_expected_type = (
            expected_type if isinstance(expected_type, IntegerType) else None
        )
        left_type = _analyze_expression(
            expression.left,
            scopes,
            analysis,
            error_location,
            expected_type=operand_expected_type,
        )
        if operand_expected_type is None and isinstance(left_type, IntegerType):
            operand_expected_type = left_type
        right_type = _analyze_expression(
            expression.right,
            scopes,
            analysis,
            error_location,
            expected_type=operand_expected_type,
        )
        if isinstance(left_type, _ContextualInteger):
            target_type = right_type if isinstance(right_type, IntegerType) else I64
            left_type = _resolve_contextual_integer(
                left_type,
                target_type,
                analysis,
            )
        if isinstance(right_type, _ContextualInteger):
            target_type = left_type if isinstance(left_type, IntegerType) else I64
            right_type = _resolve_contextual_integer(
                right_type,
                target_type,
                analysis,
            )
        if expression.operator in {
            BinaryOperator.ADD,
            BinaryOperator.SUBTRACT,
        } and isinstance(left_type, PointerType):
            if right_type not in {I64, U64}:
                operator = "+" if expression.operator is BinaryOperator.ADD else "-"
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"pointer operator {operator!r} requires an 'i64' or 'u64' "
                    "offset, "
                    f"found {format_type(right_type)!r}"
                )
            return _record_expression_type(analysis, expression, left_type)
        integer_operators = {
            BinaryOperator.ADD: "+",
            BinaryOperator.SUBTRACT: "-",
            BinaryOperator.MULTIPLY: "*",
            BinaryOperator.DIVIDE: "/",
            BinaryOperator.REMAINDER: "%",
            BinaryOperator.BITWISE_AND: "&",
            BinaryOperator.BITWISE_XOR: "^",
            BinaryOperator.BITWISE_OR: "|",
        }
        if expression.operator in integer_operators:
            if not isinstance(left_type, IntegerType) or right_type != left_type:
                operator = integer_operators[expression.operator]
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires operands "
                    "of the same integer type, "
                    f"found {format_type(left_type)!r} "
                    f"and {format_type(right_type)!r}"
                )
            return _record_expression_type(analysis, expression, left_type)
        logical_operators = {
            BinaryOperator.LOGICAL_AND: "&&",
            BinaryOperator.LOGICAL_OR: "||",
        }
        if expression.operator in logical_operators:
            if left_type != BOOL or right_type != BOOL:
                operator = logical_operators[expression.operator]
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires 'bool' operands, "
                    f"found {format_type(left_type)!r} "
                    f"and {format_type(right_type)!r}"
                )
            return _record_expression_type(analysis, expression, BOOL)
        relational_operators = {
            BinaryOperator.LESS: "<",
            BinaryOperator.LESS_EQUAL: "<=",
            BinaryOperator.GREATER: ">",
            BinaryOperator.GREATER_EQUAL: ">=",
        }
        if expression.operator in relational_operators:
            if not isinstance(left_type, IntegerType) or right_type != left_type:
                operator = relational_operators[expression.operator]
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires operands "
                    "of the same integer type, "
                    f"found {format_type(left_type)!r} "
                    f"and {format_type(right_type)!r}"
                )
            return _record_expression_type(analysis, expression, BOOL)
        equality_operators = {
            BinaryOperator.EQUAL: "==",
            BinaryOperator.NOT_EQUAL: "!=",
        }
        if expression.operator in equality_operators:
            if (
                isinstance(left_type, StructType | ArrayType)
                and right_type == left_type
            ):
                operator = equality_operators[expression.operator]
                aggregate_kind = (
                    "struct" if isinstance(left_type, StructType) else "array"
                )
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} is not defined for "
                    f"{aggregate_kind} type {format_type(left_type)!r}"
                )
            if not (
                can_initialize(left_type, right_type)
                or can_initialize(right_type, left_type)
            ):
                operator = equality_operators[expression.operator]
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires operands "
                    "of the same type, "
                    f"found {format_type(left_type)!r} "
                    f"and {format_type(right_type)!r}"
                )
            return _record_expression_type(analysis, expression, BOOL)

    raise TypeError(f"unsupported expression: {type(expression).__name__}")


def _resolve_contextual_integer(
    contextual: _ContextualInteger,
    resolved_type: IntegerType,
    analysis: Analysis,
) -> IntegerType:
    expression = contextual.expression
    is_negated = contextual.negated_expression is not None
    maximum_magnitude = (
        -resolved_type.minimum
        if is_negated and resolved_type.minimum < 0
        else resolved_type.maximum
    )
    if expression.value > maximum_magnitude:
        location = expression.location or contextual.error_location
        spelling = expression.spelling or str(expression.value)
        if is_negated:
            spelling = f"-{spelling}"
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"integer literal {spelling} "
            f"does not fit in type {format_type(resolved_type)!r}"
        )
    _record_expression_type(analysis, expression, resolved_type)
    if contextual.negated_expression is not None:
        _record_expression_type(
            analysis,
            contextual.negated_expression,
            resolved_type,
        )
    return resolved_type


def _record_expression_type(
    analysis: Analysis,
    expression: Expression,
    resolved_type: Type,
) -> Type:
    analysis._expression_types[id(expression)] = resolved_type
    return resolved_type


def _lookup_name(
    name: str,
    scopes: list[Scope],
) -> Type | ScalarConstant | None:
    for scope in reversed(scopes):
        if name in scope:
            return scope[name]
    return None


def _lookup_variable(
    expression: NameExpression,
    scopes: list[Scope],
    analysis: Analysis,
) -> Type | None:
    binding = _lookup_name(expression.name, scopes)
    if isinstance(binding, ScalarConstant):
        analysis._constant_references[id(expression)] = binding
        return binding.type
    if binding is not None:
        return binding
    constant = analysis.named_constant(expression.name)
    if constant is not None:
        analysis._constant_references[id(expression)] = constant
        return constant.type
    global_type = analysis.global_type(expression.name)
    if global_type is not None:
        analysis._global_references.add(id(expression))
    return global_type
