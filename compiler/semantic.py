"""Validate meaning that cannot be checked by the parser alone."""

from dataclasses import dataclass
from enum import Enum, auto

from compiler.integer_types import (
    INTEGER_MAXIMUMS,
    INTEGER_MINIMUMS,
    INTEGER_TYPES,
    INTEGER_WIDTHS,
)

from compiler.ast import (
    AssignmentStatement,
    BinaryExpression,
    BinaryOperator,
    Block,
    BlockStatement,
    BooleanLiteral,
    BreakStatement,
    CallExpression,
    ContinueStatement,
    ConversionExpression,
    ConversionOperator,
    Expression,
    ExpressionStatement,
    Function,
    IfStatement,
    IntegerLiteral,
    NameExpression,
    Program,
    ReturnStatement,
    SourceLocation,
    UnaryExpression,
    UnaryOperator,
    VariableDeclaration,
    WhileStatement,
)


class SemanticError(ValueError):
    """Raised when a syntactically valid program has invalid meaning."""


@dataclass(frozen=True, slots=True)
class Analysis:
    """Resolved type information produced by semantic analysis."""

    _functions: dict[str, Function]
    _expression_types: dict[int, str]

    def type_of(self, expression: Expression) -> str:
        """Return the concrete type resolved for an expression."""
        return self._expression_types[id(expression)]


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


def analyze(program: Program) -> Analysis:
    """Validate names and types in a complete program."""

    functions: dict[str, Function] = {}
    for function in program.functions:
        if function.name in functions:
            location = function.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"duplicate function {function.name!r}"
            )
        if function.name == "main" and function.parameters:
            location = function.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                "main function cannot have parameters"
            )
        if function.name == "main" and function.return_type != "i64":
            location = function.location
            raise SemanticError(
                f"{location.line}:{location.column}: main function must return 'i64'"
            )
        functions[function.name] = function

    if "main" not in functions:
        raise SemanticError("program must define a 'main' function")

    analysis = Analysis(_functions=functions, _expression_types={})
    for function in program.functions:
        _analyze_function(function, analysis)
    return analysis


def _analyze_function(
    function: Function,
    analysis: Analysis,
) -> None:
    scopes: list[dict[str, str]] = [{}]
    for parameter in function.parameters:
        if parameter.name in scopes[-1]:
            location = parameter.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"duplicate parameter {parameter.name!r}"
            )
        scopes[-1][parameter.name] = parameter.type_name
    for statement in function.body.statements:
        if isinstance(statement, VariableDeclaration):
            _analyze_variable_declaration(statement, scopes, analysis)
            continue
        if isinstance(statement, AssignmentStatement):
            _analyze_assignment(statement, scopes, analysis)
            continue
        if isinstance(statement, ExpressionStatement):
            _analyze_expression_statement(statement, scopes, analysis)
            continue
        if isinstance(statement, BlockStatement):
            _analyze_control_flow_block(
                statement.body,
                scopes,
                analysis,
                function.return_type,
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
                function.return_type,
                loop_depth=0,
            )
            continue
        if isinstance(statement, WhileStatement):
            _analyze_while_statement(
                statement,
                scopes,
                analysis,
                function.return_type,
                loop_depth=0,
            )
            continue
        if isinstance(statement, ReturnStatement):
            _analyze_return_statement(
                statement,
                function.return_type,
                scopes,
                analysis,
            )
            continue
        raise TypeError(f"unsupported statement: {type(statement).__name__}")

    if _FlowOutcome.FALLTHROUGH in _block_outcomes(function.body):
        location = function.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"function {function.name!r} may exit without "
            f"returning {function.return_type!r}"
        )


def _block_outcomes(block: Block) -> set[_FlowOutcome]:
    outcomes = {_FlowOutcome.FALLTHROUGH}
    for statement in block.statements:
        if _FlowOutcome.FALLTHROUGH not in outcomes:
            break
        outcomes.remove(_FlowOutcome.FALLTHROUGH)
        outcomes.update(_statement_outcomes(statement))
    return outcomes


