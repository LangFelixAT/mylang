"""Abstract syntax tree nodes for MyLang."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TypeAlias


class BinaryOperator(Enum):
    """Binary operations supported by the language."""

    ADD = auto()
    SUBTRACT = auto()
    MULTIPLY = auto()
    DIVIDE = auto()
    REMAINDER = auto()
    SHIFT_LEFT = auto()
    SHIFT_RIGHT = auto()
    LESS = auto()
    LESS_EQUAL = auto()
    GREATER = auto()
    GREATER_EQUAL = auto()
    EQUAL = auto()
    NOT_EQUAL = auto()
    BITWISE_AND = auto()
    BITWISE_XOR = auto()
    BITWISE_OR = auto()
    LOGICAL_AND = auto()
    LOGICAL_OR = auto()


class UnaryOperator(Enum):
    """Unary operations supported by the language."""

    NEGATE = auto()
    BITWISE_NOT = auto()
    LOGICAL_NOT = auto()
    ADDRESS_OF = auto()
    DEREFERENCE = auto()


class ConversionOperator(Enum):
    """Explicit conversion operations supported by the language."""

    BITCAST = auto()
    WIDEN = auto()
    TRUNCATE = auto()
    TO_ADDRESS = auto()
    FROM_ADDRESS = auto()
    PTRCAST = auto()


class LayoutOperator(Enum):
    """Compile-time type layout queries supported by the language."""

    SIZEOF = auto()
    ALIGNOF = auto()


class MemoryOrder(Enum):
    """Compile-time ordering requested for an atomic operation."""

    RELAXED = auto()
    ACQUIRE = auto()
    RELEASE = auto()
    ACQ_REL = auto()
    SEQ_CST = auto()


class AtomicFetchOperator(Enum):
    """Atomic integer read-modify-write operations."""

    ADD = auto()
    SUBTRACT = auto()
    BITWISE_AND = auto()
    BITWISE_OR = auto()
    BITWISE_XOR = auto()


class FenceKind(Enum):
    """Whether a fence constrains the compiler or other CPU threads."""

    COMPILER = auto()
    THREAD = auto()


@dataclass(frozen=True, slots=True)
class SourceLocation:
    line: int
    column: int


@dataclass(frozen=True, slots=True)
class NamedTypeSyntax:
    """A named type as written in source code."""

    name: str
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class PointerTypeSyntax:
    """A pointer type as written in source code."""

    pointee: TypeSyntax
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class ArrayTypeSyntax:
    """A fixed-size array type as written in source code."""

    # None represents the declaration-only inferred length spelling [_].
    length: int | Expression | None
    element_type: TypeSyntax
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class ConstTypeSyntax:
    """Read-only qualification of the following type."""

    inner: TypeSyntax
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class FunctionTypeSyntax:
    parameters: tuple[TypeSyntax, ...]
    result: TypeSyntax
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class SliceTypeSyntax:
    element_type: TypeSyntax
    location: SourceLocation


TypeSyntax: TypeAlias = (
    SliceTypeSyntax |
    FunctionTypeSyntax |
    NamedTypeSyntax | PointerTypeSyntax | ArrayTypeSyntax | ConstTypeSyntax
)


@dataclass(frozen=True, slots=True)
class StructFieldDeclaration:
    name: str
    type_syntax: TypeSyntax
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class StructDefinition:
    name: str
    fields: tuple[StructFieldDeclaration, ...]
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class IntegerLiteral:
    value: int
    location: SourceLocation | None = field(default=None, compare=False)
    spelling: str | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class StringLiteral:
    """Decoded bytes in read-only static array storage."""

    value: bytes
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class CharacterLiteral:
    """A fixed-type Unicode scalar (u32) or byte (u8)."""

    value: int
    is_byte: bool
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class BooleanLiteral:
    value: bool


@dataclass(frozen=True, slots=True)
class NameExpression:
    name: str
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class FunctionReference:
    name: str
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class CallExpression:
    name: str
    arguments: tuple[Expression, ...]
    location: SourceLocation
    callee: Expression | None = None


@dataclass(frozen=True, slots=True)
class FieldInitializer:
    name: str
    expression: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class StructLiteralExpression:
    type_syntax: NamedTypeSyntax
    fields: tuple[FieldInitializer, ...]
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class FieldAccessExpression:
    base: Expression
    field: str
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class ArrayLiteralExpression:
    elements: tuple[Expression, ...]
    repeat_count: int | Expression | None
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class IndexExpression:
    base: Expression
    index: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class BinaryExpression:
    left: Expression
    operator: BinaryOperator
    right: Expression
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class UnaryExpression:
    operator: UnaryOperator
    operand: Expression
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class ConversionExpression:
    operator: ConversionOperator
    target_type_syntax: TypeSyntax | None
    operand: Expression
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class ViewExpression:
    source: Expression
    start: Expression | None
    count: Expression | None
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class LengthExpression:
    operand: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class LayoutQueryExpression:
    operator: LayoutOperator
    type_syntax: TypeSyntax
    location: SourceLocation | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class VolatileLoadExpression:
    pointer: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class AtomicLoadExpression:
    pointer: Expression
    order: MemoryOrder
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class AtomicExchangeExpression:
    pointer: Expression
    value: Expression
    order: MemoryOrder
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class AtomicCompareExchangeExpression:
    pointer: Expression
    expected: Expression
    desired: Expression
    success_order: MemoryOrder
    failure_order: MemoryOrder
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class AtomicFetchExpression:
    operator: AtomicFetchOperator
    pointer: Expression
    operand: Expression
    order: MemoryOrder
    location: SourceLocation


Expression: TypeAlias = (
    IntegerLiteral
    | StringLiteral
    | CharacterLiteral
    | BooleanLiteral
    | NameExpression
    | CallExpression
    | FunctionReference
    | StructLiteralExpression
    | FieldAccessExpression
    | ArrayLiteralExpression
    | IndexExpression
    | BinaryExpression
    | UnaryExpression
    | ConversionExpression
    | ViewExpression
    | LengthExpression
    | LayoutQueryExpression
    | VolatileLoadExpression
    | AtomicLoadExpression
    | AtomicExchangeExpression
    | AtomicCompareExchangeExpression
    | AtomicFetchExpression
)


@dataclass(frozen=True, slots=True)
class ExpressionStatement:
    expression: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class BreakStatement:
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class ContinueStatement:
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class ReturnStatement:
    expression: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class AssignmentStatement:
    target: Expression
    expression: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class VariableDeclaration:
    name: str
    type_syntax: TypeSyntax
    initializer: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class SwitchBinding(VariableDeclaration):
    """Single evaluation of a selector, with case labels for static checks."""

    labels: tuple[Expression, ...]


@dataclass(frozen=True, slots=True)
class ConstantDeclaration:
    """A typed compile-time name with no addressable storage."""

    name: str
    type_syntax: TypeSyntax
    initializer: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class GlobalVariableDeclaration:
    name: str
    type_syntax: TypeSyntax
    initializer: Expression
    location: SourceLocation
    export_abi: str | None = None


@dataclass(frozen=True, slots=True)
class ExternalGlobalDeclaration:
    abi: str
    name: str
    type_syntax: TypeSyntax
    location: SourceLocation


GlobalDeclaration: TypeAlias = GlobalVariableDeclaration | ExternalGlobalDeclaration


@dataclass(frozen=True, slots=True)
class VolatileStoreStatement:
    pointer: Expression
    value: Expression
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class AtomicStoreStatement:
    pointer: Expression
    value: Expression
    order: MemoryOrder
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class FenceStatement:
    kind: FenceKind
    order: MemoryOrder
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class BlockStatement:
    body: Block
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class IfStatement:
    condition: Expression
    then_body: Block
    else_body: Block | None
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class WhileStatement:
    condition: Expression
    body: Block
    location: SourceLocation


ForUpdate: TypeAlias = (
    AssignmentStatement | ExpressionStatement | VolatileStoreStatement
    | AtomicStoreStatement | FenceStatement
)
ForInitializer: TypeAlias = ForUpdate | VariableDeclaration | ConstantDeclaration


@dataclass(frozen=True, slots=True)
class ForStatement:
    """A scoped initializer and a condition/body/update loop."""

    initializer: ForInitializer | None
    condition: Expression | None
    update: ForUpdate | None
    body: Block
    location: SourceLocation


Statement: TypeAlias = (
    AssignmentStatement
    | BlockStatement
    | BreakStatement
    | ContinueStatement
    | ExpressionStatement
    | IfStatement
    | WhileStatement
    | ForStatement
    | VariableDeclaration
    | ConstantDeclaration
    | VolatileStoreStatement
    | AtomicStoreStatement
    | FenceStatement
    | ReturnStatement
)


@dataclass(frozen=True, slots=True)
class Block:
    statements: tuple[Statement, ...]


@dataclass(frozen=True, slots=True)
class Parameter:
    name: str
    type_syntax: TypeSyntax
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class Function:
    name: str
    return_type_syntax: TypeSyntax
    parameters: tuple[Parameter, ...]
    body: Block
    location: SourceLocation
    export_abi: str | None = None


@dataclass(frozen=True, slots=True)
class ExternalFunctionDeclaration:
    abi: str
    name: str
    return_type_syntax: TypeSyntax
    parameters: tuple[Parameter, ...]
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class EnumDeclaration:
    name: str
    members: tuple[str, ...]
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class AliasDeclaration:
    name: str
    target: TypeSyntax
    location: SourceLocation


@dataclass(frozen=True, slots=True)
class Program:
    functions: tuple[Function | ExternalFunctionDeclaration, ...]
    structs: tuple[StructDefinition, ...] = ()
    globals: tuple[GlobalDeclaration, ...] = ()
    constants: tuple[ConstantDeclaration, ...] = ()
    aliases: tuple[AliasDeclaration, ...] = ()
    enums: tuple[EnumDeclaration, ...] = ()
