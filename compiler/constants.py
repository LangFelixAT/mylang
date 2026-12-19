"""Evaluate typed scalar expressions required at compile time."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol, TypeAlias

from compiler.ast import (
    CharacterLiteral,
    StringLiteral,
    BinaryExpression,
    BinaryOperator,
    BooleanLiteral,
    CallExpression,
    FunctionReference,
    ConversionExpression,
    ConversionOperator,
    Expression,
    FieldAccessExpression,
    IndexExpression,
    IntegerLiteral,
    LayoutOperator,
    LayoutQueryExpression,
    LengthExpression,
    NameExpression,
    ArrayLiteralExpression,
    StructLiteralExpression,
    TypeSyntax,
    UnaryExpression,
    UnaryOperator,
)
from compiler.types import (
    U8,
    BOOL,
    ArrayType,
    BoolType,
    IntegerType,
    PointerType,
    FunctionType,
    StructLayout,
    StructType,
    Type,
)


class ConstantContext(Protocol):
    """Type and layout information needed during constant evaluation."""

    def type_of(self, expression: Expression) -> Type: ...

    def resolve(self, type_syntax: TypeSyntax) -> Type: ...

    def size_of(self, type_: Type) -> int: ...

    def alignment_of(self, type_: Type) -> int: ...

    def layout_of(self, type_: StructType) -> StructLayout: ...

    def is_global_reference(self, expression: NameExpression) -> bool: ...

    def constant_reference(self, expression: NameExpression) -> ScalarConstant | None: ...

    def literal_symbol(self, expression: StringLiteral) -> str: ...


@dataclass(frozen=True, slots=True)
class ScalarConstant:
    """A typed scalar value stored as its exact representation bits."""

    type: IntegerType | BoolType
    bits: int

    def __post_init__(self) -> None:
        width = _type_width(self.type)
        if not 0 <= self.bits < 1 << width:
            raise ValueError(f"constant bits do not fit in {width} bits")
        if isinstance(self.type, BoolType) and self.bits not in {0, 1}:
            raise ValueError("Boolean constant must have bit value zero or one")

    @classmethod
    def from_value(
        cls,
        type_: IntegerType | BoolType,
        value: int | bool,
    ) -> ScalarConstant:
        """Create a constant by wrapping an integer to its declared width."""

        if isinstance(type_, BoolType):
            return cls(type=type_, bits=int(bool(value)))
        return cls(type=type_, bits=int(value) & ((1 << type_.width) - 1))

    @property
    def value(self) -> int | bool:
        """Return the language value represented by these bits."""

        if isinstance(self.type, BoolType):
            return bool(self.bits)
        if self.type.signed and self.bits >= 1 << (self.type.width - 1):
            return self.bits - (1 << self.type.width)
        return self.bits


@dataclass(frozen=True, slots=True)
class AddressConstant:
    """An absolute or symbol-relative 64-bit address representation."""

    type: PointerType | IntegerType | FunctionType
    symbol: str | None
    addend: int

    def __post_init__(self) -> None:
        if isinstance(self.type, IntegerType) and self.type.width != 64:
            raise ValueError("address-valued integer constant must be 64 bits wide")
        if not 0 <= self.addend < 1 << 64:
            raise ValueError("address constant addend must fit in 64 bits")


@dataclass(frozen=True, slots=True)
class StaticRelocation:
    """One linker-resolved eight-byte address within a static image."""

    offset: int
    symbol: str
    addend: int


@dataclass(frozen=True, slots=True)
class StaticImage:
    """Raw initialized bytes plus symbolic addresses to be fixed by the linker."""

    data: bytes
    relocations: tuple[StaticRelocation, ...] = ()


@dataclass(frozen=True, slots=True)
class ArrayConstant:
    """A recursively typed sequence of compile-time element values."""

    type: ArrayType
    elements: tuple[ConstantValue, ...]

    def __post_init__(self) -> None:
        if len(self.elements) != self.type.length:
            raise ValueError("array constant element count does not match its type")


@dataclass(frozen=True, slots=True)
class ConstantField:
    """One named field value within a structure constant."""

    name: str
    value: ConstantValue


@dataclass(frozen=True, slots=True)
class StructConstant:
    """A nominal structure value ordered by its resolved layout."""

    type: StructType
    fields: tuple[ConstantField, ...]


ConstantValue: TypeAlias = (
    ScalarConstant | AddressConstant | ArrayConstant | StructConstant
)


class ConstantEvaluationError(ValueError):
    """Raised when an expression cannot produce a compile-time scalar value."""

    def __init__(self, expression: Expression, message: str) -> None:
        self.expression = expression
        super().__init__(message)


def evaluate_constant(
    expression: Expression,
    context: ConstantContext,
) -> ConstantValue:
    """Evaluate an already type-checked constant expression."""

    _validate_constant_expression(expression, context)
    return _evaluate_constant(expression, context)


def constant_image(
    constant: ConstantValue,
    context: ConstantContext,
) -> StaticImage:
    """Serialize a constant while retaining symbolic linker relocations."""

    if isinstance(constant, ScalarConstant):
        byte_count = (
            constant.type.width // 8 if isinstance(constant.type, IntegerType) else 1
        )
        return StaticImage(constant.bits.to_bytes(byte_count, byteorder="little"))
    if isinstance(constant, AddressConstant):
        if constant.symbol is None:
            return StaticImage(constant.addend.to_bytes(8, byteorder="little"))
        return StaticImage(
            bytes(8),
            (StaticRelocation(0, constant.symbol, constant.addend),),
        )
    if isinstance(constant, ArrayConstant):
        return _concatenate_images(
            constant_image(element, context) for element in constant.elements
        )
    if isinstance(constant, StructConstant):
        layout = context.layout_of(constant.type)
        data = bytearray(layout.size)
        relocations: list[StaticRelocation] = []
        constant_fields = {field.name: field.value for field in constant.fields}
        for field in layout.fields:
            field_image = constant_image(constant_fields[field.name], context)
            end = field.offset + len(field_image.data)
            data[field.offset : end] = field_image.data
            relocations.extend(
                StaticRelocation(
                    field.offset + relocation.offset,
                    relocation.symbol,
                    relocation.addend,
                )
                for relocation in field_image.relocations
            )
        return StaticImage(bytes(data), tuple(relocations))
    raise TypeError(f"unsupported constant: {type(constant).__name__}")


def constant_bytes(
    constant: ConstantValue,
    context: ConstantContext,
) -> bytes:
    """Serialize a constant to its exact little-endian memory representation."""

    image = constant_image(constant, context)
    if image.relocations:
        raise ValueError("constant contains symbolic addresses")
    return image.data


def _concatenate_images(images: Iterable[StaticImage]) -> StaticImage:
    data = bytearray()
    relocations: list[StaticRelocation] = []
    for image in images:
        base = len(data)
        data.extend(image.data)
        relocations.extend(
            StaticRelocation(
                base + relocation.offset,
                relocation.symbol,
                relocation.addend,
            )
            for relocation in image.relocations
        )
    return StaticImage(bytes(data), tuple(relocations))


def _evaluate_constant(
    expression: Expression,
    context: ConstantContext,
) -> ConstantValue:
    if isinstance(expression, FunctionReference):
        signature = context.type_of(expression)
        assert isinstance(signature, FunctionType)
        return AddressConstant(signature, expression.name, 0)
    if isinstance(expression, StringLiteral):
        return ArrayConstant(
            ArrayType(len(expression.value), U8),
            tuple(ScalarConstant.from_value(U8, byte) for byte in expression.value),
        )
    if isinstance(expression, ArrayLiteralExpression):
        array_type = context.type_of(expression)
        if not isinstance(array_type, ArrayType):
            raise TypeError("array literal must have an array type")
        if expression.repeat_count is not None:
            if len(expression.elements) != 1:
                raise TypeError("array repetition must contain one element")
            element = _evaluate_constant(expression.elements[0], context)
            return ArrayConstant(array_type, (element,) * array_type.length)
        return ArrayConstant(
            array_type,
            tuple(
                _evaluate_constant(element, context) for element in expression.elements
            ),
        )
    if isinstance(expression, StructLiteralExpression):
        struct_type = context.type_of(expression)
        if not isinstance(struct_type, StructType):
            raise TypeError("struct literal must have a struct type")
        initializers = {
            initializer.name: initializer.expression
            for initializer in expression.fields
        }
        return StructConstant(
            struct_type,
            tuple(
                ConstantField(
                    field.name,
                    _evaluate_constant(initializers[field.name], context),
                )
                for field in context.layout_of(struct_type).fields
            ),
        )
    if (
        isinstance(expression, UnaryExpression)
        and expression.operator is UnaryOperator.ADDRESS_OF
    ):
        result_type = context.type_of(expression)
        if not isinstance(result_type, PointerType):
            raise TypeError("address-of must have a pointer type")
        symbol, addend = _evaluate_static_place(expression.operand, context)
        return AddressConstant(result_type, symbol, addend)
    if isinstance(expression, ConversionExpression) and expression.operator in {
        ConversionOperator.TO_ADDRESS,
        ConversionOperator.FROM_ADDRESS,
        ConversionOperator.PTRCAST,
    }:
        return _evaluate_address_conversion(expression, context)
    if (
        isinstance(expression, BinaryExpression)
        and expression.operator in {BinaryOperator.ADD, BinaryOperator.SUBTRACT}
        and isinstance(context.type_of(expression.left), PointerType)
    ):
        pointer = _evaluate_constant(expression.left, context)
        offset = _evaluate_scalar_constant(expression.right, context)
        if not isinstance(pointer, AddressConstant):
            raise TypeError("constant pointer arithmetic requires an address")
        pointer_type = context.type_of(expression.left)
        if not isinstance(pointer_type, PointerType):
            raise TypeError("constant pointer arithmetic requires a pointer")
        displacement = _integer_value(offset) * context.size_of(pointer_type.pointee)
        if expression.operator is BinaryOperator.SUBTRACT:
            displacement = -displacement
        return AddressConstant(
            pointer.type,
            pointer.symbol,
            (pointer.addend + displacement) & ((1 << 64) - 1),
        )
    return _evaluate_scalar_constant(expression, context)


def _evaluate_address_conversion(
    expression: ConversionExpression,
    context: ConstantContext,
) -> ScalarConstant | AddressConstant:
    result_type = context.type_of(expression)
    operand = _evaluate_constant(expression.operand, context)
    if expression.operator is ConversionOperator.FROM_ADDRESS:
        if isinstance(operand, ScalarConstant):
            return AddressConstant(result_type, None, operand.bits)
        if isinstance(operand, AddressConstant):
            return AddressConstant(result_type, operand.symbol, operand.addend)
    if (
        expression.operator is ConversionOperator.TO_ADDRESS
        and isinstance(operand, AddressConstant)
        and operand.symbol is None
    ):
        if not isinstance(result_type, IntegerType):
            raise TypeError("to_address must produce an integer")
        return ScalarConstant.from_value(result_type, operand.addend)
    if expression.operator in {
        ConversionOperator.TO_ADDRESS,
        ConversionOperator.PTRCAST,
    } and isinstance(operand, AddressConstant):
        return AddressConstant(result_type, operand.symbol, operand.addend)
    raise TypeError("invalid constant pointer/address conversion")


def _evaluate_static_place(
    expression: Expression,
    context: ConstantContext,
) -> tuple[str, int]:
    if isinstance(expression, StringLiteral):
        return context.literal_symbol(expression), 0
    if isinstance(expression, NameExpression):
        if not context.is_global_reference(expression):
            raise ConstantEvaluationError(
                expression,
                "static address must be rooted in a global variable",
            )
        return expression.name, 0
    if isinstance(expression, FieldAccessExpression):
        symbol, addend = _evaluate_static_place(expression.base, context)
        base_type = context.type_of(expression.base)
        if not isinstance(base_type, StructType):
            raise TypeError("static field base must have a struct type")
        field = context.layout_of(base_type).field(expression.field)
        if field is None:
            raise TypeError(f"unknown struct field: {expression.field}")
        return symbol, (addend + field.offset) & ((1 << 64) - 1)
    if isinstance(expression, IndexExpression):
        base_type = context.type_of(expression.base)
        if not isinstance(base_type, ArrayType):
            raise ConstantEvaluationError(
                expression,
                "static address must be rooted in a global array or struct",
            )
        symbol, addend = _evaluate_static_place(expression.base, context)
        index = _evaluate_scalar_constant(expression.index, context)
        index_value = _integer_value(index)
        if index_value >= base_type.length:
            raise ConstantEvaluationError(
                expression.index,
                f"array index {index_value} is outside the static array",
            )
        return (
            symbol,
            (addend + index_value * context.size_of(base_type.element_type))
            & ((1 << 64) - 1),
        )
    raise ConstantEvaluationError(
        expression,
        "static address must be rooted in a global variable",
    )


def _evaluate_scalar_constant(
    expression: Expression,
    context: ConstantContext,
) -> ScalarConstant:
    result_type = _scalar_type(expression, context)

    if isinstance(expression, IntegerLiteral | CharacterLiteral):
        return ScalarConstant.from_value(result_type, expression.value)
    if (
        isinstance(expression, IndexExpression)
        and isinstance(expression.base, StringLiteral)
    ):
        index = _integer_value(_evaluate_scalar_constant(expression.index, context))
        if index >= len(expression.base.value):
            raise ConstantEvaluationError(
                expression.index, "literal array index is out of bounds",
            )
        return ScalarConstant.from_value(result_type, expression.base.value[index])
    if isinstance(expression, BooleanLiteral):
        return ScalarConstant.from_value(result_type, expression.value)
    if isinstance(expression, LengthExpression):
        array = context.type_of(expression.operand)
        assert isinstance(array, ArrayType)
        return ScalarConstant.from_value(result_type, array.length)
    if isinstance(expression, LayoutQueryExpression):
        queried_type = context.resolve(expression.type_syntax)
        value = (
            context.size_of(queried_type)
            if expression.operator is LayoutOperator.SIZEOF
            else context.alignment_of(queried_type)
        )
        return ScalarConstant.from_value(result_type, value)
    if isinstance(expression, UnaryExpression):
        if expression.operator in {
            UnaryOperator.ADDRESS_OF,
            UnaryOperator.DEREFERENCE,
        }:
            raise ConstantEvaluationError(
                expression,
                "memory access is not allowed in a constant expression",
            )
        operand = _evaluate_scalar_constant(expression.operand, context)
        if expression.operator is UnaryOperator.NEGATE:
            return ScalarConstant.from_value(result_type, -_integer_value(operand))
        if expression.operator is UnaryOperator.BITWISE_NOT:
            return ScalarConstant.from_value(result_type, ~operand.bits)
        if expression.operator is UnaryOperator.LOGICAL_NOT:
            return ScalarConstant.from_value(result_type, not _boolean_value(operand))
        raise TypeError(f"unsupported unary operator: {expression.operator}")
    if isinstance(expression, ConversionExpression):
        if expression.operator in {
            ConversionOperator.TO_ADDRESS,
            ConversionOperator.FROM_ADDRESS,
            ConversionOperator.PTRCAST,
        }:
            converted = _evaluate_address_conversion(expression, context)
            if isinstance(converted, ScalarConstant):
                return converted
            raise ConstantEvaluationError(
                expression,
                "a symbolic address cannot be used by this scalar constant operation",
            )
        if expression.operator not in {
            ConversionOperator.BITCAST,
            ConversionOperator.WIDEN,
            ConversionOperator.TRUNCATE,
        }:
            raise ConstantEvaluationError(
                expression,
                "pointer/address conversions are not allowed in a constant expression",
            )
        operand = _evaluate_scalar_constant(expression.operand, context)
        if expression.operator in {
            ConversionOperator.BITCAST,
            ConversionOperator.TRUNCATE,
        }:
            return ScalarConstant.from_value(result_type, operand.bits)
        return ScalarConstant.from_value(result_type, _integer_value(operand))
    if isinstance(expression, BinaryExpression):
        return _evaluate_binary(expression, result_type, context)
    if isinstance(expression, NameExpression):
        value = context.constant_reference(expression)
        if value is not None:
            return value
        raise ConstantEvaluationError(
            expression,
            "variable references are not allowed in a constant expression",
        )
    if isinstance(expression, CallExpression):
        raise ConstantEvaluationError(
            expression,
            "function calls are not allowed in a constant expression",
        )
    raise ConstantEvaluationError(
        expression,
        f"{type(expression).__name__} is not allowed in a constant expression",
    )


def _validate_constant_expression(
    expression: Expression,
    context: ConstantContext,
) -> None:
    if isinstance(expression, LengthExpression):
        if not isinstance(context.type_of(expression.operand), ArrayType):
            raise ConstantEvaluationError(
                expression, "slice length is a runtime value",
            )
        return
    if isinstance(
        expression,
        IntegerLiteral | CharacterLiteral | StringLiteral
        | BooleanLiteral | LayoutQueryExpression | FunctionReference,
    ):
        return
    if (
        isinstance(expression, IndexExpression)
        and isinstance(expression.base, StringLiteral)
    ):
        _validate_constant_expression(expression.index, context)
        return
    if isinstance(expression, UnaryExpression):
        if expression.operator is UnaryOperator.ADDRESS_OF:
            _validate_static_place(expression.operand, context)
            return
        if expression.operator is UnaryOperator.DEREFERENCE:
            raise ConstantEvaluationError(
                expression,
                "memory access is not allowed in a constant expression",
            )
        _validate_constant_expression(expression.operand, context)
        return
    if isinstance(expression, ArrayLiteralExpression):
        for element in expression.elements:
            _validate_constant_expression(element, context)
        return
    if isinstance(expression, StructLiteralExpression):
        for initializer in expression.fields:
            _validate_constant_expression(initializer.expression, context)
        return
    if isinstance(expression, ConversionExpression):
        if expression.operator in {
            ConversionOperator.TO_ADDRESS,
            ConversionOperator.FROM_ADDRESS,
            ConversionOperator.PTRCAST,
        }:
            _validate_constant_expression(expression.operand, context)
            return
        if expression.operator not in {
            ConversionOperator.BITCAST,
            ConversionOperator.WIDEN,
            ConversionOperator.TRUNCATE,
        }:
            raise ConstantEvaluationError(
                expression,
                "pointer/address conversions are not allowed in a constant expression",
            )
        _validate_constant_expression(expression.operand, context)
        return
    if isinstance(expression, BinaryExpression):
        if expression.operator in {
            BinaryOperator.EQUAL,
            BinaryOperator.NOT_EQUAL,
        } and isinstance(context.type_of(expression.left), PointerType):
            raise ConstantEvaluationError(
                expression,
                "pointer equality is not allowed in a constant expression",
            )
        _validate_constant_expression(expression.left, context)
        _validate_constant_expression(expression.right, context)
        return
    if isinstance(expression, NameExpression):
        if context.constant_reference(expression) is not None:
            return
        raise ConstantEvaluationError(
            expression,
            "variable references are not allowed in a constant expression",
        )
    if isinstance(expression, CallExpression):
        raise ConstantEvaluationError(
            expression,
            "function calls are not allowed in a constant expression",
        )
    raise ConstantEvaluationError(
        expression,
        f"{type(expression).__name__} is not allowed in a constant expression",
    )


def _validate_static_place(
    expression: Expression,
    context: ConstantContext,
) -> None:
    if isinstance(expression, StringLiteral):
        return
    if isinstance(expression, NameExpression):
        if not context.is_global_reference(expression):
            raise ConstantEvaluationError(
                expression,
                "static address must be rooted in a global variable",
            )
        return
    if isinstance(expression, FieldAccessExpression):
        _validate_static_place(expression.base, context)
        return
    if isinstance(expression, IndexExpression):
        if not isinstance(context.type_of(expression.base), ArrayType):
            raise ConstantEvaluationError(
                expression,
                "static address must be rooted in a global array or struct",
            )
        _validate_static_place(expression.base, context)
        _validate_constant_expression(expression.index, context)
        return
    raise ConstantEvaluationError(
        expression,
        "static address must be rooted in a global variable",
    )


def _evaluate_binary(
    expression: BinaryExpression,
    result_type: IntegerType | BoolType,
    context: ConstantContext,
) -> ScalarConstant:
    left = _evaluate_scalar_constant(expression.left, context)
    if expression.operator is BinaryOperator.LOGICAL_AND:
        if not _boolean_value(left):
            return ScalarConstant.from_value(BOOL, False)
        right = _evaluate_scalar_constant(expression.right, context)
        return ScalarConstant.from_value(BOOL, _boolean_value(right))
    if expression.operator is BinaryOperator.LOGICAL_OR:
        if _boolean_value(left):
            return ScalarConstant.from_value(BOOL, True)
        right = _evaluate_scalar_constant(expression.right, context)
        return ScalarConstant.from_value(BOOL, _boolean_value(right))

    right = _evaluate_scalar_constant(expression.right, context)
    operator = expression.operator

    if operator is BinaryOperator.ADD:
        return ScalarConstant.from_value(
            result_type,
            _integer_value(left) + _integer_value(right),
        )
    if operator is BinaryOperator.SUBTRACT:
        return ScalarConstant.from_value(
            result_type,
            _integer_value(left) - _integer_value(right),
        )
    if operator is BinaryOperator.MULTIPLY:
        return ScalarConstant.from_value(
            result_type,
            _integer_value(left) * _integer_value(right),
        )
    if operator in {BinaryOperator.DIVIDE, BinaryOperator.REMAINDER}:
        quotient, remainder = _divide(expression, left, right)
        value = quotient if operator is BinaryOperator.DIVIDE else remainder
        return ScalarConstant.from_value(result_type, value)
    if operator is BinaryOperator.BITWISE_AND:
        return ScalarConstant.from_value(result_type, left.bits & right.bits)
    if operator is BinaryOperator.BITWISE_XOR:
        return ScalarConstant.from_value(result_type, left.bits ^ right.bits)
    if operator is BinaryOperator.BITWISE_OR:
        return ScalarConstant.from_value(result_type, left.bits | right.bits)
    if operator is BinaryOperator.SHIFT_LEFT:
        count = _integer_value(right)
        value = 0 if count >= _type_width(left.type) else left.bits << count
        return ScalarConstant.from_value(result_type, value)
    if operator is BinaryOperator.SHIFT_RIGHT:
        count = _integer_value(right)
        left_value = _integer_value(left)
        if count >= _type_width(left.type):
            value = -1 if _is_signed_negative(left) else 0
        else:
            value = left_value >> count
        return ScalarConstant.from_value(result_type, value)

    if operator in {
        BinaryOperator.LESS,
        BinaryOperator.LESS_EQUAL,
        BinaryOperator.GREATER,
        BinaryOperator.GREATER_EQUAL,
    }:
        left_value = _integer_value(left)
        right_value = _integer_value(right)
        comparisons = {
            BinaryOperator.LESS: left_value < right_value,
            BinaryOperator.LESS_EQUAL: left_value <= right_value,
            BinaryOperator.GREATER: left_value > right_value,
            BinaryOperator.GREATER_EQUAL: left_value >= right_value,
        }
        return ScalarConstant.from_value(BOOL, comparisons[operator])
    if operator in {BinaryOperator.EQUAL, BinaryOperator.NOT_EQUAL}:
        equal = left.type == right.type and left.bits == right.bits
        value = equal if operator is BinaryOperator.EQUAL else not equal
        return ScalarConstant.from_value(BOOL, value)
    raise TypeError(f"unsupported binary operator: {operator}")


def _divide(
    expression: BinaryExpression,
    left: ScalarConstant,
    right: ScalarConstant,
) -> tuple[int, int]:
    divisor = _integer_value(right)
    if divisor == 0:
        raise ConstantEvaluationError(
            expression,
            "division by zero would trap during constant evaluation",
        )
    dividend = _integer_value(left)
    quotient = abs(dividend) // abs(divisor)
    if (dividend < 0) != (divisor < 0):
        quotient = -quotient
    remainder = dividend - quotient * divisor
    return quotient, remainder


def _scalar_type(
    expression: Expression,
    context: ConstantContext,
) -> IntegerType | BoolType:
    type_ = context.type_of(expression)
    if not isinstance(type_, IntegerType | BoolType):
        raise ConstantEvaluationError(
            expression,
            "constant expression must produce an integer or Boolean value",
        )
    return type_


def _type_width(type_: IntegerType | BoolType) -> int:
    return type_.width if isinstance(type_, IntegerType) else 1


def _integer_value(constant: ScalarConstant) -> int:
    if not isinstance(constant.type, IntegerType):
        raise TypeError("expected an integer constant")
    value = constant.value
    if isinstance(value, bool):
        raise TypeError("expected an integer value")
    return value


def _boolean_value(constant: ScalarConstant) -> bool:
    if not isinstance(constant.type, BoolType):
        raise TypeError("expected a Boolean constant")
    value = constant.value
    if not isinstance(value, bool):
        raise TypeError("expected a Boolean value")
    return value


def _is_signed_negative(constant: ScalarConstant) -> bool:
    return (
        isinstance(constant.type, IntegerType)
        and constant.type.signed
        and (_integer_value(constant) < 0)
    )
