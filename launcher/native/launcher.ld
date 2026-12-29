ENTRY(entry)
SECTIONS {
  . = 0x1000;
  .text ALIGN(0x1000) : { *(.text .text.*) }
  .rdata ALIGN(0x1000) : { *(.rodata .rodata.*) }
  .jimp ALIGN(0x1000) : { *(.jimp) }
  .rsrc ALIGN(0x1000) : { *(.rsrc) }
  .bss ALIGN(0x1000) (NOLOAD) : { *(.bss .bss.* COMMON) }
  /DISCARD/ : { *(.note*) *(.comment*) *(.eh_frame*) *(.data*) *(.got*) }
}
