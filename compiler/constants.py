"""Evaluate typed scalar expressions required at compile time."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from compiler.ast import (
    BinaryExpression,
    BinaryOperator,
    BooleanLiteral,
    CallExpression,
    ConversionExpression,
    ConversionOperator,
    Expression,
    IntegerLiteral,
    LayoutOperator,
    LayoutQueryExpression,
    NameExpression,
    TypeSyntax,
    UnaryExpression,
    UnaryOperator,
)
from compiler.types import BOOL, BoolType, IntegerType, Type


class ConstantContext(Protocol):
    """Type and layout information needed during constant evaluation."""

    def type_of(self, expression: Expression) -> Type: ...

    def resolve(self, type_syntax: TypeSyntax) -> Type: ...

    def size_of(self, type_: Type) -> int: ...

    def alignment_of(self, type_: Type) -> int: ...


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


class ConstantEvaluationError(ValueError):
    """Raised when an expression cannot produce a compile-time scalar value."""

    def __init__(self, expression: Expression, message: str) -> None:
        self.expression = expression
        super().__init__(message)


def evaluate_scalar_constant(
    expression: Expression,
    context: ConstantContext,
) -> ScalarConstant:
    """Evaluate an already type-checked scalar expression."""

    _validate_constant_expression(expression)
    return _evaluate_scalar_constant(expression, context)


def _evaluate_scalar_constant(
    expression: Expression,
    context: ConstantContext,
) -> ScalarConstant:
    result_type = _scalar_type(expression, context)

    if isinstance(expression, IntegerLiteral):
        return ScalarConstant.from_value(result_type, expression.value)
    if isinstance(expression, BooleanLiteral):
        return ScalarConstant.from_value(result_type, expression.value)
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


def _validate_constant_expression(expression: Expression) -> None:
    if isinstance(expression, IntegerLiteral | BooleanLiteral | LayoutQueryExpression):
        return
    if isinstance(expression, UnaryExpression):
        if expression.operator in {
            UnaryOperator.ADDRESS_OF,
            UnaryOperator.DEREFERENCE,
        }:
            raise ConstantEvaluationError(
                expression,
                "memory access is not allowed in a constant expression",
            )
        _validate_constant_expression(expression.operand)
        return
    if isinstance(expression, ConversionExpression):
        if expression.operator not in {
            ConversionOperator.BITCAST,
            ConversionOperator.WIDEN,
            ConversionOperator.TRUNCATE,
        }:
            raise ConstantEvaluationError(
                expression,
                "pointer/address conversions are not allowed in a constant expression",
            )
        _validate_constant_expression(expression.operand)
        return
    if isinstance(expression, BinaryExpression):
        _validate_constant_expression(expression.left)
        _validate_constant_expression(expression.right)
        return
    if isinstance(expression, NameExpression):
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
