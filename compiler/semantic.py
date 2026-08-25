"""Validate meaning that cannot be checked by the parser alone."""

from compiler.ast import (
    AssignmentStatement,
    BinaryExpression,
    BinaryOperator,
    Block,
    BooleanLiteral,
    CallExpression,
    Expression,
    Function,
    IfStatement,
    IntegerLiteral,
    NameExpression,
    Program,
    ReturnStatement,
    SourceLocation,
    VariableDeclaration,
    WhileStatement,
)


class SemanticError(ValueError):
    """Raised when a syntactically valid program has invalid meaning."""


def analyze(program: Program) -> None:
    """Validate names and types in a complete program."""

    function_types: dict[str, str] = {}
    for function in program.functions:
        if function.name in function_types:
            location = function.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"duplicate function {function.name!r}"
            )
        function_types[function.name] = function.return_type

    if "main" not in function_types:
        raise SemanticError("program must define a 'main' function")

    for function in program.functions:
        _analyze_function(function, function_types)


def _analyze_function(
    function: Function,
    function_types: dict[str, str],
) -> None:
    names: dict[str, str] = {}
    for statement in function.body.statements:
        if isinstance(statement, VariableDeclaration):
            if statement.name in names:
                location = statement.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"duplicate variable {statement.name!r}"
                )
            initializer_type = _analyze_expression(
                statement.initializer,
                names,
                function_types,
                statement.location,
            )
            if initializer_type != statement.type_name:
                location = statement.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"cannot initialize variable {statement.name!r} "
                    f"of type {statement.type_name!r} "
                    f"with {initializer_type!r}"
                )
            names[statement.name] = statement.type_name
            continue
        if isinstance(statement, AssignmentStatement):
            _analyze_assignment(statement, names, function_types)
            continue
        if isinstance(statement, IfStatement):
            _analyze_if_statement(statement, names, function_types)
            continue
        if isinstance(statement, WhileStatement):
            _analyze_while_statement(statement, names, function_types)
            continue
        if isinstance(statement, ReturnStatement):
            expression_type = _analyze_expression(
                statement.expression,
                names,
                function_types,
                statement.location,
            )
            if expression_type != function.return_type:
                location = statement.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"cannot return {expression_type!r} "
                    f"from a function returning {function.return_type!r}"
                )
            continue
        raise TypeError(f"unsupported statement: {type(statement).__name__}")


def _analyze_assignment(
    statement: AssignmentStatement,
    names: dict[str, str],
    function_types: dict[str, str],
) -> None:
    if statement.name not in names:
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: unknown variable {statement.name!r}"
        )
    expression_type = _analyze_expression(
        statement.expression,
        names,
        function_types,
        statement.location,
    )
    variable_type = names[statement.name]
    if expression_type != variable_type:
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            f"cannot assign {expression_type!r} "
            f"to variable {statement.name!r} "
            f"of type {variable_type!r}"
        )


def _analyze_control_flow_block(
    block: Block,
    names: dict[str, str],
    function_types: dict[str, str],
) -> None:
    for statement in block.statements:
        if isinstance(statement, AssignmentStatement):
            _analyze_assignment(statement, names, function_types)
            continue
        if isinstance(statement, IfStatement):
            _analyze_if_statement(statement, names, function_types)
            continue
        if isinstance(statement, WhileStatement):
            _analyze_while_statement(statement, names, function_types)
            continue
        raise TypeError(
            f"unsupported control-flow statement: {type(statement).__name__}"
        )


def _analyze_if_statement(
    statement: IfStatement,
    names: dict[str, str],
    function_types: dict[str, str],
) -> None:
    condition_type = _analyze_expression(
        statement.condition,
        names,
        function_types,
        statement.location,
    )
    if condition_type != "bool":
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            "if condition must have type 'bool', "
            f"found {condition_type!r}"
        )
    _analyze_control_flow_block(statement.then_body, names, function_types)
    if statement.else_body is not None:
        _analyze_control_flow_block(statement.else_body, names, function_types)


def _analyze_while_statement(
    statement: WhileStatement,
    names: dict[str, str],
    function_types: dict[str, str],
) -> None:
    condition_type = _analyze_expression(
        statement.condition,
        names,
        function_types,
        statement.location,
    )
    if condition_type != "bool":
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: "
            "while condition must have type 'bool', "
            f"found {condition_type!r}"
        )
    _analyze_control_flow_block(statement.body, names, function_types)


def _analyze_expression(
    expression: Expression,
    names: dict[str, str],
    function_types: dict[str, str],
    error_location: SourceLocation,
) -> str:
    if isinstance(expression, IntegerLiteral):
        return "i64"

    if isinstance(expression, BooleanLiteral):
        return "bool"

    if isinstance(expression, NameExpression):
        if expression.name not in names:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown variable {expression.name!r}"
            )
        return names[expression.name]

    if isinstance(expression, CallExpression):
        if expression.name not in function_types:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown function {expression.name!r}"
            )
        return function_types[expression.name]

    if isinstance(expression, BinaryExpression):
        left_type = _analyze_expression(
            expression.left,
            names,
            function_types,
            error_location,
        )
        right_type = _analyze_expression(
            expression.right,
            names,
            function_types,
            error_location,
        )
        arithmetic_operators = {
            BinaryOperator.ADD: "+",
            BinaryOperator.SUBTRACT: "-",
            BinaryOperator.MULTIPLY: "*",
        }
        if expression.operator in arithmetic_operators:
            if left_type != "i64" or right_type != "i64":
                operator = arithmetic_operators[expression.operator]
                raise SemanticError(
                    f"{error_location.line}:{error_location.column}: "
                    f"operator {operator!r} requires 'i64' operands, "
                    f"found {left_type!r} and {right_type!r}"
                )
            return "i64"
        if expression.operator is BinaryOperator.LESS:
            if left_type != "i64" or right_type != "i64":
                raise SemanticError(
                    f"{error_location.line}:{error_location.column}: "
                    "operator '<' requires 'i64' operands, "
                    f"found {left_type!r} and {right_type!r}"
                )
            return "bool"
        equality_operators = {
            BinaryOperator.EQUAL: "==",
            BinaryOperator.NOT_EQUAL: "!=",
        }
        if expression.operator in equality_operators:
            if left_type != right_type:
                operator = equality_operators[expression.operator]
                raise SemanticError(
                    f"{error_location.line}:{error_location.column}: "
                    f"operator {operator!r} requires operands "
                    "of the same type, "
                    f"found {left_type!r} and {right_type!r}"
                )
            return "bool"

    raise TypeError(f"unsupported expression: {type(expression).__name__}")