def _statement_outcomes(statement: object) -> set[_FlowOutcome]:
    if isinstance(statement, BlockStatement):
        return _block_outcomes(statement.body)
    if isinstance(statement, ReturnStatement):
        return {_FlowOutcome.RETURN}
    if isinstance(statement, BreakStatement):
        return {_FlowOutcome.BREAK}
    if isinstance(statement, ContinueStatement):
        return {_FlowOutcome.CONTINUE}
    if isinstance(statement, IfStatement):
        if isinstance(statement.condition, BooleanLiteral):
            if statement.condition.value:
                return _block_outcomes(statement.then_body)
            if statement.else_body is None:
                return {_FlowOutcome.FALLTHROUGH}
            return _block_outcomes(statement.else_body)
        outcomes = _block_outcomes(statement.then_body)
        if statement.else_body is None:
            outcomes.add(_FlowOutcome.FALLTHROUGH)
        else:
            outcomes.update(_block_outcomes(statement.else_body))
        return outcomes
    if isinstance(statement, WhileStatement):
        body_outcomes = _block_outcomes(statement.body)
        outcomes = set()
        if not (
            isinstance(statement.condition, BooleanLiteral)
            and statement.condition.value
        ):
            outcomes.add(_FlowOutcome.FALLTHROUGH)
        if _FlowOutcome.BREAK in body_outcomes:
            outcomes.add(_FlowOutcome.FALLTHROUGH)
        if _FlowOutcome.RETURN in body_outcomes:
            outcomes.add(_FlowOutcome.RETURN)
        return outcomes
    return {_FlowOutcome.FALLTHROUGH}


def _analyze_variable_declaration(
    statement: VariableDeclaration,
    scopes: list[dict[str, str]],
    analysis: Analysis,
) -> None:
    current_scope = scopes[-1]
    if statement.name in current_scope:
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: duplicate variable {statement.name!r}"
        )
    initializer_type = _analyze_expression(
        statement.initializer,
        scopes,
        analysis,
        statement.location,
        expected_type=statement.type_name,
    )
    if initializer_type != statement.type_name:
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"cannot initialize variable {statement.name!r} "
            f"of type {statement.type_name!r} "
            f"with {initializer_type!r}"
        )
    current_scope[statement.name] = statement.type_name


def _analyze_return_statement(
    statement: ReturnStatement,
    return_type: str,
    scopes: list[dict[str, str]],
    analysis: Analysis,
) -> None:
    expression_type = _analyze_expression(
        statement.expression,
        scopes,
        analysis,
        statement.location,
        expected_type=return_type,
    )
    if expression_type != return_type:
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"cannot return {expression_type!r} "
            f"from a function returning {return_type!r}"
        )


def _analyze_expression_statement(
    statement: ExpressionStatement,
    scopes: list[dict[str, str]],
    analysis: Analysis,
) -> None:
    if not isinstance(statement.expression, CallExpression):
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            "only function calls can be used as expression statements"
        )
    _analyze_expression(
        statement.expression,
        scopes,
        analysis,
        statement.location,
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


def _analyze_place(
    expression: Expression,
    scopes: list[dict[str, str]],
    analysis: Analysis,
    error_location: SourceLocation,
) -> str:
    if isinstance(expression, NameExpression):
        variable_type = _lookup_name(expression.name, scopes)
        if variable_type is None:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown variable {expression.name!r}"
            )
        return _record_expression_type(analysis, expression, variable_type)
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
        return place_type
    location = expression.location or error_location
    raise SemanticError(
        f"{location.line}:{location.column}: "
        "assignment target must be an assignable storage location"
    )


def _analyze_assignment(
    statement: AssignmentStatement,
    scopes: list[dict[str, str]],
    analysis: Analysis,
) -> None:
    target_type = _analyze_place(
        statement.target,
        scopes,
        analysis,
        statement.location,
    )
    expression_type = _analyze_expression(
        statement.expression,
        scopes,
        analysis,
        statement.location,
        expected_type=target_type,
    )
    if expression_type != target_type:
        location = statement.location
        if isinstance(statement.target, NameExpression):
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"cannot assign {expression_type!r} "
                f"to variable {statement.target.name!r} "
                f"of type {target_type!r}"
            )
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"cannot assign {expression_type!r} "
            f"to storage of type {target_type!r}"
        )


