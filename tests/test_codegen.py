from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from compiler.codegen import generate
from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import analyze


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_generates_a_function_that_returns_an_integer() -> None:
    program = parse(tokenize("i64 main() { return 42; }"))

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    mov rax, 42
    ret
"""
    )


def test_layout_queries_generate_immediate_constants() -> None:
    program = parse(
        tokenize(
            """struct Header {
    u8 tag;
    i64 payload;
}

i64 main() {
    return bitcast<i64>(
        sizeof<Header>() + alignof<Header>() + sizeof<[0]i64>()
    );
}
"""
        )
    )

    assembly = generate(program)

    assert "mov rax, 16" in assembly
    assert "mov rax, 8" in assembly
    assert "mov rax, 0" in assembly


def test_volatile_accesses_use_exactly_one_width_specific_memory_operation() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i8 signed_byte = 0;
    u8 byte = 0;
    i16 signed_word = 0;
    u16 word = 0;
    i32 signed_dword = 0;
    u32 dword = 0;
    u64 qword = 0;
    *u64 pointer = &qword;
    **u64 pointer_slot = &pointer;
    i8 a = volatile_load(&signed_byte);
    u8 b = volatile_load(&byte);
    i16 c = volatile_load(&signed_word);
    u16 d = volatile_load(&word);
    i32 e = volatile_load(&signed_dword);
    u32 f = volatile_load(&dword);
    u64 g = volatile_load(&qword);
    *u64 h = volatile_load(pointer_slot);
    volatile_store(&signed_byte, -1);
    volatile_store(&byte, 1);
    volatile_store(&signed_word, -1);
    volatile_store(&word, 1);
    volatile_store(&signed_dword, -1);
    volatile_store(&dword, 1);
    volatile_store(&qword, 1);
    volatile_store(pointer_slot, pointer);
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert assembly.count("movsx rax, byte ptr [rax]") == 1
    assert assembly.count("movzx rax, byte ptr [rax]") == 1
    assert assembly.count("movsx rax, word ptr [rax]") == 1
    assert assembly.count("movzx rax, word ptr [rax]") == 1
    assert assembly.count("movsxd rax, dword ptr [rax]") == 1
    assert assembly.count("mov eax, dword ptr [rax]") == 1
    assert assembly.count("mov rax, qword ptr [rax]") == 2
    assert assembly.count("mov byte ptr [rcx], al") == 2
    assert assembly.count("mov word ptr [rcx], ax") == 2
    assert assembly.count("mov dword ptr [rcx], eax") == 2
    assert assembly.count("mov qword ptr [rcx], rax") == 2


def test_volatile_store_evaluates_call_operands_left_to_right() -> None:
    program = parse(
        tokenize(
            """*u32 pointer(*u32 value) {
    return value;
}

u32 stored_value() {
    return 42;
}

i64 main() {
    u32 target = 0;
    volatile_store(pointer(&target), stored_value());
    return widen<i64>(volatile_load(&target));
}
"""
        )
    )

    assembly = generate(program)
    main_assembly = assembly[assembly.index("main:") :]

    assert main_assembly.index("call pointer") < main_assembly.index(
        "call stored_value"
    )


def test_generates_width_specific_x86_64_atomic_operations_and_fences() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    u8 byte = 1;
    u16 word = 2;
    u32 dword = 3;
    u64 qword = 4;
    atomic_load(&byte, relaxed);
    atomic_load(&word, acquire);
    atomic_store(&dword, 5, release);
    atomic_store(&qword, 6, seq_cst);
    atomic_exchange(&byte, 7, acq_rel);
    atomic_compare_exchange(&word, 2, 8, seq_cst, acquire);
    atomic_fetch_add(&dword, 1, relaxed);
    atomic_fetch_sub(&qword, 1, release);
    atomic_fetch_and(&qword, 15, acquire);
    atomic_fetch_or(&qword, 16, acq_rel);
    atomic_fetch_xor(&qword, 3, seq_cst);
    compiler_fence(acquire);
    thread_fence(release);
    thread_fence(seq_cst);
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert "movzx rax, byte ptr [rax]" in assembly
    assert "movzx rax, word ptr [rax]" in assembly
    assert "mov dword ptr [rcx], eax" in assembly
    assert "xchg qword ptr [rcx], rax" in assembly
    assert "xchg byte ptr [rcx], al" in assembly
    assert "lock cmpxchg word ptr [rcx], dx" in assembly
    assert "lock xadd dword ptr [rcx], eax" in assembly
    assert "neg rax" in assembly
    assert "lock xadd qword ptr [rcx], rax" in assembly
    assert assembly.count("lock cmpxchg qword ptr [rcx], r8") == 3
    assert "# compiler_fence acquire" in assembly
    assert "# thread_fence release (no x86-64 instruction required)" in assembly
    assert "mfence" in assembly
    assert "ud2" in assembly


def test_atomic_operations_evaluate_call_operands_left_to_right() -> None:
    program = parse(
        tokenize(
            """*u64 pointer(*u64 value) {
    return value;
}

