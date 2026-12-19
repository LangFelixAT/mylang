"""Turn a stream of MyLang tokens into an abstract syntax tree."""

from __future__ import annotations

from compiler.ast import (
    AliasDeclaration,
    EnumDeclaration,
    SwitchBinding,
    ForInitializer,
    ForStatement,
    ForUpdate,
    CharacterLiteral,
    StringLiteral,
    ConstantDeclaration,
    ConstTypeSyntax,
    AtomicCompareExchangeExpression,
    AtomicExchangeExpression,
    AtomicFetchExpression,
    AtomicFetchOperator,
    AtomicLoadExpression,
    AtomicStoreStatement,
    ArrayLiteralExpression,
    ArrayTypeSyntax,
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
    ExternalFunctionDeclaration,
    ExternalGlobalDeclaration,
    FieldAccessExpression,
    FieldInitializer,
    FenceKind,
    FenceStatement,
    Function,
    FunctionReference,
    FunctionTypeSyntax,
    GlobalVariableDeclaration,
    IndexExpression,
    IntegerLiteral,
    LayoutOperator,
    LayoutQueryExpression,
    LengthExpression,
    ViewExpression,
    SliceTypeSyntax,
    MemoryOrder,
    IfStatement,
    NameExpression,
    NamedTypeSyntax,
    Parameter,
    PointerTypeSyntax,
    Program,
    ReturnStatement,
    SourceLocation,
    Statement,
    StructDefinition,
    StructFieldDeclaration,
    StructLiteralExpression,
    UnaryExpression,
    UnaryOperator,
    TypeSyntax,
    VariableDeclaration,
    VolatileLoadExpression,
    VolatileStoreStatement,
    WhileStatement,
)
from compiler.tokens import Token, TokenKind

_TOKEN_NAMES = {
    TokenKind.CONSTEXPR: "'constexpr'",
    TokenKind.CONST: "'const'",
    TokenKind.STRUCT: "'struct'",
    TokenKind.EXTERN: "'extern'",
    TokenKind.EXPORT: "'export'",
    TokenKind.RETURN: "'return'",
    TokenKind.I8: "'i8'",
    TokenKind.U8: "'u8'",
    TokenKind.I16: "'i16'",
    TokenKind.U16: "'u16'",
    TokenKind.I32: "'i32'",
    TokenKind.U32: "'u32'",
    TokenKind.I64: "'i64'",
    TokenKind.U64: "'u64'",
    TokenKind.BOOL: "'bool'",
    TokenKind.TRUE: "'true'",
    TokenKind.FALSE: "'false'",
    TokenKind.IF: "'if'",
    TokenKind.ELSE: "'else'",
    TokenKind.WHILE: "'while'",
    TokenKind.FOR: "'for'",
    TokenKind.BREAK: "'break'",
    TokenKind.CONTINUE: "'continue'",
    TokenKind.BITCAST: "'bitcast'",
    TokenKind.WIDEN: "'widen'",
    TokenKind.TRUNCATE: "'truncate'",
    TokenKind.TO_ADDRESS: "'to_address'",
    TokenKind.FROM_ADDRESS: "'from_address'",
    TokenKind.PTRCAST: "'ptrcast'",
    TokenKind.LEN: "'len'",
    TokenKind.SIZEOF: "'sizeof'",
    TokenKind.ALIGNOF: "'alignof'",
    TokenKind.VOLATILE_LOAD: "'volatile_load'",
    TokenKind.VOLATILE_STORE: "'volatile_store'",
    TokenKind.ATOMIC_LOAD: "'atomic_load'",
    TokenKind.ATOMIC_STORE: "'atomic_store'",
    TokenKind.ATOMIC_EXCHANGE: "'atomic_exchange'",
    TokenKind.ATOMIC_COMPARE_EXCHANGE: "'atomic_compare_exchange'",
    TokenKind.ATOMIC_FETCH_ADD: "'atomic_fetch_add'",
    TokenKind.ATOMIC_FETCH_SUB: "'atomic_fetch_sub'",
    TokenKind.ATOMIC_FETCH_AND: "'atomic_fetch_and'",
    TokenKind.ATOMIC_FETCH_OR: "'atomic_fetch_or'",
    TokenKind.ATOMIC_FETCH_XOR: "'atomic_fetch_xor'",
    TokenKind.COMPILER_FENCE: "'compiler_fence'",
    TokenKind.THREAD_FENCE: "'thread_fence'",
    TokenKind.RELAXED: "'relaxed'",
    TokenKind.ACQUIRE: "'acquire'",
    TokenKind.RELEASE: "'release'",
    TokenKind.ACQ_REL: "'acq_rel'",
    TokenKind.SEQ_CST: "'seq_cst'",
    TokenKind.IDENTIFIER: "identifier",
    TokenKind.INTEGER: "integer",
    TokenKind.STRING: "string",
    TokenKind.LEFT_PAREN: "'('",
    TokenKind.RIGHT_PAREN: "')'",
    TokenKind.LEFT_BRACE: "'{'",
    TokenKind.RIGHT_BRACE: "'}'",
    TokenKind.LEFT_BRACKET: "'['",
    TokenKind.RIGHT_BRACKET: "']'",
    TokenKind.PLUS: "'+'",
    TokenKind.MINUS: "'-'",
    TokenKind.STAR: "'*'",
    TokenKind.SLASH: "'/'",
    TokenKind.PERCENT: "'%'",
    TokenKind.EQUAL: "'='",
    TokenKind.EQUAL_EQUAL: "'=='",
    TokenKind.BANG_EQUAL: "'!='",
    TokenKind.LESS: "'<'",
    TokenKind.LESS_EQUAL: "'<='",
    TokenKind.GREATER: "'>'",
    TokenKind.GREATER_EQUAL: "'>='",
    TokenKind.LEFT_SHIFT: "'<<'",
    TokenKind.RIGHT_SHIFT: "'>>'",
    TokenKind.AMPERSAND: "'&'",
    TokenKind.AMPERSAND_AMPERSAND: "'&&'",
    TokenKind.PIPE: "'|'",
    TokenKind.PIPE_PIPE: "'||'",
    TokenKind.CARET: "'^'",
    TokenKind.TILDE: "'~'",
    TokenKind.BANG: "'!'",
    TokenKind.COMMA: "','",
    TokenKind.SEMICOLON: "';'",
    TokenKind.COLON: "':'",
    TokenKind.DOT: "'.'",
    TokenKind.EOF: "end of file",
}


