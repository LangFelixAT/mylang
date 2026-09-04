.intel_syntax noprefix
.data
.p2align 3
.globl assembly_value
assembly_value:
    .quad 0

.text
.globl assembly_bridge
.extern mylang_value
assembly_bridge:
    mov rax, qword ptr [rip + mylang_value]
    add rax, qword ptr [rip + assembly_value]
    ret
