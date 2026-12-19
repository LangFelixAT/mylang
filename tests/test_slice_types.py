"""Checked slice front end. These tests never emit assembly or run native code."""

from pathlib import Path

import pytest

from compiler.ast import SliceTypeSyntax, ViewExpression
from compiler.interfaces import Interfaces
from compiler.lexer import tokenize
from compiler.parser import ParserError, parse
from compiler.semantic import SemanticError, analyze
from compiler.types import ConstType, PointerType, SliceType, U8, U64


def checked(source):
    program = parse(tokenize(source))
    return program, analyze(program, require_main=False)


def test_descriptor_and_nested_type_queries():
    tokens = tokenize("""
        constexpr u64 SIZE = sizeof<slice<slice<u8>>>();
        constexpr u64 ALIGN = alignof<slice<const u8>>();
        u64 width(slice<const u8> data) { return len(data) >> 1; }
    """)
    program = parse(tokens)
    assert parse(tokens) == program
    analysis = analyze(program, require_main=False)
    assert analysis.named_constant("SIZE").value == 16
    assert analysis.named_constant("ALIGN").value == 8
    syntax = program.functions[0].parameters[0].type_syntax
    assert isinstance(syntax, SliceTypeSyntax)
    descriptor = analysis.resolve(syntax)
    assert descriptor == SliceType(ConstType(U8))
    assert descriptor.name == "slice<const u8>"
    layout = analysis.layout_of(descriptor)
    assert [(f.name, f.offset, f.type) for f in layout.fields] == [
        ("data", 0, PointerType(ConstType(U8))),
        ("length", 8, U64),
    ]


def test_contextual_view_and_bounds():
    p, a = checked("""
        struct Record { u64 view; }
        u64 length([4]u8 data, u64 offset) {
            slice<u8> view = view(data);
            slice<const u8> rest = view(view, offset, len(view) - offset);
            return len(rest);
        }
    """)
    first, second, _ = p.functions[0].body.statements
    assert isinstance(first.initializer, ViewExpression)
    assert first.initializer.count is first.initializer.start is None
    assert a.type_of(first.initializer) == SliceType(U8)
    assert a.type_of(second.initializer.start) == U64
    assert a.type_of(second.initializer.count) == U64


@pytest.mark.parametrize("source", [
    "u64 f([0]u8 a) { return len(view(a, 0, 0)); }",
    "u64 f([4]u8 a) { return len(view(a, len(a), 0)); }",
    "u64 f([2]u8 a, slice<u8> s) { return widen<u64>(a[len(s)]); }",
    "u64 f(slice<[4]u8> a) { constexpr u64 n = len(a[0]); return n; }",
    "u8 f(slice<slice<u8>> a) { return a[0][1]; }",
    "u8 f([2][3]u8 a) { view(a)[0][0] = 9; return a[0][0]; }",
    "u8 f(const slice<u8> a) { a[0] = 1; return a[0]; }",
    "u8 f(slice<u8> a) { *u8 p = &a[0]; return *p; }",
    "u8 f(*[4]u8 p) { return view(*p)[1]; }",
    "u8 f(slice<const u8> a) { *const u8 p = &a[0]; return *p; }",
    'slice<const u8> f() { return view("hé"); }',
    "alias Bytes = slice<u8>; Bytes f(Bytes a) { return view(a, 1, 0); }",
    "struct Node { slice<Node> children; } u64 f(Node n) { return len(n.children); }",
    "struct S { [3]u8 xs; } u8 f(S s) { return view(s.xs)[0]; }",
    "slice<const u8> f(slice<u8> s) { return s; }",
    "slice<u8> f(slice<u8> s) { return s; } u8 g(slice<u8> s) { return f(s)[1]; }",
])
def test_valid_slices(source):
    checked(source)


@pytest.mark.parametrize(("source", "message"), [
    ("u64 f(*u8 p) { return len(view(p)); }", "array or slice"),
    ("u64 f(slice<u8> s) { return len(view(s)); }", "requires start and count"),
    ("u64 f(slice<u8> s) { return s.length; }", "no field"),
    ("u64 f(slice<u8> s) { s.length = 5; return 0; }", "no field"),
    ("*u8 f(slice<u8> s) { return s.data; }", "no field"),
    ("alias S = slice<u8>; S f(*u8 p) { return S {data:p,length:9}; }", "not a struct"),
    ("u64 f(slice<u8> s) { constexpr u64 n = len(s); return n; }", "runtime value"),
    ("u64 f(slice<u8> s) { [len(s)]u8 a = []; return 0; }", "runtime value"),
    ("u64 f(slice<u8> s) { constexpr bool b = true || len(s) == 1; return 0; }", "runtime value"),
    ("u8 f(slice<u8> s) { return s[false]; }", "slice index"),
    ("u64 f([4]u8 a) { return len(view(a, false, 1)); }", "view start"),
    ("u64 f([4]u8 a, i64 n) { return len(view(a, 0, n)); }", "view count"),
    ("u64 f([4]u8 a) { return len(view(a, 4, 1)); }", "outside"),
    ("u64 f([4]u8 a) { return len(view(a, 18446744073709551615, 2)); }", "outside"),
    ("u64 f([4]u8 a) { return len(view(a, 1, len(a))); }", "outside"),
    ("u8 f(slice<const u8> s) { s[0] = 2; return 1; }", "const storage"),
    ("u8 f(const [4]u8 a) { view(a)[0] = 2; return 1; }", "const storage"),
    ('slice<u8> f() { return view("abc"); }', "cannot return"),
    ("slice<u8> f(slice<const u8> s) { return s; }", "cannot return"),
    ("slice<*const u8> f(slice<*u8> s) { return s; }", "cannot return"),
    ("[2]u8 f() { return [1,2]; } u64 g() { return len(view(f())); }", "storage location"),
    ("u64 view() { return 1; }", "reserved"),
    ('extern "win64" u64 f(slice<u8> s);', "aggregate"),
    ('extern "win64" slice<u8> f();', "aggregate"),
])
def test_invalid_slices(source, message):
    with pytest.raises(SemanticError, match=message):
        checked(source)


@pytest.mark.parametrize("source", [
    "slice<> f() {", "slice<slice<u8> f() {",
    "u64 f(){return len(view());}", "u64 f(){return len(view(a,1));}",
    "u64 f(){return len(view(a,1,2,3));}",
])
def test_invalid_syntax(source):
    with pytest.raises(ParserError):
        parse(tokenize(source))


def test_cross_unit_slice_element_layouts():
    units = Interfaces()
    for field in ("u8", "i64"):
        p, a = checked(
            f"struct Item {{ {field} value; }} "
            'extern "mylang" u64 total(slice<const Item> input);'
        )
        if field == "u8":
            units.add(Path("first.my"), p, a)
        else:
            with pytest.raises(SemanticError, match="incompatible declarations"):
                units.add(Path("second.my"), p, a)