_TYPE_KINDS = frozenset(
    {
        TokenKind.I8,
        TokenKind.U8,
        TokenKind.I16,
        TokenKind.U16,
        TokenKind.I32,
        TokenKind.U32,
        TokenKind.I64,
        TokenKind.U64,
        TokenKind.BOOL,
    }
)

_MEMORY_ORDERS = {
    TokenKind.RELAXED: MemoryOrder.RELAXED,
    TokenKind.ACQUIRE: MemoryOrder.ACQUIRE,
    TokenKind.RELEASE: MemoryOrder.RELEASE,
    TokenKind.ACQ_REL: MemoryOrder.ACQ_REL,
    TokenKind.SEQ_CST: MemoryOrder.SEQ_CST,
}

_ATOMIC_FETCH_OPERATORS = {
    TokenKind.ATOMIC_FETCH_ADD: AtomicFetchOperator.ADD,
    TokenKind.ATOMIC_FETCH_SUB: AtomicFetchOperator.SUBTRACT,
    TokenKind.ATOMIC_FETCH_AND: AtomicFetchOperator.BITWISE_AND,
    TokenKind.ATOMIC_FETCH_OR: AtomicFetchOperator.BITWISE_OR,
    TokenKind.ATOMIC_FETCH_XOR: AtomicFetchOperator.BITWISE_XOR,
}


