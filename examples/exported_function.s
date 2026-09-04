.intel_syntax noprefix
.text
.globl assembly_bridge
.extern exported_add
assembly_bridge:
    mov rdi, 20
    mov rsi, 22
    sub rsp, 8
    call exported_add
    add rsp, 8
    ret
