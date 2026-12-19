"""Function pointers, static dispatch tables, nested calls and ABI checks."""

from pathlib import Path
import subprocess
import pytest

from compiler.driver import check_units, build, DriverError
from compiler.lexer import tokenize
from compiler.parser import parse, ParserError
from compiler.semantic import analyze, SemanticError
from compiler.codegen import generate
from compiler.ir import emit_ir


def unit(text):
    p = parse(tokenize(text))
    return p, analyze(p, require_main=False)


PROGRAMS = [
    (Path(__file__).parents[1] / "examples/callbacks.my").read_text(),
    """
    alias F = fnptr(i64):i64;
    i64 inc(i64 x){return x+1;}
    i64 dec(i64 x){return x-1;}
    F selected = fnref(inc);
    i64 change(){selected=fnref(dec);return 41;}
    i64 main(){return invoke(selected,change());}
    """,
    """
    struct Pair {i64 a; i64 b;}
    Pair calc(i64 a,i64 b,i64 c,i64 d,i64 e,i64 f,i64 g) {
        return Pair { a:a+b+c+d, b:e+f+g };
    }
    i64 main() {
        fnptr(i64,i64,i64,i64,i64,i64,i64):Pair f=fnref(calc);
        Pair result=invoke(f,1,2,3,4,5,6,21);
        return result.a+result.b;
    }
    """,
    """
    fnptr():i64 choose(){return fnref(answer);}
    i64 answer(){return 42;}
    i64 main(){return invoke(choose());}
    """,
    """
    alias F=fnptr(i64):i64;
    struct Work {F call;}
    i64 double(i64 x){return x*2;}
    i64 main(){
        Work item=Work{call:fnref(double)};
        if(item.call != fnref(double)){return 1;}
        return 2+invoke(item.call,20);
    }
    """,
]


@pytest.mark.parametrize("source", PROGRAMS)
@pytest.mark.parametrize("level", [0, 1])
def test_lower_callback(source, level):
    p, a = unit(source)
    asm = generate(p, a, optimize=level)
    assert "call r11" in asm
    assert "invoke(" in emit_ir(p, a, optimize=level)
    if "operations" in source:
        assert ".quad multiply" in asm
    if "change()" in source:
        main = asm.split("main:")[1]
        assert (
            main.index("[rip + selected]")
            < main.index("call change")
            < main.index("call r11")
        )
    if "Pair" in source:
        assert "mov r11, qword ptr [r10 + 64]" in asm


@pytest.mark.parametrize(
    "source, message",
    [
        ("i64 f(){return invoke(1);}", "function pointer"),
        ("fnptr():i64 g=fnref(missing);", "unknown function"),
        ("i64 f(){return invoke(fnref(f),2);}", "expects 0"),
        ("i64 f(bool b){return invoke(fnref(f),2);}", "bool"),
        ("i64 f(){return 0;} fnptr(i64):i64 p=fnref(f);", "fnptr"),
        ("i64 f(){return 0;} fnptr():u32 p=fnref(f);", "fnptr"),
        ('extern "win64" i64 f(); fnptr():i64 x=fnref(f);', "MyLang ABI"),
        ('extern "win64" i64 f(fnptr():i64 p);', "win64 callback"),
        ("alias F=fnptr(F):i64;", "cyclic alias"),
        ("alias F=fnptr():const u8;", "cannot be const"),
        ("alias F=fnptr(Missing):i64;", "unknown type"),
        ("i64 f(fnptr(i64):i64 g){return *g;}", "pointer"),
        ("alias F=fnptr(i64)i64;", "expected"),
    ],
)
def test_reject(source, message):
    with pytest.raises((SemanticError, ParserError), match=message):
        unit(source)


def test_transitive_signature(tmp_path):
    a, b = tmp_path / "a.my", tmp_path / "b.my"
    a.write_text('struct S {i32 x;} extern "mylang" i64 apply(fnptr(S):i64 f);')
    b.write_text(
        'struct S {u32 x;} export "mylang" i64 apply(fnptr(S):i64 f){return 0;}'
    )
    with pytest.raises(DriverError, match="incompatible"):
        check_units([a, b], library=True)


@pytest.mark.parametrize("source", PROGRAMS)
@pytest.mark.parametrize("level", [0, 1])
def test_native_callbacks(source, level, tmp_path):
    src = tmp_path / "callbacks.my"
    src.write_text(source)
    exe = tmp_path / "callbacks.exe"
    build(check_units([src], library=False), exe, [], [], optimize=level)
    assert subprocess.run([exe], timeout=10).returncode == 42
