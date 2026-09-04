.intel_syntax noprefix
.text
.globl win64_sum_six
win64_sum_six:
    mov rax, rcx
    add rax, rdx
    add rax, r8
    add rax, r9
    add rax, qword ptr [rsp + 40]
    add rax, qword ptr [rsp + 48]
    ret