class ParserError(ValueError):
    """Raised when a token does not match the language grammar."""


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = list(tokens)
        self._current = 0

    def parse_program(self) -> Program:
        structs = []
        functions = []
        globals_ = []
        constants = []
        aliases = []
        enums = []
        while (
            self._check(TokenKind.ENUM)
            or self._check(TokenKind.ALIAS)
            or self._check(TokenKind.STRUCT)
            or self._check(TokenKind.CONSTEXPR)
            or self._check(TokenKind.EXTERN)
            or self._check(TokenKind.EXPORT)
            or self._check(TokenKind.STAR)
            or self._starts_type()
        ):
            if self._check(TokenKind.ENUM):
                self._advance()
                name = self._consume(TokenKind.IDENTIFIER)
                self._consume(TokenKind.LEFT_BRACE)
                members = []
                while not self._check(TokenKind.RIGHT_BRACE):
                    member = self._consume(TokenKind.IDENTIFIER)
                    if member.lexeme in members:
                        self._error(member, "duplicate enum member")
                    members.append(member.lexeme)
                    if not self._check(TokenKind.COMMA):
                        break
                    self._advance()
                self._consume(TokenKind.RIGHT_BRACE)
                if not members:
                    self._error(name, "enum requires at least one member")
                enums.append(EnumDeclaration(
                    name.lexeme, tuple(members), SourceLocation(name.line, name.column)
                ))
            elif self._check(TokenKind.ALIAS):
                self._advance()
                name = self._consume(TokenKind.IDENTIFIER)
                self._consume(TokenKind.EQUAL)
                target = self._parse_type()
                self._consume(TokenKind.SEMICOLON)
                aliases.append(AliasDeclaration(
                    name.lexeme, target, SourceLocation(name.line, name.column)
                ))
            elif self._check(TokenKind.CONSTEXPR):
                constants.append(self._parse_constant_declaration())
            elif self._check(TokenKind.STRUCT):
                structs.append(self._parse_struct_definition())
            elif self._check(TokenKind.EXTERN):
                declaration = self._parse_external_declaration()
                if isinstance(declaration, ExternalFunctionDeclaration):
                    functions.append(declaration)
                else:
                    globals_.append(declaration)
            elif self._check(TokenKind.EXPORT):
                declaration = self._parse_exported_declaration()
                if isinstance(declaration, Function):
                    functions.append(declaration)
                else:
                    globals_.append(declaration)
            else:
                declaration = self._parse_function_or_global()
                if isinstance(declaration, Function):
                    functions.append(declaration)
                else:
                    globals_.append(declaration)
        self._consume(TokenKind.EOF)
        return Program(
            functions=tuple(functions),
            structs=tuple(structs),
            globals=tuple(globals_),
            constants=tuple(constants),
            aliases=tuple(aliases),
            enums=tuple(enums),
        )

    def _parse_struct_definition(self) -> StructDefinition:
        self._consume(TokenKind.STRUCT)
        name = self._consume(TokenKind.IDENTIFIER)
        self._consume(TokenKind.LEFT_BRACE)
        fields = []
        while not self._check(TokenKind.RIGHT_BRACE):
            type_syntax = self._parse_type()
            field_name = self._consume(TokenKind.IDENTIFIER)
            self._consume(TokenKind.SEMICOLON)
            fields.append(
                StructFieldDeclaration(
                    name=field_name.lexeme,
                    type_syntax=type_syntax,
                    location=SourceLocation(
                        line=field_name.line,
                        column=field_name.column,
                    ),
                )
            )
        self._consume(TokenKind.RIGHT_BRACE)
        return StructDefinition(
            name=name.lexeme,
            fields=tuple(fields),
            location=SourceLocation(line=name.line, column=name.column),
        )

    def _parse_exported_declaration(self) -> Function | GlobalVariableDeclaration:
        self._consume(TokenKind.EXPORT)
        abi = self._parse_abi_string()
        type_syntax = self._parse_type()
        name = self._consume(TokenKind.IDENTIFIER)
        if self._check(TokenKind.LEFT_PAREN):
            return self._finish_function(type_syntax, name, abi.lexeme[1:-1])
        return self._finish_global(type_syntax, name, abi.lexeme[1:-1])

    def _parse_function_or_global(self) -> Function | GlobalVariableDeclaration:
        type_syntax = self._parse_type()
        name = self._consume(TokenKind.IDENTIFIER)
        if self._check(TokenKind.LEFT_PAREN):
            return self._finish_function(type_syntax, name, None)
        return self._finish_global(type_syntax, name, None)

    def _finish_global(
        self,
        type_syntax: TypeSyntax,
        name: Token,
        export_abi: str | None,
    ) -> GlobalVariableDeclaration:
        self._consume(TokenKind.EQUAL)
        initializer = self._parse_expression()
        self._consume(TokenKind.SEMICOLON)
        return GlobalVariableDeclaration(
            name=name.lexeme,
            type_syntax=type_syntax,
            initializer=initializer,
            location=SourceLocation(line=name.line, column=name.column),
            export_abi=export_abi,
        )

    def _finish_function(
        self,
        return_type: TypeSyntax,
        name: Token,
        export_abi: str | None,
    ) -> Function:
        parameters = self._parse_parameters()
        body = self._parse_block()
        return Function(
            name=name.lexeme,
            return_type_syntax=return_type,
            parameters=parameters,
            body=body,
            location=SourceLocation(line=name.line, column=name.column),
            export_abi=export_abi,
        )

    def _parse_external_declaration(
        self,
    ) -> ExternalFunctionDeclaration | ExternalGlobalDeclaration:
        self._consume(TokenKind.EXTERN)
        abi = self._parse_abi_string()
        type_syntax = self._parse_type()
        name = self._consume(TokenKind.IDENTIFIER)
        if not self._check(TokenKind.LEFT_PAREN):
            self._consume(TokenKind.SEMICOLON)
            return ExternalGlobalDeclaration(
                abi=abi.lexeme[1:-1],
                name=name.lexeme,
                type_syntax=type_syntax,
                location=SourceLocation(line=name.line, column=name.column),
            )
        parameters = self._parse_parameters()
        self._consume(TokenKind.SEMICOLON)
        return ExternalFunctionDeclaration(
            abi=abi.lexeme[1:-1],
            name=name.lexeme,
            return_type_syntax=type_syntax,
            parameters=parameters,
            location=SourceLocation(line=name.line, column=name.column),
        )

    def _parse_abi_string(self) -> Token:
        token = self._consume(TokenKind.STRING)
        if "\\" in token.lexeme:
            self._error(token, "ABI names cannot contain escape sequences")
        return token

    def _parse_parameters(self) -> tuple[Parameter, ...]:
        self._consume(TokenKind.LEFT_PAREN)
        parameters = []
        if not self._check(TokenKind.RIGHT_PAREN):
            while True:
                parameter_type = self._parse_type()
                parameter_name = self._consume(TokenKind.IDENTIFIER)
                parameters.append(
                    Parameter(
                        name=parameter_name.lexeme,
                        type_syntax=parameter_type,
                        location=SourceLocation(
                            line=parameter_name.line,
                            column=parameter_name.column,
                        ),
                    )
                )
                if not self._check(TokenKind.COMMA):
                    break
                self._advance()
        self._consume(TokenKind.RIGHT_PAREN)
        return tuple(parameters)

    def _parse_variable_declaration(self) -> VariableDeclaration:
        type_name = self._parse_type()
        name = self._consume(TokenKind.IDENTIFIER)
        self._consume(TokenKind.EQUAL)
        initializer = self._parse_expression()
        self._consume(TokenKind.SEMICOLON)
        return VariableDeclaration(
            name=name.lexeme,
            type_syntax=type_name,
            initializer=initializer,
            location=SourceLocation(line=name.line, column=name.column),
        )

    def _parse_constant_declaration(self) -> ConstantDeclaration:
        self._consume(TokenKind.CONSTEXPR)
        declaration = self._parse_variable_declaration()
        return ConstantDeclaration(
            name=declaration.name,
            type_syntax=declaration.type_syntax,
            initializer=declaration.initializer,
            location=declaration.location,
        )

    def _parse_array_count(self) -> int | Expression:
        # Preserve the compact representation of literal lengths.
        expression = self._parse_expression()
        if isinstance(expression, IntegerLiteral):
            return expression.value
        return expression

    def _parse_type(self) -> TypeSyntax:
        if self._check(TokenKind.SLICE):
            start = self._advance()
            self._consume(TokenKind.LESS)
            element = self._parse_type()
            # Nested type arguments may close with >>. Keep expression shifts
            # untouched and never modify the caller's tokens.
            if self._check(TokenKind.RIGHT_SHIFT):
                close = self._peek()
                self._tokens[self._current] = Token(
                    TokenKind.GREATER, ">", close.line, close.column + 1,
                )
            else:
                self._consume(TokenKind.GREATER)
            return SliceTypeSyntax(element, SourceLocation(start.line, start.column))
        if self._check(TokenKind.FNPTR):
            start = self._advance()
            self._consume(TokenKind.LEFT_PAREN)
            parameters = []
            if not self._check(TokenKind.RIGHT_PAREN):
                while True:
                    parameters.append(self._parse_type())
                    if not self._check(TokenKind.COMMA):
                        break
                    self._advance()
            self._consume(TokenKind.RIGHT_PAREN)
            self._consume(TokenKind.COLON)
            return FunctionTypeSyntax(
                tuple(parameters), self._parse_type(), SourceLocation(start.line, start.column)
            )
        if self._check(TokenKind.CONST):
            token = self._advance()
            return ConstTypeSyntax(
                inner=self._parse_type(),
                location=SourceLocation(line=token.line, column=token.column),
            )
        if self._check(TokenKind.STAR):
            pointer_token = self._advance()
            return PointerTypeSyntax(
                pointee=self._parse_type(),
                location=SourceLocation(
                    line=pointer_token.line,
                    column=pointer_token.column,
                ),
            )
        if self._check(TokenKind.LEFT_BRACKET):
            bracket = self._advance()
            if (
                self._check(TokenKind.IDENTIFIER)
                and self._peek().lexeme == "_"
                and self._tokens[self._current + 1].kind is TokenKind.RIGHT_BRACKET
            ):
                self._advance()
                length = None
            else:
                length = self._parse_array_count()
            self._consume(TokenKind.RIGHT_BRACKET)
            return ArrayTypeSyntax(
                length=length,
                element_type=self._parse_type(),
                location=SourceLocation(line=bracket.line, column=bracket.column),
            )
        if self._peek().kind not in _TYPE_KINDS | {TokenKind.IDENTIFIER}:
            token = self._peek()
            found = repr(token.lexeme) if token.lexeme else "end of file"
            self._error(token, f"expected type, found {found}")
        name_token = self._advance()
        return NamedTypeSyntax(
            name=name_token.lexeme,
            location=SourceLocation(line=name_token.line, column=name_token.column),
        )

    def _starts_type(self) -> bool:
        if self._check(TokenKind.CONST):
            return True
        index = self._current
        has_array_constructor = False
        while True:
            if self._tokens[index].kind in {TokenKind.STAR, TokenKind.CONST}:
                index += 1
                continue
            if self._tokens[index].kind is TokenKind.LEFT_BRACKET:
                has_array_constructor = True
                depth = 1
                index += 1
                while depth:
                    kind = self._tokens[index].kind
                    if kind is TokenKind.EOF:
                        return True
                    if kind is TokenKind.LEFT_BRACKET:
                        depth += 1
                    elif kind is TokenKind.RIGHT_BRACKET:
                        depth -= 1
                    index += 1
                continue
            break
        kind = self._tokens[index].kind
        if kind in {TokenKind.FNPTR, TokenKind.SLICE} or kind in _TYPE_KINDS:
            return True
        return kind is TokenKind.IDENTIFIER and (
            has_array_constructor
            or self._tokens[index + 1].kind is TokenKind.IDENTIFIER
        )

    def _parse_block(self) -> Block:
        self._consume(TokenKind.LEFT_BRACE)
        statements = []
        while not self._check(TokenKind.RIGHT_BRACE):
            if self._check(TokenKind.EOF):
                self._consume(TokenKind.RIGHT_BRACE)
            statements.append(self._parse_statement())
        self._consume(TokenKind.RIGHT_BRACE)
        return Block(statements=tuple(statements))

    def _parse_switch(self) -> BlockStatement:
        """Lower to one temporary and mutually exclusive, scoped branches."""
        token = self._advance()
        location = SourceLocation(token.line, token.column)
        name = f"$switch{self._current}"
        self._consume(TokenKind.LEFT_PAREN)
        selector = self._parse_expression()
        self._consume(TokenKind.RIGHT_PAREN)
        self._consume(TokenKind.LEFT_BRACE)
        cases = []
        while self._check(TokenKind.CASE):
            case = self._advance()
            value = self._parse_expression()
            self._consume(TokenKind.COLON)
            cases.append((SourceLocation(case.line, case.column), value, self._parse_block()))
        if not cases:
            self._error(self._peek(), "switch requires at least one case")
        tail = None
        if self._check(TokenKind.DEFAULT):
            self._advance()
            self._consume(TokenKind.COLON)
            tail = self._parse_block()
        self._consume(TokenKind.RIGHT_BRACE)
        binding = SwitchBinding(name, NamedTypeSyntax(name, location), selector,
                                location, tuple(label for _,label,_ in cases))
        for loc, label, body in reversed(cases):
            condition = BinaryExpression(NameExpression(name, loc), BinaryOperator.EQUAL, label, loc)
            tail = Block((IfStatement(condition, body, tail, loc),))
        return BlockStatement(Block((binding, *tail.statements)), location)

    def _parse_statement(self) -> Statement:
        if self._check(TokenKind.SWITCH):
            return self._parse_switch()
        if self._check(TokenKind.CONSTEXPR):
            return self._parse_constant_declaration()
        if self._check(TokenKind.LEFT_BRACE):
            return self._parse_block_statement()
        if self._starts_type():
            return self._parse_variable_declaration()
        if self._check(TokenKind.IF):
            return self._parse_if_statement()
        if self._check(TokenKind.WHILE):
            return self._parse_while_statement()
        if self._check(TokenKind.FOR):
            return self._parse_for_statement()
        if self._check(TokenKind.RETURN):
            return self._parse_return_statement()
        if self._check(TokenKind.BREAK):
            return self._parse_break_statement()
        if self._check(TokenKind.CONTINUE):
            return self._parse_continue_statement()
        if self._check(TokenKind.VOLATILE_STORE):
            return self._parse_volatile_store_statement()
        if self._check(TokenKind.ATOMIC_STORE):
            return self._parse_atomic_store_statement()
        if self._peek().kind in {TokenKind.COMPILER_FENCE, TokenKind.THREAD_FENCE}:
            return self._parse_fence_statement()
        return self._parse_expression_or_assignment_statement()

    def _parse_block_statement(self) -> BlockStatement:
        token = self._peek()
        return BlockStatement(
            body=self._parse_block(),
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_return_statement(self) -> ReturnStatement:
        return_token = self._consume(TokenKind.RETURN)
        expression = self._parse_expression()
        self._consume(TokenKind.SEMICOLON)
        return ReturnStatement(
            expression=expression,
            location=SourceLocation(line=return_token.line, column=return_token.column),
        )

    def _parse_break_statement(self) -> BreakStatement:
        token = self._consume(TokenKind.BREAK)
        self._consume(TokenKind.SEMICOLON)
        return BreakStatement(
            location=SourceLocation(line=token.line, column=token.column)
        )

    def _parse_continue_statement(self) -> ContinueStatement:
        token = self._consume(TokenKind.CONTINUE)
        self._consume(TokenKind.SEMICOLON)
        return ContinueStatement(
            location=SourceLocation(line=token.line, column=token.column)
        )

    def _parse_volatile_store_statement(
        self, terminator: TokenKind = TokenKind.SEMICOLON,
    ) -> VolatileStoreStatement:
        token = self._consume(TokenKind.VOLATILE_STORE)
        self._consume(TokenKind.LEFT_PAREN)
        pointer = self._parse_expression()
        self._consume(TokenKind.COMMA)
        value = self._parse_expression()
        self._consume(TokenKind.RIGHT_PAREN)
        self._consume(terminator)
        return VolatileStoreStatement(
            pointer=pointer,
            value=value,
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_atomic_store_statement(
        self, terminator: TokenKind = TokenKind.SEMICOLON,
    ) -> AtomicStoreStatement:
        token = self._consume(TokenKind.ATOMIC_STORE)
        self._consume(TokenKind.LEFT_PAREN)
        pointer = self._parse_expression()
        self._consume(TokenKind.COMMA)
        value = self._parse_expression()
        self._consume(TokenKind.COMMA)
        order = self._parse_memory_order()
        self._consume(TokenKind.RIGHT_PAREN)
        self._consume(terminator)
        return AtomicStoreStatement(
            pointer=pointer,
            value=value,
            order=order,
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_fence_statement(
        self, terminator: TokenKind = TokenKind.SEMICOLON,
    ) -> FenceStatement:
        token = self._advance()
        kind = (
            FenceKind.COMPILER
            if token.kind is TokenKind.COMPILER_FENCE
            else FenceKind.THREAD
        )
        self._consume(TokenKind.LEFT_PAREN)
        order = self._parse_memory_order()
        self._consume(TokenKind.RIGHT_PAREN)
        self._consume(terminator)
        return FenceStatement(
            kind=kind,
            order=order,
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_expression_or_assignment_statement(
        self, terminator: TokenKind = TokenKind.SEMICOLON,
    ) -> AssignmentStatement | ExpressionStatement:
        token = self._peek()
        target_or_expression = self._parse_expression()
        if self._check(TokenKind.EQUAL):
            self._advance()
            expression = self._parse_expression()
            self._consume(terminator)
            return AssignmentStatement(
                target=target_or_expression,
                expression=expression,
                location=SourceLocation(line=token.line, column=token.column),
            )
        self._consume(terminator)
        return ExpressionStatement(
            expression=target_or_expression,
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_if_statement(self) -> IfStatement:
        if_token = self._consume(TokenKind.IF)
        self._consume(TokenKind.LEFT_PAREN)
        condition = self._parse_expression()
        self._consume(TokenKind.RIGHT_PAREN)
        then_body = self._parse_block()
        else_body = None
        if self._check(TokenKind.ELSE):
            self._advance()
            if self._check(TokenKind.IF):
                else_body = Block(statements=(self._parse_if_statement(),))
            else:
                else_body = self._parse_block()
        return IfStatement(
            condition=condition,
            then_body=then_body,
            else_body=else_body,
            location=SourceLocation(line=if_token.line, column=if_token.column),
        )

    def _parse_while_statement(self) -> WhileStatement:
        while_token = self._consume(TokenKind.WHILE)
        self._consume(TokenKind.LEFT_PAREN)
        condition = self._parse_expression()
        self._consume(TokenKind.RIGHT_PAREN)
        body = self._parse_block()
        return WhileStatement(
            condition=condition,
            body=body,
            location=SourceLocation(line=while_token.line, column=while_token.column),
        )

    def _parse_for_statement(self) -> ForStatement:
        token = self._consume(TokenKind.FOR)
        self._consume(TokenKind.LEFT_PAREN)
        initializer: ForInitializer | None = None
        if self._check(TokenKind.SEMICOLON):
            self._advance()
        elif self._check(TokenKind.CONSTEXPR):
            initializer = self._parse_constant_declaration()
        elif self._starts_type():
            initializer = self._parse_variable_declaration()
        else:
            initializer = self._parse_for_action(TokenKind.SEMICOLON)
        condition = None
        if not self._check(TokenKind.SEMICOLON):
            condition = self._parse_expression()
        self._consume(TokenKind.SEMICOLON)
        update = None
        if self._check(TokenKind.RIGHT_PAREN):
            self._advance()
        else:
            update = self._parse_for_action(TokenKind.RIGHT_PAREN)
        return ForStatement(
            initializer=initializer,
            condition=condition,
            update=update,
            body=self._parse_block(),
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_for_action(self, terminator: TokenKind) -> ForUpdate:
        """Reuse simple statement syntax with the header's closing delimiter."""

        if self._check(TokenKind.VOLATILE_STORE):
            return self._parse_volatile_store_statement(terminator)
        if self._check(TokenKind.ATOMIC_STORE):
            return self._parse_atomic_store_statement(terminator)
        if self._peek().kind in {TokenKind.COMPILER_FENCE, TokenKind.THREAD_FENCE}:
            return self._parse_fence_statement(terminator)
        return self._parse_expression_or_assignment_statement(terminator)

    def _parse_expression(self) -> Expression:
        return self._parse_logical_or()

    def _parse_logical_or(self) -> Expression:
        expression = self._parse_logical_and()

        while self._check(TokenKind.PIPE_PIPE):
            operator_token = self._advance()
            expression = BinaryExpression(
                left=expression,
                operator=BinaryOperator.LOGICAL_OR,
                right=self._parse_logical_and(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_logical_and(self) -> Expression:
        expression = self._parse_bitwise_or()

        while self._check(TokenKind.AMPERSAND_AMPERSAND):
            operator_token = self._advance()
            expression = BinaryExpression(
                left=expression,
                operator=BinaryOperator.LOGICAL_AND,
                right=self._parse_bitwise_or(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_bitwise_or(self) -> Expression:
        expression = self._parse_bitwise_xor()

        while self._check(TokenKind.PIPE):
            operator_token = self._advance()
            expression = BinaryExpression(
                left=expression,
                operator=BinaryOperator.BITWISE_OR,
                right=self._parse_bitwise_xor(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_bitwise_xor(self) -> Expression:
        expression = self._parse_bitwise_and()

        while self._check(TokenKind.CARET):
            operator_token = self._advance()
            expression = BinaryExpression(
                left=expression,
                operator=BinaryOperator.BITWISE_XOR,
                right=self._parse_bitwise_and(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_bitwise_and(self) -> Expression:
        expression = self._parse_equality()

        while self._check(TokenKind.AMPERSAND):
            operator_token = self._advance()
            expression = BinaryExpression(
                left=expression,
                operator=BinaryOperator.BITWISE_AND,
                right=self._parse_equality(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_equality(self) -> Expression:
        expression = self._parse_comparison()

        while self._check(TokenKind.EQUAL_EQUAL) or self._check(TokenKind.BANG_EQUAL):
            operator_token = self._advance()
            operator = (
                BinaryOperator.EQUAL
                if operator_token.kind is TokenKind.EQUAL_EQUAL
                else BinaryOperator.NOT_EQUAL
            )
            expression = BinaryExpression(
                left=expression,
                operator=operator,
                right=self._parse_comparison(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_comparison(self) -> Expression:
        expression = self._parse_shift()
        operators = {
            TokenKind.LESS: BinaryOperator.LESS,
            TokenKind.LESS_EQUAL: BinaryOperator.LESS_EQUAL,
            TokenKind.GREATER: BinaryOperator.GREATER,
            TokenKind.GREATER_EQUAL: BinaryOperator.GREATER_EQUAL,
        }

        while self._peek().kind in operators:
            operator_token = self._advance()
            expression = BinaryExpression(
                left=expression,
                operator=operators[operator_token.kind],
                right=self._parse_shift(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_shift(self) -> Expression:
        expression = self._parse_additive()

        while self._check(TokenKind.LEFT_SHIFT) or self._check(TokenKind.RIGHT_SHIFT):
            operator_token = self._advance()
            operator = (
                BinaryOperator.SHIFT_LEFT
                if operator_token.kind is TokenKind.LEFT_SHIFT
                else BinaryOperator.SHIFT_RIGHT
            )
            expression = BinaryExpression(
                left=expression,
                operator=operator,
                right=self._parse_additive(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_additive(self) -> Expression:
        expression = self._parse_term()

        while self._check(TokenKind.PLUS) or self._check(TokenKind.MINUS):
            operator_token = self._advance()
            operator = (
                BinaryOperator.ADD
                if operator_token.kind is TokenKind.PLUS
                else BinaryOperator.SUBTRACT
            )
            expression = BinaryExpression(
                left=expression,
                operator=operator,
                right=self._parse_term(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_term(self) -> Expression:
        expression = self._parse_unary()
        operators = {
            TokenKind.STAR: BinaryOperator.MULTIPLY,
            TokenKind.SLASH: BinaryOperator.DIVIDE,
            TokenKind.PERCENT: BinaryOperator.REMAINDER,
        }

        while self._peek().kind in operators:
            operator_token = self._advance()
            expression = BinaryExpression(
                left=expression,
                operator=operators[operator_token.kind],
                right=self._parse_unary(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )

        return expression

    def _parse_unary(self) -> Expression:
        operators = {
            TokenKind.MINUS: UnaryOperator.NEGATE,
            TokenKind.TILDE: UnaryOperator.BITWISE_NOT,
            TokenKind.BANG: UnaryOperator.LOGICAL_NOT,
            TokenKind.AMPERSAND: UnaryOperator.ADDRESS_OF,
            TokenKind.STAR: UnaryOperator.DEREFERENCE,
        }
        if self._peek().kind in operators:
            operator_token = self._advance()
            return UnaryExpression(
                operator=operators[operator_token.kind],
                operand=self._parse_unary(),
                location=SourceLocation(
                    line=operator_token.line,
                    column=operator_token.column,
                ),
            )
        return self._parse_postfix()

    def _parse_postfix(self) -> Expression:
        expression = self._parse_primary()
        while self._check(TokenKind.DOT) or self._check(TokenKind.LEFT_BRACKET):
            if self._check(TokenKind.DOT):
                self._advance()
                field = self._consume(TokenKind.IDENTIFIER)
                expression = FieldAccessExpression(
                    base=expression,
                    field=field.lexeme,
                    location=SourceLocation(line=field.line, column=field.column),
                )
            else:
                bracket = self._advance()
                index = self._parse_expression()
                self._consume(TokenKind.RIGHT_BRACKET)
                expression = IndexExpression(
                    base=expression,
                    index=index,
                    location=SourceLocation(line=bracket.line, column=bracket.column),
                )
        return expression

    def _parse_primary(self) -> Expression:
        if self._check(TokenKind.FNREF):
            start = self._advance()
            self._consume(TokenKind.LEFT_PAREN)
            name = self._consume(TokenKind.IDENTIFIER)
            self._consume(TokenKind.RIGHT_PAREN)
            return FunctionReference(name.lexeme, SourceLocation(start.line, start.column))
        if self._check(TokenKind.INVOKE):
            start = self._advance()
            self._consume(TokenKind.LEFT_PAREN)
            callee = self._parse_expression()
            args = []
            while self._check(TokenKind.COMMA):
                self._advance()
                args.append(self._parse_expression())
            self._consume(TokenKind.RIGHT_PAREN)
            return CallExpression("invoke", tuple(args), SourceLocation(start.line, start.column), callee)
        if self._peek().kind in {
            TokenKind.STRING, TokenKind.BYTE_STRING, TokenKind.C_STRING,
            TokenKind.CHARACTER, TokenKind.BYTE_CHARACTER,
        }:
            token = self._advance()
            location = SourceLocation(line=token.line, column=token.column)
            if token.kind in {TokenKind.CHARACTER, TokenKind.BYTE_CHARACTER}:
                assert isinstance(token.value, int)
                return CharacterLiteral(
                    token.value, token.kind is TokenKind.BYTE_CHARACTER, location,
                )
            assert isinstance(token.value, bytes)
            return StringLiteral(token.value, location)

        if self._check(TokenKind.LEFT_BRACKET):
            bracket = self._advance()
            elements = []
            repeat_count = None
            if not self._check(TokenKind.RIGHT_BRACKET):
                elements.append(self._parse_expression())
                if self._check(TokenKind.SEMICOLON):
                    self._advance()
                    repeat_count = self._parse_array_count()
                else:
                    while self._check(TokenKind.COMMA):
                        self._advance()
                        if self._check(TokenKind.RIGHT_BRACKET):
                            break
                        elements.append(self._parse_expression())
            self._consume(TokenKind.RIGHT_BRACKET)
            return ArrayLiteralExpression(
                elements=tuple(elements),
                repeat_count=repeat_count,
                location=SourceLocation(line=bracket.line, column=bracket.column),
            )

        if self._peek().kind in {
            TokenKind.BITCAST,
            TokenKind.WIDEN,
            TokenKind.TRUNCATE,
            TokenKind.TO_ADDRESS,
            TokenKind.FROM_ADDRESS,
            TokenKind.PTRCAST,
        }:
            return self._parse_conversion_expression()

        if self._check(TokenKind.LEN):
            token = self._advance()
            self._consume(TokenKind.LEFT_PAREN)
            operand = self._parse_expression()
            self._consume(TokenKind.RIGHT_PAREN)
            return LengthExpression(operand, SourceLocation(token.line, token.column))

        if self._peek().kind in {TokenKind.SIZEOF, TokenKind.ALIGNOF}:
            return self._parse_layout_query_expression()

        if self._check(TokenKind.VOLATILE_LOAD):
            return self._parse_volatile_load_expression()

        if self._check(TokenKind.ATOMIC_LOAD):
            return self._parse_atomic_load_expression()

        if self._check(TokenKind.ATOMIC_EXCHANGE):
            return self._parse_atomic_exchange_expression()

        if self._check(TokenKind.ATOMIC_COMPARE_EXCHANGE):
            return self._parse_atomic_compare_exchange_expression()

        if self._peek().kind in _ATOMIC_FETCH_OPERATORS:
            return self._parse_atomic_fetch_expression()

        if self._check(TokenKind.LEFT_PAREN):
            self._advance()
            expression = self._parse_expression()
            self._consume(TokenKind.RIGHT_PAREN)
            return expression

        if self._check(TokenKind.IDENTIFIER):
            token = self._advance()
            location = SourceLocation(line=token.line, column=token.column)
            if self._check(TokenKind.LEFT_BRACE):
                self._advance()
                fields = []
                if not self._check(TokenKind.RIGHT_BRACE):
                    while True:
                        field = self._consume(TokenKind.IDENTIFIER)
                        self._consume(TokenKind.COLON)
                        fields.append(
                            FieldInitializer(
                                name=field.lexeme,
                                expression=self._parse_expression(),
                                location=SourceLocation(
                                    line=field.line,
                                    column=field.column,
                                ),
                            )
                        )
                        if not self._check(TokenKind.COMMA):
                            break
                        self._advance()
                        if self._check(TokenKind.RIGHT_BRACE):
                            break
                self._consume(TokenKind.RIGHT_BRACE)
                return StructLiteralExpression(
                    type_syntax=NamedTypeSyntax(name=token.lexeme, location=location),
                    fields=tuple(fields),
                    location=location,
                )
            if self._check(TokenKind.LEFT_PAREN):
                self._advance()
                arguments = []
                if not self._check(TokenKind.RIGHT_PAREN):
                    while True:
                        arguments.append(self._parse_expression())
                        if not self._check(TokenKind.COMMA):
                            break
                        self._advance()
                self._consume(TokenKind.RIGHT_PAREN)
                if token.lexeme == "view":
                    if len(arguments) == 1:
                        return ViewExpression(arguments[0], None, None, location)
                    if len(arguments) == 3:
                        return ViewExpression(*arguments, location)
                    self._error(token, "view expects one or three arguments")
                return CallExpression(
                    name=token.lexeme,
                    arguments=tuple(arguments),
                    location=location,
                )
            if self._check(TokenKind.COLON) and self._tokens[self._current+1].kind is TokenKind.COLON:
                self._advance()
                self._advance()
                member = self._consume(TokenKind.IDENTIFIER)
                return NameExpression(f"{token.lexeme}::{member.lexeme}", location)
            return NameExpression(
                name=token.lexeme,
                location=location,
            )

        if self._check(TokenKind.TRUE) or self._check(TokenKind.FALSE):
            token = self._advance()
            return BooleanLiteral(value=token.kind is TokenKind.TRUE)

        if not self._check(TokenKind.INTEGER):
            token = self._peek()
            found = repr(token.lexeme) if token.lexeme else "end of file"
            self._error(token, f"expected expression, found {found}")
        token = self._consume(TokenKind.INTEGER)
        assert token.value is not None
        return IntegerLiteral(
            value=token.value,
            location=SourceLocation(line=token.line, column=token.column),
            spelling=token.lexeme,
        )

    def _parse_conversion_expression(self) -> ConversionExpression:
        operator_token = self._advance()
        operators = {
            TokenKind.BITCAST: ConversionOperator.BITCAST,
            TokenKind.WIDEN: ConversionOperator.WIDEN,
            TokenKind.TRUNCATE: ConversionOperator.TRUNCATE,
            TokenKind.TO_ADDRESS: ConversionOperator.TO_ADDRESS,
            TokenKind.FROM_ADDRESS: ConversionOperator.FROM_ADDRESS,
            TokenKind.PTRCAST: ConversionOperator.PTRCAST,
        }
        operator = operators[operator_token.kind]
        target_type = None
        if operator is not ConversionOperator.TO_ADDRESS:
            self._consume(TokenKind.LESS)
            target_type = self._parse_type()
            self._consume(TokenKind.GREATER)
        self._consume(TokenKind.LEFT_PAREN)
        operand = self._parse_expression()
        self._consume(TokenKind.RIGHT_PAREN)
        return ConversionExpression(
            operator=operator,
            target_type_syntax=target_type,
            operand=operand,
            location=SourceLocation(
                line=operator_token.line,
                column=operator_token.column,
            ),
        )

    def _parse_layout_query_expression(self) -> LayoutQueryExpression:
        operator_token = self._advance()
        operator = (
            LayoutOperator.SIZEOF
            if operator_token.kind is TokenKind.SIZEOF
            else LayoutOperator.ALIGNOF
        )
        self._consume(TokenKind.LESS)
        type_syntax = self._parse_type()
        self._consume(TokenKind.GREATER)
        self._consume(TokenKind.LEFT_PAREN)
        self._consume(TokenKind.RIGHT_PAREN)
        return LayoutQueryExpression(
            operator=operator,
            type_syntax=type_syntax,
            location=SourceLocation(
                line=operator_token.line,
                column=operator_token.column,
            ),
        )

    def _parse_volatile_load_expression(self) -> VolatileLoadExpression:
        token = self._consume(TokenKind.VOLATILE_LOAD)
        self._consume(TokenKind.LEFT_PAREN)
        pointer = self._parse_expression()
        self._consume(TokenKind.RIGHT_PAREN)
        return VolatileLoadExpression(
            pointer=pointer,
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_atomic_load_expression(self) -> AtomicLoadExpression:
        token = self._consume(TokenKind.ATOMIC_LOAD)
        self._consume(TokenKind.LEFT_PAREN)
        pointer = self._parse_expression()
        self._consume(TokenKind.COMMA)
        order = self._parse_memory_order()
        self._consume(TokenKind.RIGHT_PAREN)
        return AtomicLoadExpression(
            pointer=pointer,
            order=order,
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_atomic_exchange_expression(self) -> AtomicExchangeExpression:
        token = self._consume(TokenKind.ATOMIC_EXCHANGE)
        self._consume(TokenKind.LEFT_PAREN)
        pointer = self._parse_expression()
        self._consume(TokenKind.COMMA)
        value = self._parse_expression()
        self._consume(TokenKind.COMMA)
        order = self._parse_memory_order()
        self._consume(TokenKind.RIGHT_PAREN)
        return AtomicExchangeExpression(
            pointer=pointer,
            value=value,
            order=order,
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_atomic_compare_exchange_expression(
        self,
    ) -> AtomicCompareExchangeExpression:
        token = self._consume(TokenKind.ATOMIC_COMPARE_EXCHANGE)
        self._consume(TokenKind.LEFT_PAREN)
        pointer = self._parse_expression()
        self._consume(TokenKind.COMMA)
        expected = self._parse_expression()
        self._consume(TokenKind.COMMA)
        desired = self._parse_expression()
        self._consume(TokenKind.COMMA)
        success_order = self._parse_memory_order()
        self._consume(TokenKind.COMMA)
        failure_order = self._parse_memory_order()
        self._consume(TokenKind.RIGHT_PAREN)
        return AtomicCompareExchangeExpression(
            pointer=pointer,
            expected=expected,
            desired=desired,
            success_order=success_order,
            failure_order=failure_order,
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_atomic_fetch_expression(self) -> AtomicFetchExpression:
        token = self._advance()
        operator = _ATOMIC_FETCH_OPERATORS[token.kind]
        self._consume(TokenKind.LEFT_PAREN)
        pointer = self._parse_expression()
        self._consume(TokenKind.COMMA)
        operand = self._parse_expression()
        self._consume(TokenKind.COMMA)
        order = self._parse_memory_order()
        self._consume(TokenKind.RIGHT_PAREN)
        return AtomicFetchExpression(
            operator=operator,
            pointer=pointer,
            operand=operand,
            order=order,
            location=SourceLocation(line=token.line, column=token.column),
        )

    def _parse_memory_order(self) -> MemoryOrder:
        token = self._peek()
        if token.kind not in _MEMORY_ORDERS:
            found = repr(token.lexeme) if token.lexeme else "end of file"
            self._error(token, f"expected memory order, found {found}")
        self._advance()
        return _MEMORY_ORDERS[token.kind]

    def _consume(self, kind: TokenKind) -> Token:
        token = self._peek()
        if token.kind is not kind:
            expected = _TOKEN_NAMES.get(kind, kind.name)
            found = repr(token.lexeme) if token.lexeme else "end of file"
            self._error(token, f"expected {expected}, found {found}")
        return self._advance()

    def _check(self, kind: TokenKind) -> bool:
        return self._peek().kind is kind

    def _advance(self) -> Token:
        token = self._peek()
        self._current += 1
        return token

    def _peek(self) -> Token:
        return self._tokens[self._current]

    @staticmethod
    def _error(token: Token, message: str) -> None:
        raise ParserError(f"{token.line}:{token.column}: {message}")


def parse(tokens: list[Token]) -> Program:
    """Parse a complete MyLang program."""

    return _Parser(tokens).parse_program()