u64 expected() {
    return 1;
}

u64 desired() {
    return 42;
}

i64 main() {
    u64 value = 1;
    atomic_compare_exchange(
        pointer(&value), expected(), desired(), seq_cst, acquire
    );
    return bitcast<i64>(value);
}
"""
        )
    )

    assembly = generate(program)
    main_assembly = assembly[assembly.index("main:") :]

    pointer_call = main_assembly.index("call pointer")
    expected_call = main_assembly.index("call expected")
    desired_call = main_assembly.index("call desired")
    assert pointer_call < expected_call < desired_call
    assert desired_call < main_assembly.index("test rcx, 7", desired_call)


def test_generates_x86_64_bitwise_instructions() -> None:
    program = parse(
        tokenize(
            """u64 combine(u64 a, u64 b, u64 c, u64 d) {
    return (a & b) | (c ^ ~d);
}

i64 main() {
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert "and rax, rcx" in assembly
    assert "xor rax, rcx" in assembly
    assert "or rax, rcx" in assembly
    assert "not rax" in assembly


def test_generates_guarded_x86_64_shift_instructions() -> None:
    program = parse(
        tokenize(
            """u64 left(u64 value, u64 count) {
    return value << count;
}

u64 logical_right(u64 value, u64 count) {
    return value >> count;
}

i64 arithmetic_right(i64 value, u64 count) {
    return value >> count;
}

i64 main() {
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert "shl rax, cl" in assembly
    assert "shr rax, cl" in assembly
    assert "sar rax, cl" in assembly
    assert assembly.count("cmp rcx, 64") == 3
    assert assembly.count("cmovae rax, rdx") == 3


def test_bitcast_generates_no_conversion_instruction() -> None:
    program = parse(
        tokenize(
            """u64 as_unsigned(i64 value) {
    return bitcast<u64>(value);
}

i64 main() {
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
as_unsigned:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov qword ptr [rbp - 8], rdi
    mov rax, qword ptr [rbp - 8]
    mov rsp, rbp
    pop rbp
    ret
main:
    mov rax, 42
    ret
"""
    )


def test_named_width_conversions_normalize_memory_reads_and_narrow_results() -> None:
    program = parse(
        tokenize(
            """u64 make_wide(u8 value) {
    return widen<u64>(value);
}

u8 take_unsigned_low_byte(u64 value) {
    return truncate<u8>(value);
}

i8 take_signed_low_byte(i64 value) {
    return truncate<i8>(value);
}

i64 main() {
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    wide_body = assembly.split("make_wide:", 1)[1].split("take_unsigned_low_byte:", 1)[
        0
    ]
    assert wide_body.count("movzx rax, al") == 1
    assert "movsx" not in wide_body
    assert "movzx rax, al" in assembly
    assert "movsx rax, al" in assembly


def test_canonicalizes_eight_bit_arithmetic_and_complement_results() -> None:
    program = parse(
        tokenize(
            """u8 add_unsigned(u8 left, u8 right) {
    return left + right;
}

i8 complement_signed(i8 value) {
    return ~value;
}

i64 main() {
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert "add rax, rcx\n    movzx rax, al" in assembly
    assert "not rax\n    movsx rax, al" in assembly


def test_generates_defined_signed_and_unsigned_division_and_remainder() -> None:
    program = parse(
        tokenize(
            """i64 signed_divide(i64 dividend, i64 divisor) {
    return dividend / divisor;
}

i64 signed_remainder(i64 dividend, i64 divisor) {
    return dividend % divisor;
}

u32 unsigned_divide(u32 dividend, u32 divisor) {
    return dividend / divisor;
}

u32 unsigned_remainder(u32 dividend, u32 divisor) {
    return dividend % divisor;
}

i64 main() {
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    instruction_lines = [line.strip() for line in assembly.splitlines()]
    assert instruction_lines.count("idiv rcx") == 2
    assert instruction_lines.count("div rcx") == 2
    assert assembly.count("cqo") == 2
    assert assembly.count("xor rdx, rdx\n    div rcx") == 2
    assert assembly.count("mov rax, rdx") == 2
    assert "mov rdx, 9223372036854775808" in assembly
    assert "cmp rcx, -1" in assembly
    assert ".Ldivide0:" in assembly
    assert ".Ldivide_end0:" in assembly
    assert "xor rax, rax\n    jmp .Ldivide_end1" in assembly


def test_generates_wrapping_unary_negation_at_the_result_width() -> None:
    program = parse(
        tokenize(
            """i8 minimum_i8() {
    return -128;
}

u8 wrapped_u8() {
    return -1;
}

i64 minimum_i64() {
    return -9223372036854775808;
}

i64 main() {
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert "mov rax, 128\n    neg rax\n    movsx rax, al" in assembly
    assert "mov rax, 1\n    neg rax\n    movzx rax, al" in assembly
    assert "mov rax, 9223372036854775808\n    neg rax" in assembly


def test_canonicalizes_sixteen_and_thirty_two_bit_expression_results() -> None:
    program = parse(
        tokenize(
            """u16 add_u16(u16 left, u16 right) {
    return left + right;
}

i16 complement_i16(i16 value) {
    return ~value;
}

u32 multiply_u32(u32 left, u32 right) {
    return left * right;
}

i32 subtract_i32(i32 left, i32 right) {
    return left - right;
}

i64 main() {
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert "add rax, rcx\n    movzx rax, ax" in assembly
    assert "not rax\n    movsx rax, ax" in assembly
    assert "imul rax, rcx\n    mov eax, eax" in assembly
    assert "mov rax, rcx\n    movsxd rax, eax" in assembly


def test_generates_multiple_functions_and_a_zero_argument_call() -> None:
    program = parse(
        tokenize(
            """i64 answer() {
    return 42;
}

i64 main() {
    return answer();
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
answer:
    mov rax, 42
    ret
main:
    push rbp
    mov rbp, rsp
    call answer
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_an_external_symbol_call_without_a_body() -> None:
    program = parse(
        tokenize(
            """extern "mylang" i64 external_add(i64 left, i64 right);

i64 main() {
    return external_add(20, 22);
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
.extern external_add
main:
    push rbp
    mov rbp, rsp
    mov rax, 20
    push rax
    mov rax, 22
    push rax
    pop rsi
    pop rdi
    call external_add
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_exports_only_explicit_mylang_function_definitions() -> None:
    program = parse(
        tokenize(
            """extern "mylang" i64 assembly_bridge();

export "mylang" i64 exported_add(i64 left, i64 right) {
    return left + right;
}

i64 private_helper() {
    return 0;
}

i64 main() {
    return assembly_bridge();
}
"""
        )
    )

    assembly = generate(program)

    assert ".extern assembly_bridge" in assembly
    assert ".globl exported_add" in assembly
    assert ".globl private_helper" not in assembly
    assert assembly.count("exported_add:") == 1
    assert assembly.count("private_helper:") == 1


def test_generates_win64_register_stack_shadow_and_result_rules() -> None:
    program = parse(
        tokenize(
            """extern "win64" i64 win64_zero();
extern "win64" i64 win64_six(
    i64 a, i64 b, i64 c, i64 d, i64 e, i64 f
);
extern "win64" i8 win64_i8();
extern "win64" bool win64_bool();

i64 call_zero() {
    return win64_zero();
}

i64 call_six() {
    return win64_six(1, 2, 3, 4, 10, 22);
}

i8 call_i8() {
    return win64_i8();
}

bool call_bool() {
    return win64_bool();
}

i64 nested() {
    return 1 + win64_zero();
}

i64 main() {
    return 42;
}
"""
        )
    )

    assembly = generate(program)
    zero_assembly = assembly[assembly.index("call_zero:") : assembly.index("call_six:")]
    six_assembly = assembly[assembly.index("call_six:") : assembly.index("call_i8:")]
    i8_assembly = assembly[assembly.index("call_i8:") : assembly.index("call_bool:")]
    bool_assembly = assembly[assembly.index("call_bool:") : assembly.index("nested:")]
    nested_assembly = assembly[assembly.index("nested:") : assembly.index("main:")]

    assert "sub rsp, 32\n    call win64_zero\n    add rsp, 32" in zero_assembly
    assert "mov rcx, qword ptr [r10 + 40]" in six_assembly
    assert "mov rdx, qword ptr [r10 + 32]" in six_assembly
    assert "mov r8, qword ptr [r10 + 24]" in six_assembly
    assert "mov r9, qword ptr [r10 + 16]" in six_assembly
    assert "sub rsp, 48" in six_assembly
    assert "mov qword ptr [rsp + 32], rax" in six_assembly
    assert "mov qword ptr [rsp + 40], rax" in six_assembly
    assert "call win64_six\n    add rsp, 96" in six_assembly
    assert "call win64_i8\n    add rsp, 32\n    movsx rax, al" in i8_assembly
    assert "call win64_bool\n    add rsp, 32\n    movzx rax, al" in bool_assembly
    assert "sub rsp, 40\n    call win64_zero\n    add rsp, 40" in nested_assembly


def test_generates_parameter_storage_and_register_arguments() -> None:
    program = parse(
        tokenize(
            """i64 add(i64 left, i64 right) {
    return left + right;
}

i64 main() {
    return add(20, 22);
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
add:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov qword ptr [rbp - 8], rdi
    mov qword ptr [rbp - 16], rsi
    mov rax, qword ptr [rbp - 8]
    push rax
    mov rax, qword ptr [rbp - 16]
    pop rcx
    add rax, rcx
    mov rsp, rbp
    pop rbp
    ret
main:
    push rbp
    mov rbp, rsp
    mov rax, 20
    push rax
    mov rax, 22
    push rax
    pop rsi
    pop rdi
    call add
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_a_function_call_statement() -> None:
    program = parse(
        tokenize(
            """i64 helper() {
    return 0;
}

i64 main() {
    helper();
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
helper:
    mov rax, 0
    ret
main:
    push rbp
    mov rbp, rsp
    call helper
    mov rax, 42
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_addition() -> None:
    program = parse(tokenize("i64 main() { return 20 + 22; }"))

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    mov rax, 20
    push rax
    mov rax, 22
    pop rcx
    add rax, rcx
    ret
"""
    )


def test_generates_subtraction_in_left_to_right_order() -> None:
    program = parse(tokenize("i64 main() { return 50 - 8; }"))

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    mov rax, 50
    push rax
    mov rax, 8
    pop rcx
    sub rcx, rax
    mov rax, rcx
    ret
"""
    )


def test_generates_nested_multiplication() -> None:
    program = parse(tokenize("i64 main() { return (2 + 3) * 4; }"))

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    mov rax, 2
    push rax
    mov rax, 3
    pop rcx
    add rax, rcx
    push rax
    mov rax, 4
    pop rcx
    imul rax, rcx
    ret
"""
    )


def test_generates_stack_storage_for_local_variables() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 x = 20;
    i64 y = x + 22;
    return y;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 20
    mov qword ptr [rbp - 8], rax
    mov rax, qword ptr [rbp - 8]
    push rax
    mov rax, 22
    pop rcx
    add rax, rcx
    mov qword ptr [rbp - 16], rax
    mov rax, qword ptr [rbp - 16]
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_code_that_updates_a_local_variable() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 x = 20;
    x = x + 22;
    return x;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 20
    mov qword ptr [rbp - 8], rax
    mov rax, qword ptr [rbp - 8]
    push rax
    mov rax, 22
    pop rcx
    add rax, rcx
    mov qword ptr [rbp - 8], rax
    mov rax, qword ptr [rbp - 8]
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_normalized_boolean_literals() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool enabled = true;
    bool disabled = false;
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 1
    mov qword ptr [rbp - 8], rax
    mov rax, 0
    mov qword ptr [rbp - 16], rax
    mov rax, 42
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_signed_less_than_comparison() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = 20 < 22;
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 20
    push rax
    mov rax, 22
    pop rcx
    cmp rcx, rax
    setl al
    movzx rax, al
    mov qword ptr [rbp - 8], rax
    mov rax, 42
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_short_circuit_logical_operations() -> None:
    program = parse(
        tokenize(
            """bool side_effect() {
    return true;
}

i64 main() {
    bool conjunction = false && side_effect();
    bool disjunction = true || side_effect();
    bool negated = !false;
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert (
        """mov rax, 0
    cmp rax, 0
    je .Llogical_false0
    call side_effect
    jmp .Llogical_end0
.Llogical_false0:
    xor rax, rax
.Llogical_end0:"""
        in assembly
    )
    assert (
        """mov rax, 1
    cmp rax, 0
    jne .Llogical_true1
    call side_effect
    jmp .Llogical_end1
.Llogical_true1:
    mov rax, 1
.Llogical_end1:"""
        in assembly
    )
    assert "mov rax, 0\n    cmp rax, 0\n    sete al\n    movzx rax, al" in assembly


def test_generates_signed_and_unsigned_complete_relational_family() -> None:
    program = parse(
        tokenize(
            """bool signed_greater(i32 left, i32 right) {
    return left > right;
}

bool signed_less_equal(i32 left, i32 right) {
    return left <= right;
}

bool signed_greater_equal(i32 left, i32 right) {
    return left >= right;
}

bool unsigned_greater(u32 left, u32 right) {
    return left > right;
}

bool unsigned_less_equal(u32 left, u32 right) {
    return left <= right;
}

bool unsigned_greater_equal(u32 left, u32 right) {
    return left >= right;
}

i64 main() {
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert "setg al" in assembly
    assert "setle al" in assembly
    assert "setge al" in assembly
    assert "seta al" in assembly
    assert "setbe al" in assembly
    assert "setae al" in assembly


def test_generates_equality_comparison() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = true == false;
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 1
    push rax
    mov rax, 0
    pop rcx
    cmp rcx, rax
    sete al
    movzx rax, al
    mov qword ptr [rbp - 8], rax
    mov rax, 42
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_inequality_comparison() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = true != false;
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 1
    push rax
    mov rax, 0
    pop rcx
    cmp rcx, rax
    setne al
    movzx rax, al
    mov qword ptr [rbp - 8], rax
    mov rax, 42
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_if_else_control_flow() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    if (20 < 22) {
        result = 42;
    } else {
        result = 1;
    }
    return result;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 0
    mov qword ptr [rbp - 8], rax
    mov rax, 20
    push rax
    mov rax, 22
    pop rcx
    cmp rcx, rax
    setl al
    movzx rax, al
    cmp rax, 0
    je .Lelse0
    mov rax, 42
    mov qword ptr [rbp - 8], rax
    jmp .Lend0
.Lelse0:
    mov rax, 1
    mov qword ptr [rbp - 8], rax
.Lend0:
    mov rax, qword ptr [rbp - 8]
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_if_without_else() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    if (true) {
        result = 42;
    }
    return result;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 0
    mov qword ptr [rbp - 8], rax
    mov rax, 1
    cmp rax, 0
    je .Lend0
    mov rax, 42
    mov qword ptr [rbp - 8], rax
.Lend0:
    mov rax, qword ptr [rbp - 8]
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_unique_labels_for_multiple_if_statements() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    if (true) {
        result = 20;
    }
    if (false) {
        result = 22;
    }
    return result;
}
"""
        )
    )

    assembly = generate(program)

    assert assembly.count(".Lend0:") == 1
    assert assembly.count(".Lend1:") == 1
    assert "je .Lend0" in assembly
    assert "je .Lend1" in assembly


def test_generates_while_loop() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    while (result < 42) {
        result = result + 1;
    }
    return result;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 0
    mov qword ptr [rbp - 8], rax
.Lwhile0:
    mov rax, qword ptr [rbp - 8]
    push rax
    mov rax, 42
    pop rcx
    cmp rcx, rax
    setl al
    movzx rax, al
    cmp rax, 0
    je .Lend0
    mov rax, qword ptr [rbp - 8]
    push rax
    mov rax, 1
    pop rcx
    add rax, rcx
    mov qword ptr [rbp - 8], rax
    jmp .Lwhile0
.Lend0:
    mov rax, qword ptr [rbp - 8]
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_nested_control_flow_with_unique_labels() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    while (result < 42) {
        if (result == 20) {
            result = result + 2;
        }
        result = result + 1;
    }
    return result;
}
"""
        )
    )

    assembly = generate(program)

    while_start = assembly.index(".Lwhile0:")
    nested_if_exit = assembly.index(".Lend1:")
    backward_jump = assembly.index("jmp .Lwhile0")
    while_exit = assembly.index(".Lend0:")

    assert while_start < nested_if_exit < backward_jump < while_exit
    assert assembly.count(".Lend0:") == 1
    assert assembly.count(".Lend1:") == 1


def test_generated_control_flow_returns_the_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 main() {
    i64 counter = 0;
    i64 result = 0;
    while (counter < 2) {
        if (counter == 1) {
            result = 42;
        }
        counter = counter + 1;
    }
    return result;
}
"""
        )
    )
    analysis = analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_function_call_returns_the_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 twenty_two() {
    i64 value = 22;
    return value;
}

i64 main() {
    i64 value = 20;
    return value + twenty_two();
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_external_function_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "external_function.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "external_function_program.s"
    executable_path = tmp_path / "external_function.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            str(PROJECT_ROOT / "examples" / "external_function.s"),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_win64_external_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "external_win64.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "external_win64_program.s"
    executable_path = tmp_path / "external_win64.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            str(PROJECT_ROOT / "examples" / "external_win64.s"),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_assembly_calls_an_exported_mylang_function_and_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "exported_function.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "exported_function_program.s"
    executable_path = tmp_path / "exported_function.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            str(PROJECT_ROOT / "examples" / "exported_function.s"),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_six_argument_call_returns_the_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 sum(i64 a, i64 b, i64 c, i64 d, i64 e, i64 f) {
    a = a + b;
    return a + c + d + e + f;
}

i64 main() {
    return sum(1, 2, 3, 4, 5, 27);
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_nested_scope_preserves_the_outer_variable(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 20;
    if (true) {
        i64 value = value + 22;
        value = value + 1;
    }
    return value + 22;
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_early_returns_choose_the_expected_branch(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 choose(i64 value) {
    if (value == 0) {
        return 42;
    } else {
        return 1;
    }
}

i64 main() {
    return choose(0);
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_break_and_continue_control_the_nearest_loop(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 0;
    while (value < 100) {
        value = value + 1;
        if (value < 42) {
            continue;
        }
        break;
    }
    return value;
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_bool_function_controls_a_branch(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """bool identity(bool value) {
    return value;
}

i64 main() {
    if (identity(true)) {
        return 42;
    }
    return 0;
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_declaration_after_a_loop_uses_a_new_local(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 0;
    while (value < 20) {
        value = value + 1;
    }
    i64 increment = 22;
    return value + increment;
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_standalone_block_uses_lexical_scope(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    {
        i64 temporary = 42;
        result = temporary;
    }
    return result;
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_stack_arguments_preserve_order_and_are_mutable(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 combine(i64 a, i64 b, i64 c, i64 d,
            i64 e, i64 f, i64 g, i64 h) {
    g = g + 1;
    return a + f + g * 4 + h - 6;
}

i64 main() {
    return 1 + combine(1, 2, 3, 4, 5, 6, 7, 8);
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_u64_comparison_and_wrapping_return_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "unsigned_integers.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_bitwise_operations_return_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "bitwise_operations.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_shift_operations_return_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "shift_operations.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_bitcasts_preserve_exact_bits(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "bitcasts.my").read_text(encoding="utf-8")
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_eight_bit_integers_return_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "eight_bit_integers.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_complete_fixed_width_integers_return_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "fixed_width_integers.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_complete_scalar_operators_return_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "complete_operators.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generates_struct_initialization_field_reads_and_writes() -> None:
    program = parse(
        tokenize(
            """struct Pair {
    i64 left;
    i64 right;
}

i64 main() {
    Pair pair = Pair { left: 20, right: 0 };
    pair.right = 22;
    return pair.left + pair.right;
}
"""
        )
    )

    assembly = generate(program)

    assert "lea rax, [rbp - 16]" in assembly
    assert "add rax, 8" in assembly
    assert "mov qword ptr [rcx], rax" in assembly


def test_generated_struct_values_copy_independently(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """struct Pair {
    i64 left;
    i64 right;
}

i64 main() {
    Pair original = Pair { left: 20, right: 22 };
    Pair copy = original;
    copy.left = 40;
    original = copy;
    return original.left + original.right - 20;
}
"""
        )
    )
    assembly_path = tmp_path / "struct_copy.s"
    executable_path = tmp_path / "struct_copy.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_struct_parameters_and_returns_are_by_value(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """struct Pair {
    i64 left;
    i64 right;
}

Pair make_pair(i64 left, i64 right) {
    return Pair { left: left, right: right };
}

Pair replace_left(Pair pair, i64 left) {
    pair.left = left;
    pair.right = pair.right + 1;
    return pair;
}

i64 main() {
    Pair original = make_pair(20, 22);
    Pair changed = replace_left(original, 0);
    return original.left + changed.right - 1;
}
"""
        )
    )
    assembly_path = tmp_path / "struct_functions.s"
    executable_path = tmp_path / "struct_functions.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_struct_program_returns_expected_result(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "structs.my").read_text(encoding="utf-8")
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "structs.s"
    executable_path = tmp_path / "structs.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generates_pointer_addresses_loads_and_stores() -> None:
    program = parse(
        tokenize(
            """i64 write(*i64 pointer, i64 value) {
    *pointer = value;
    return *pointer;
}

i64 main() {
    i64 value = 0;
    *i64 pointer = &value;
    return write(pointer, 42);
}
"""
        )
    )

    assembly = generate(program)

    assert "lea rax, [rbp - 8]" in assembly
    assert "mov rax, qword ptr [rax]" in assembly
    assert (
        """mov rax, qword ptr [rbp - 8]
    push rax
    mov rax, qword ptr [rbp - 16]
    pop rcx
    mov qword ptr [rcx], rax"""
        in assembly
    )


def test_generated_pointer_program_returns_expected_result(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "pointers.my").read_text(encoding="utf-8")
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_pointer_offsets_scale_and_pointer_indices_are_unchecked() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 42;
    *i64 pointer = &value;
    u64 address = to_address(pointer);
    *i64 restored = from_address<*i64>(address);
    *u8 bytes = ptrcast<*u8>(restored);
    *i64 typed = ptrcast<*i64>(bytes);
    *i64 next = typed + 1;
    return typed[0];
}
"""
        )
    )

    assembly = generate(program)

    assert "imul rax, 8" in assembly
    assert "ud2" not in assembly


def test_generated_address_operations_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "address_operations.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "address_operations.s"
    executable_path = tmp_path / "address_operations.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_layout_query_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "layout_queries.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "layout_queries.s"
    executable_path = tmp_path / "layout_queries.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_volatile_access_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "volatile_access.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "volatile_access.s"
    executable_path = tmp_path / "volatile_access.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_atomic_access_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "atomic_access.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "atomic_access.s"
    executable_path = tmp_path / "atomic_access.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_pointer_memory_access_uses_the_pointee_width() -> None:
    program = parse(
        tokenize(
            """bool load_bool(*bool pointer) {
    return *pointer;
}

i8 load_i8(*i8 pointer) {
    return *pointer;
}

u16 load_u16(*u16 pointer) {
    return *pointer;
}

i32 load_i32(*i32 pointer) {
    return *pointer;
}

u32 load_u32(*u32 pointer) {
    return *pointer;
}

*i64 load_pointer(**i64 pointer) {
    return *pointer;
}

i64 main() {
    bool bool_value = false;
    *bool bool_pointer = &bool_value;
    *bool_pointer = true;
    i8 byte_value = 0;
    *i8 byte_pointer = &byte_value;
    *byte_pointer = -1;
    u16 word_value = 0;
    *u16 word_pointer = &word_value;
    *word_pointer = 1;
    u32 dword_value = 0;
    *u32 dword_pointer = &dword_value;
    *dword_pointer = 1;
    i64 qword_value = 0;
    *i64 qword_pointer = &qword_value;
    **i64 pointer_pointer = &qword_pointer;
    *pointer_pointer = qword_pointer;
    return 42;
}
"""
        )
    )

    assembly = generate(program)

    assert "movzx rax, byte ptr [rax]" in assembly
    assert "movsx rax, byte ptr [rax]" in assembly
    assert "movzx rax, word ptr [rax]" in assembly
    assert "movsxd rax, dword ptr [rax]" in assembly
    assert "mov eax, dword ptr [rax]" in assembly
    assert "mov rax, qword ptr [rax]" in assembly
    assert "mov byte ptr [rcx], al" in assembly
    assert "mov word ptr [rcx], ax" in assembly
    assert "mov dword ptr [rcx], eax" in assembly
    assert "mov qword ptr [rcx], rax" in assembly


def test_generated_array_index_assignment_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 main() {
    [4]i64 values = [10, 20, 30, 40];
    u64 index = 1 + 1;
    values[index] = 42;
    return values[index];
}
"""
        )
    )
    analysis = analyze(program)
    assembly = generate(program, analysis)
    assembly_path = tmp_path / "array_index.s"
    executable_path = tmp_path / "array_index.exe"
    assembly_path.write_text(assembly, encoding="utf-8")

    assert "ud2" in assembly

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_arrays_copy_across_repetition_calls_and_returns(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 next(*i64 calls) {
    *calls = *calls + 1;
    return 7;
}

[3]i64 replace_first([3]i64 values) {
    values[0] = 21;
    return values;
}

i64 main() {
    i64 calls = 0;
    [3]i64 original = [next(&calls); 3];
    [3]i64 changed = replace_first(original);
    return original[0] + changed[0] + changed[1] + calls * 7;
}
"""
        )
    )
    analysis = analyze(program)
    assembly_path = tmp_path / "array_values.s"
    executable_path = tmp_path / "array_values.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_generated_array_program_returns_expected_result(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "arrays.my").read_text(encoding="utf-8")
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "arrays.s"
    executable_path = tmp_path / "arrays.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


def test_scalar_globals_use_static_sections_and_rip_relative_access() -> None:
    program = parse(
        tokenize(
            """u64 counter = 0;
u64 amount = 40;
bool enabled = true;
i64 main() {
    counter = amount + 2;
    if (enabled) {
        return bitcast<i64>(counter);
    }
    return 1;
}
"""
        )
    )

    assembly = generate(program)

    assert (
        """.data
.p2align 3
amount:
.quad 40
.p2align 0
enabled:
.byte 1
.bss
.p2align 3
counter:
.zero 8
.text
"""
        in assembly
    )
    assert "lea rax, [rip + amount]\n    mov rax, qword ptr [rax]" in assembly
    assert "lea rax, [rip + counter]" in assembly
    assert "mov qword ptr [rcx], rax" in assembly
    assert "lea rax, [rip + enabled]\n    movzx rax, byte ptr [rax]" in assembly


def test_scalar_global_storage_matches_every_type_width_and_alignment() -> None:
    cases = [
        ("i8 value = -1;", ".p2align 0\nvalue:\n.byte 255"),
        ("u8 value = 1;", ".p2align 0\nvalue:\n.byte 1"),
        ("i16 value = -2;", ".p2align 1\nvalue:\n.word 65534"),
        ("u16 value = 2;", ".p2align 1\nvalue:\n.word 2"),
        ("i32 value = -3;", ".p2align 2\nvalue:\n.long 4294967293"),
        ("u32 value = 3;", ".p2align 2\nvalue:\n.long 3"),
        (
            "i64 value = -4;",
            ".p2align 3\nvalue:\n.quad 18446744073709551612",
        ),
        ("u64 value = 4;", ".p2align 3\nvalue:\n.quad 4"),
        ("bool value = false;", ".p2align 0\nvalue:\n.zero 1"),
    ]

    for declaration, expected in cases:
        program = parse(tokenize(f"{declaration} i64 main() {{ return 42; }}"))

        assert expected in generate(program)


def test_constant_expression_results_select_data_or_bss() -> None:
    program = parse(
        tokenize(
            """u8 wrapped_zero = 255 + 1;
u64 mask = (1 << 8) - 1;
bool enabled = 20 + 22 == 42;
i64 main() { return 42; }
"""
        )
    )

    assembly = generate(program)

    assert ".p2align 0\nwrapped_zero:\n.zero 1" in assembly
    assert ".p2align 3\nmask:\n.quad 255" in assembly
    assert ".p2align 0\nenabled:\n.byte 1" in assembly


def test_generated_scalar_globals_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "scalar_globals.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "scalar_globals.s"
    executable_path = tmp_path / "scalar_globals.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize(
    ("field", "initializer", "reservation"),
    [
        ("i64", "get()", 32),
        ("[1]i64", "[get()]", 40),
    ],
)
def test_struct_literal_call_respects_outer_stack_depth(
    level: int, field: str, initializer: str, reservation: int
) -> None:
    program = parse(tokenize(f"""
        struct Item {{ {field} value; }}
        extern "win64" i64 get();
        i64 consume(i64 first, Item item) {{ return first; }}
        i64 main() {{ return consume(42, Item {{ value: {initializer} }}); }}
    """))
    assembly = generate(program, optimize=level)
    # The first argument is on the stack. A scalar field additionally saves its
    # destination address, while an aggregate initializer uses its own storage.
    assert (
        f"sub rsp, {reservation}\n    call get\n    add rsp, {reservation}" in assembly
    )
