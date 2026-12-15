"""A ROM with an empty internal name (goose64) made splat write NUL bytes into asm/header.s, which the assembler refuses, so the export failed its own rebuild check. They are escaped now."""

from __future__ import annotations

from decompnet.rom.export import escape_header_strings

HEADER = '.section .data\n\n.word 0x80371240  /* PI */\n.ascii "\0\0\0\0\xff"  /* Internal name */\n.ascii "\\0\\0"  /* Cartridge ID */\n.ascii "PONG 64"  /* ok */\n.byte 0x00\n'


def test_nul_and_high_bytes_in_ascii_fields_become_octal_escapes_and_the_rest_is_untouched(tmp_path):
    p = tmp_path / "header.s"
    p.write_text(HEADER, encoding="utf-8")
    escape_header_strings(p)
    lines = p.read_text(encoding="utf-8").split("\n")
    assert lines[3] == '.ascii "\\000\\000\\000\\000\\377"  /* Internal name */'
    assert lines[4] == '.ascii "\\0\\0"  /* Cartridge ID */' and lines[5] == '.ascii "PONG 64"  /* ok */'
    assert "\0" not in p.read_text(encoding="utf-8") and lines[2] == ".word 0x80371240  /* PI */"


def test_a_missing_header_is_not_an_error(tmp_path):
    escape_header_strings(tmp_path / "nothing.s")