def _analyze_control_flow_block(
    block: Block,
    scopes: list[dict[str, str]],
    analysis: Analysis,
    return_type: str,
    loop_depth: int,
) -> None:
    scopes.append({})
    try:
        for statement in block.statements:
            if isinstance(statement, VariableDeclaration):
                _analyze_variable_declaration(statement, scopes, analysis)
                continue
            if isinstance(statement, AssignmentStatement):
                _analyze_assignment(statement, scopes, analysis)
                continue
            if isinstance(statement, ExpressionStatement):
                _analyze_expression_statement(statement, scopes, analysis)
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
        scopes.pop()


def _analyze_if_statement(
    statement: IfStatement,
    scopes: list[dict[str, str]],
    analysis: Analysis,
    return_type: str,
    loop_depth: int,
) -> None:
    condition_type = _analyze_expression(
        statement.condition,
        scopes,
        analysis,
        statement.location,
        expected_type="bool",
    )
    if condition_type != "bool":
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            "if condition must have type 'bool', "
            f"found {condition_type!r}"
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


def _analyze_while_statement(
    statement: WhileStatement,
    scopes: list[dict[str, str]],
    analysis: Analysis,
    return_type: str,
    loop_depth: int,
) -> None:
    condition_type = _analyze_expression(
        statement.condition,
        scopes,
        analysis,
        statement.location,
        expected_type="bool",
    )
    if condition_type != "bool":
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            "while condition must have type 'bool', "
            f"found {condition_type!r}"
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
    scopes: list[dict[str, str]],
    analysis: Analysis,
    error_location: SourceLocation,
    expected_type: str | None = None,
) -> str | _ContextualInteger:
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
            expected_type if expected_type in INTEGER_MAXIMUMS else "i64",
            analysis,
        )

    if isinstance(expression, BooleanLiteral):
        return _record_expression_type(analysis, expression, "bool")

    if isinstance(expression, NameExpression):
        variable_type = _lookup_name(expression.name, scopes)
        if variable_type is None:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown variable {expression.name!r}"
            )
        return _record_expression_type(analysis, expression, variable_type)

    if isinstance(expression, CallExpression):
        if expression.name not in analysis._functions:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown function {expression.name!r}"
            )
        function = analysis._functions[expression.name]
        expected_count = len(function.parameters)
        actual_count = len(expression.arguments)
        if actual_count != expected_count:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"function {expression.name!r} expects "
                f"{expected_count} arguments, found {actual_count}"
            )
        for index, (argument, parameter) in enumerate(
            zip(expression.arguments, function.parameters, strict=True),
            start=1,
        ):
            argument_type = _analyze_expression(
                argument,
                scopes,
                analysis,
                expression.location,
                expected_type=parameter.type_name,
            )
            if argument_type != parameter.type_name:
                location = expression.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"argument {index} to function {expression.name!r} "
                    f"must have type {parameter.type_name!r}, "
                    f"found {argument_type!r}"
                )
        return _record_expression_type(
            analysis,
            expression,
            function.return_type,
        )

    if isinstance(expression, ConversionExpression):
        operator_location = expression.location or error_location
        source_type = _analyze_expression(
            expression.operand,
            scopes,
            analysis,
            error_location,
        )
        if isinstance(source_type, _ContextualInteger):
            source_type = _resolve_contextual_integer(
                source_type,
                "i64",
                analysis,
            )
        if expression.operator is ConversionOperator.BITCAST:
            target_type = expression.target_type
            if (
                source_type not in INTEGER_WIDTHS
                or target_type not in INTEGER_WIDTHS
                or INTEGER_WIDTHS[source_type] != INTEGER_WIDTHS[target_type]
            ):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "bitcast requires source and target integer types "
                    "of the same width, "
                    f"found {source_type!r} and {target_type!r}"
                )
            return _record_expression_type(analysis, expression, target_type)
        if expression.operator is ConversionOperator.WIDEN:
            target_type = expression.target_type
            valid_integer_types = (
                source_type in INTEGER_WIDTHS and target_type in INTEGER_WIDTHS
            )
            target_is_wider = (
                valid_integer_types
                and INTEGER_WIDTHS[target_type] > INTEGER_WIDTHS[source_type]
            )
            target_contains_source = (
                target_is_wider
                and INTEGER_MINIMUMS[target_type] <= INTEGER_MINIMUMS[source_type]
                and INTEGER_MAXIMUMS[target_type] >= INTEGER_MAXIMUMS[source_type]
            )
            if not target_contains_source:
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "widen requires a wider integer target whose range contains "
                    "the source type, "
                    f"found {source_type!r} and {target_type!r}"
                )
            return _record_expression_type(analysis, expression, target_type)
        if expression.operator is ConversionOperator.TRUNCATE:
            target_type = expression.target_type
            if (
                source_type not in INTEGER_WIDTHS
                or target_type not in INTEGER_WIDTHS
                or INTEGER_WIDTHS[target_type] >= INTEGER_WIDTHS[source_type]
            ):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "truncate requires a narrower integer target, "
                    f"found {source_type!r} and {target_type!r}"
                )
            return _record_expression_type(analysis, expression, target_type)

    if isinstance(expression, UnaryExpression):
        operator_location = expression.location or error_location
        if expression.operator is UnaryOperator.ADDRESS_OF:
            is_place = isinstance(expression.operand, NameExpression) or (
                isinstance(expression.operand, UnaryExpression)
                and expression.operand.operator is UnaryOperator.DEREFERENCE
            )
            if not is_place:
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '&' requires an assignable storage location"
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
                f"*{operand_type}",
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
                    "i64",
                    analysis,
                )
            if not operand_type.startswith("*"):
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '*' requires a pointer operand, "
                    f"found {operand_type!r}"
                )
            return _record_expression_type(
                analysis,
                expression,
                operand_type[1:],
            )
        integer_types = INTEGER_TYPES
        operand_expected_type = (
            expected_type if expected_type in integer_types else None
        )
        literal_type = operand_expected_type or "i64"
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
            if operand_type not in integer_types:
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '-' requires an integer operand, "
                    f"found {operand_type!r}"
                )
            return _record_expression_type(analysis, expression, operand_type)
        if expression.operator is UnaryOperator.BITWISE_NOT:
            if operand_type not in integer_types:
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '~' requires an integer operand, "
                    f"found {operand_type!r}"
                )
            return _record_expression_type(analysis, expression, operand_type)
        if expression.operator is UnaryOperator.LOGICAL_NOT:
            if operand_type != "bool":
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    "operator '!' requires a 'bool' operand, "
                    f"found {operand_type!r}"
                )
            return _record_expression_type(analysis, expression, "bool")

    if isinstance(expression, BinaryExpression) and expression.operator in {
        BinaryOperator.SHIFT_LEFT,
        BinaryOperator.SHIFT_RIGHT,
    }:
        operator_location = expression.location or error_location
        integer_types = INTEGER_TYPES
        left_expected_type = expected_type if expected_type in integer_types else None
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
                left_expected_type or "i64",
                analysis,
            )
        right_type = _analyze_expression(
            expression.right,
            scopes,
            analysis,
            error_location,
            expected_type="u64",
        )
        if isinstance(right_type, _ContextualInteger):
            right_type = _resolve_contextual_integer(
                right_type,
                "u64",
                analysis,
            )
        if left_type not in integer_types or right_type != "u64":
            operator = (
                "<<" if expression.operator is BinaryOperator.SHIFT_LEFT else ">>"
            )
            raise SemanticError(
                f"{operator_location.line}:{operator_location.column}: "
                f"operator {operator!r} requires an integer left operand "
                "and a 'u64' shift count, "
                f"found {left_type!r} and {right_type!r}"
            )
        return _record_expression_type(analysis, expression, left_type)

    if isinstance(expression, BinaryExpression):
        operator_location = expression.location or error_location
        integer_types = INTEGER_TYPES
        operand_expected_type = (
            expected_type if expected_type in integer_types else None
        )
        left_type = _analyze_expression(
            expression.left,
            scopes,
            analysis,
            error_location,
            expected_type=operand_expected_type,
        )
        if operand_expected_type is None and left_type in integer_types:
            operand_expected_type = left_type
        right_type = _analyze_expression(
            expression.right,
            scopes,
            analysis,
            error_location,
            expected_type=operand_expected_type,
        )
        if isinstance(left_type, _ContextualInteger):
            target_type = (
                right_type
                if isinstance(right_type, str) and right_type in integer_types
                else "i64"
            )
            left_type = _resolve_contextual_integer(
                left_type,
                target_type,
                analysis,
            )
        if isinstance(right_type, _ContextualInteger):
            target_type = left_type if left_type in integer_types else "i64"
            right_type = _resolve_contextual_integer(
                right_type,
                target_type,
                analysis,
            )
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
            if left_type not in integer_types or right_type != left_type:
                operator = integer_operators[expression.operator]
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires operands "
                    "of the same integer type, "
                    f"found {left_type!r} and {right_type!r}"
                )
            return _record_expression_type(analysis, expression, left_type)
        logical_operators = {
            BinaryOperator.LOGICAL_AND: "&&",
            BinaryOperator.LOGICAL_OR: "||",
        }
        if expression.operator in logical_operators:
            if left_type != "bool" or right_type != "bool":
                operator = logical_operators[expression.operator]
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires 'bool' operands, "
                    f"found {left_type!r} and {right_type!r}"
                )
            return _record_expression_type(analysis, expression, "bool")
        relational_operators = {
            BinaryOperator.LESS: "<",
            BinaryOperator.LESS_EQUAL: "<=",
            BinaryOperator.GREATER: ">",
            BinaryOperator.GREATER_EQUAL: ">=",
        }
        if expression.operator in relational_operators:
            if left_type not in integer_types or right_type != left_type:
                operator = relational_operators[expression.operator]
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires operands "
                    "of the same integer type, "
                    f"found {left_type!r} and {right_type!r}"
                )
            return _record_expression_type(analysis, expression, "bool")
        equality_operators = {
            BinaryOperator.EQUAL: "==",
            BinaryOperator.NOT_EQUAL: "!=",
        }
        if expression.operator in equality_operators:
            if left_type != right_type:
                operator = equality_operators[expression.operator]
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires operands "
                    "of the same type, "
                    f"found {left_type!r} and {right_type!r}"
                )
            return _record_expression_type(analysis, expression, "bool")

    raise TypeError(f"unsupported expression: {type(expression).__name__}")


def _resolve_contextual_integer(
    contextual: _ContextualInteger,
    resolved_type: str,
    analysis: Analysis,
) -> str:
    expression = contextual.expression
    is_negated = contextual.negated_expression is not None
    maximum_magnitude = (
        -INTEGER_MINIMUMS[resolved_type]
        if is_negated and INTEGER_MINIMUMS[resolved_type] < 0
        else INTEGER_MAXIMUMS[resolved_type]
    )
    if expression.value > maximum_magnitude:
        location = expression.location or contextual.error_location
        spelling = expression.spelling or str(expression.value)
        if is_negated:
            spelling = f"-{spelling}"
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"integer literal {spelling} "
            f"does not fit in type {resolved_type!r}"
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
    resolved_type: str,
) -> str:
    analysis._expression_types[id(expression)] = resolved_type
    return resolved_type


def _lookup_name(
    name: str,
    scopes: list[dict[str, str]],
) -> str | None:
    for scope in reversed(scopes):
        if name in scope:
            return scope[name]
    return None
