.intel_syntax noprefix
.text
.globl external_add
external_add:
    mov rax, rdi
    add rax, rsi
    ret
