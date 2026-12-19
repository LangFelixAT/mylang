"""Native and diagnostic coverage for enum values and scoped switch arms."""

from pathlib import Path
import subprocess
import pytest
from compiler.driver import check_units, build, DriverError
from compiler.__main__ import main


def run(source, folder, level):
    path = folder / "test.my"
    path.write_text(source)
    exe = folder / "result.exe"
    build(check_units([path], library=False), exe, [], [], optimize=level)
    return subprocess.run([exe], timeout=10).returncode


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize(
    "source",
    [
        (Path(__file__).parents[1] / "examples/states.my").read_text(),
        """enum Result { Fail, Ok, }
    constexpr Result SUCCESS = Result::Ok;
    Result status = SUCCESS;
    i64 main(){
        switch(status){
            case Result::Fail: {return 1;}
            case SUCCESS: {return 42;}
            default: {return 2;}
        }
    }""",
        """i64 main(){
        i64 sum = 0;
        for (i64 i=0; i<10; i=i+1) {
            switch(i){
               case 0: {continue;}
               case 3: {break;}
               default: {sum=sum+21;}
            }
        }
        return sum;
    }""",
        """i64 main(){
        switch(false) {
            case true: {return 9;}
            default: {
                switch(-1){ case -1: {return 42;} }
                return 0;
            }
        }
    }""",
        """i64 main(){u8 x=255; switch(x){ case 1: {return 9;} } return 42;}""",
    ],
)
def test_native_switch(tmp_path, level, source):
    assert run(source, tmp_path, level) == 42


@pytest.mark.parametrize(
    "source, message",
    [
        ("enum K {}", "at least one"),
        ("enum K { A,A }", "duplicate enum"),
        ("enum K { A } alias K = u32;", "duplicate type"),
        ("enum A { X } enum B { X } A a = B::X;", "B"),
        ("enum A { X } A a = A::Y;", "A::Y"),
        ("i64 f(){ switch(1){ case 2: {} case 1+1: {} } return 1; }", "duplicate case"),
        ("i64 f(i64 x){switch(1){case x: {}} return 0;}", "constant expression"),
        ("i64 f(*i64 x){switch(x){case 0: {}} return 0;}", "switch requires"),
        ("i64 f(){switch(1){case true: {}} return 0;}", "case type"),
        ("i64 f(){switch(1){default: {}} return 0;}", "at least one case"),
    ],
)
def test_rejected(tmp_path, source, message):
    p = tmp_path / "invalid.my"
    p.write_text(source)
    with pytest.raises(DriverError, match=message):
        check_units([p], library=True)


def test_interface_discriminants(tmp_path):
    a, b = tmp_path / "a.my", tmp_path / "b.my"
    a.write_text('enum Status { Ok, Err } extern "mylang" Status result();')
    b.write_text(
        'enum Status { Err, Ok } export "mylang" Status result(){return Status::Ok;}'
    )
    with pytest.raises(DriverError, match="incompatible"):
        check_units([a, b], library=True)


def test_cli_exposes_ir_and_optimization(tmp_path):
    src = Path(__file__).parents[1] / "examples/states.my"
    for level in ("-O0", "-O1"):
        out = tmp_path / "program.ir"
        assert main([str(src), level, "--emit-ir", "-o", str(out)]) == 0
        assert "call @next" in out.read_text()
