"""Validate meaning that cannot be checked by the parser alone."""

from enum import Enum, auto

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
    Expression,
    ExpressionStatement,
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


class _FlowOutcome(Enum):
    FALLTHROUGH = auto()
    RETURN = auto()
    BREAK = auto()
    CONTINUE = auto()


def analyze(program: Program) -> None:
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

    for function in program.functions:
        _analyze_function(function, functions)


def _analyze_function(
    function: Function,
    functions: dict[str, Function],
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
            _analyze_variable_declaration(statement, scopes, functions)
            continue
        if isinstance(statement, AssignmentStatement):
            _analyze_assignment(statement, scopes, functions)
            continue
        if isinstance(statement, ExpressionStatement):
            _analyze_expression_statement(statement, scopes, functions)
            continue
        if isinstance(statement, BlockStatement):
            _analyze_control_flow_block(
                statement.body,
                scopes,
                functions,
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
                functions,
                function.return_type,
                loop_depth=0,
            )
            continue
        if isinstance(statement, WhileStatement):
            _analyze_while_statement(
                statement,
                scopes,
                functions,
                function.return_type,
                loop_depth=0,
            )
            continue
        if isinstance(statement, ReturnStatement):
            _analyze_return_statement(
                statement,
                function.return_type,
                scopes,
                functions,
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
    functions: dict[str, Function],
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
        functions,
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
    current_scope[statement.name] = statement.type_name


def _analyze_return_statement(
    statement: ReturnStatement,
    return_type: str,
    scopes: list[dict[str, str]],
    functions: dict[str, Function],
) -> None:
    expression_type = _analyze_expression(
        statement.expression,
        scopes,
        functions,
        statement.location,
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
    functions: dict[str, Function],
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
        functions,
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


def _analyze_assignment(
    statement: AssignmentStatement,
    scopes: list[dict[str, str]],
    functions: dict[str, Function],
) -> None:
    variable_type = _lookup_name(statement.name, scopes)
    if variable_type is None:
        location = statement.location
        raise SemanticError(
            f"{location.line}:{location.column}: unknown variable {statement.name!r}"
        )
    expression_type = _analyze_expression(
        statement.expression,
        scopes,
        functions,
        statement.location,
    )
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
    scopes: list[dict[str, str]],
    functions: dict[str, Function],
    return_type: str,
    loop_depth: int,
) -> None:
    scopes.append({})
    try:
        for statement in block.statements:
            if isinstance(statement, VariableDeclaration):
                _analyze_variable_declaration(statement, scopes, functions)
                continue
            if isinstance(statement, AssignmentStatement):
                _analyze_assignment(statement, scopes, functions)
                continue
            if isinstance(statement, ExpressionStatement):
                _analyze_expression_statement(statement, scopes, functions)
                continue
            if isinstance(statement, BlockStatement):
                _analyze_control_flow_block(
                    statement.body,
                    scopes,
                    functions,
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
                    functions,
                    return_type,
                    loop_depth,
                )
                continue
            if isinstance(statement, WhileStatement):
                _analyze_while_statement(
                    statement,
                    scopes,
                    functions,
                    return_type,
                    loop_depth,
                )
                continue
            if isinstance(statement, ReturnStatement):
                _analyze_return_statement(
                    statement,
                    return_type,
                    scopes,
                    functions,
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
    functions: dict[str, Function],
    return_type: str,
    loop_depth: int,
) -> None:
    condition_type = _analyze_expression(
        statement.condition,
        scopes,
        functions,
        statement.location,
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
        functions,
        return_type,
        loop_depth,
    )
    if statement.else_body is not None:
        _analyze_control_flow_block(
            statement.else_body,
            scopes,
            functions,
            return_type,
            loop_depth,
        )


def _analyze_while_statement(
    statement: WhileStatement,
    scopes: list[dict[str, str]],
    functions: dict[str, Function],
    return_type: str,
    loop_depth: int,
) -> None:
    condition_type = _analyze_expression(
        statement.condition,
        scopes,
        functions,
        statement.location,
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
        functions,
        return_type,
        loop_depth + 1,
    )


def _analyze_expression(
    expression: Expression,
    scopes: list[dict[str, str]],
    functions: dict[str, Function],
    error_location: SourceLocation,
) -> str:
    if isinstance(expression, IntegerLiteral):
        return "i64"

    if isinstance(expression, BooleanLiteral):
        return "bool"

    if isinstance(expression, NameExpression):
        variable_type = _lookup_name(expression.name, scopes)
        if variable_type is None:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown variable {expression.name!r}"
            )
        return variable_type

    if isinstance(expression, CallExpression):
        if expression.name not in functions:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown function {expression.name!r}"
            )
        function = functions[expression.name]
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
                functions,
                expression.location,
            )
            if argument_type != parameter.type_name:
                location = expression.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"argument {index} to function {expression.name!r} "
                    f"must have type {parameter.type_name!r}, "
                    f"found {argument_type!r}"
                )
        return function.return_type

    if isinstance(expression, BinaryExpression):
        operator_location = expression.location or error_location
        left_type = _analyze_expression(
            expression.left,
            scopes,
            functions,
            error_location,
        )
        right_type = _analyze_expression(
            expression.right,
            scopes,
            functions,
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
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires 'i64' operands, "
                    f"found {left_type!r} and {right_type!r}"
                )
            return "i64"
        if expression.operator is BinaryOperator.LESS:
            if left_type != "i64" or right_type != "i64":
                raise SemanticError(
                    f"{operator_location.line}:{operator_location.column}: "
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
                    f"{operator_location.line}:{operator_location.column}: "
                    f"operator {operator!r} requires operands "
                    "of the same type, "
                    f"found {left_type!r} and {right_type!r}"
                )
            return "bool"

    raise TypeError(f"unsupported expression: {type(expression).__name__}")


def _lookup_name(
    name: str,
    scopes: list[dict[str, str]],
) -> str | None:
    for scope in reversed(scopes):
        if name in scope:
            return scope[name]
    return None
