.code16
.intel_syntax noprefix
.global _start
.text
_start:
    push cs
    pop ds
    mov ax,0x40
    mov es,ax
    cmp word ptr es:[0],0x3f8
    jne absent
    mov dx,0x3fb
    in al,dx
    mov [old_lcr],al
    and al,0x7f
    out dx,al
    mov dx,0x3f9
    in al,dx
    mov [old_ier],al
    xor al,al
    out dx,al
    mov dx,0x3fc
    in al,dx
    mov [old_mcr],al
    call divisor_mode
    mov dx,0x3f8
    in al,dx
    mov [old_low],al
    mov al,96
    out dx,al
    inc dx
    in al,dx
    mov [old_high],al
    xor al,al
    out dx,al
    mov dx,0x3fb
    mov al,7
    out dx,al
    mov dx,offset prompt_on
    mov bl,3
    call trial
    mov dx,offset prompt_off
    mov bl,1
    call trial
    call divisor_mode
    mov dx,0x3f8
    mov al,[old_low]
    out dx,al
    inc dx
    mov al,[old_high]
    out dx,al
    mov dx,0x3fb
    mov al,[old_lcr]
    and al,0x7f
    out dx,al
    mov dx,0x3fc
    mov al,[old_mcr]
    out dx,al
    mov dx,0x3f9
    mov al,[old_ier]
    out dx,al
    mov dx,0x3fb
    mov al,[old_lcr]
    out dx,al
    mov ax,0x4c00
    int 0x21
absent:
    mov dx,offset no_com
    call puts
    mov ax,0x4c01
    int 0x21
divisor_mode:
    mov dx,0x3fb
    mov al,0x80
    out dx,al
    ret
trial:
    push bx
    call puts
    xor ah,ah
    int 0x16
    pop bx
    mov dx,0x3fc
    mov al,bl
    out dx,al
    mov bp,18
    call sample
    mov dx,offset start
    call puts
    mov bp,146
    call sample
    mov dx,offset byte_label
    call puts
    mov ax,[received]
    call hexword
    mov dx,offset err_label
    call puts
    mov ax,[errors]
    call hexword
    mov dx,offset data_label
    call puts
    mov cx,[received]
    cmp cx,32
    jbe print_sample
    mov cx,32
print_sample:
    jcxz sample_done
    mov si,offset first
print_next:
    lodsb
    call hexbyte
    mov dl,' '
    call putc
    loop print_next
sample_done:
    mov dx,offset newline
    jmp puts
sample:
    mov word ptr [received],0
    mov word ptr [errors],0
    mov di,word ptr es:[0x6c]
poll:
    mov ax,word ptr es:[0x6c]
    sub ax,di
    cmp ax,bp
    jae done
    mov dx,0x3fd
    in al,dx
    test al,0x1e
    jz check_data
    inc word ptr [errors]
check_data:
    test al,1
    jz poll
    mov dx,0x3f8
    in al,dx
    mov bx,[received]
    cmp bx,32
    jae count_byte
    mov [first+bx],al
count_byte:
    inc word ptr [received]
    jmp poll
done:
    ret
hexword:
    push ax
    mov al,ah
    call hexbyte
    pop ax
hexbyte:
    push ax
    shr al,4
    call digit
    pop ax
    and al,15
digit:
    add al,'0'
    cmp al,'9'
    jbe emit
    add al,7
emit:
    mov dl,al
putc:
    push cx
    mov ah,2
    int 0x21
    pop cx
    ret
puts:
    mov ah,9
    int 0x21
    ret
prompt_on: .ascii "\r\nCOM1 1200 8N2 DTR=1 RTS=1. Press a key, then wait for MOVE.$"
prompt_off: .ascii "\r\nCOM1 1200 8N2 DTR=1 RTS=0. Press a key, then wait for MOVE.$"
start: .ascii "\r\nMOVE mouse left/right for 8 seconds...$"
byte_label: .ascii "\r\nBytes (hex): $"
err_label: .ascii "  Error polls (hex): $"
data_label: .ascii "\r\nFirst bytes: $"
newline: .ascii "\r\n$"
no_com: .ascii "BIOS COM1 is not at 03F8h; no port touched.\r\n$"
old_lcr: .byte 0
old_ier: .byte 0
old_mcr: .byte 0
old_low: .byte 0
old_high: .byte 0
received: .word 0
errors: .word 0
first: .space 32
