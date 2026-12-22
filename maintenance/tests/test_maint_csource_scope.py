"""A call followed by a block inside another function is not that function's definition.

A call such as `} else if (f(x) == 0) {` or `while (f() != 0) {` passed every syntactic test in
`csource.find()` and was returned as `f`'s definition: `split_file` cut overlapping spans and `compile_and_diff`
spliced a try into the call site. A candidate at file scope (including inside a namespace or `extern "C"` block)
now wins; the first candidate stays the fallback for a C++ method defined inside its class body.
"""

from __future__ import annotations

from decompnet.forks import csource


def test_at_file_scope_tracks_blocks_and_transparent_namespace_or_extern():
    text = 'namespace a {\nextern "C" {\nint f(void) {\n    if (x) {\n        g();\n    }\n}\n}\n}\nint h;\n'
    assert csource.at_file_scope(text, text.index("int f"))
    assert csource.at_file_scope(text, text.index("g();")) is False
    assert csource.at_file_scope(text, text.index("    }\n}")) is False
    assert csource.at_file_scope(text, text.index("int h"))


def test_braces_in_comments_and_strings_do_not_hide_file_scope():
    text = ('int g(void) {\n    const char *s = "}";\n    /* { } */\n    return 0;\n}\n'
            'int f(void) {\n    return 1;\n}\n')
    assert csource.at_file_scope(text, text.index("int f"))
    assert csource.at_file_scope(text, text.index("return 0")) is False
    assert csource.get(text, "f").startswith("int f(")


def test_a_call_in_an_else_if_branch_is_not_the_definition():
    text = ('int g(int x) {\n    if (x == 0) {\n        return 0;\n    } else if (f(x) == 0) {\n'
            '        return 1;\n    }\n    return 2;\n}\n\nint f(int x) {\n    return x;\n}\n')
    got = csource.get(text, "f")
    assert got.startswith("int f(") and "return x;" in got
    assert not csource.is_stub(got)
    replaced = csource.replace(text, "f", "int f(int x) {\n    return x + 1;\n}")
    assert "} else if (f(x) == 0) {" in replaced
    assert "return x + 1;" in replaced and "return 2;" in replaced


def test_a_call_in_a_while_condition_is_not_the_definition():
    text = ('int g(int x) {\n    while (f(x) != 0) {\n        x--;\n    }\n    return x;\n}\n\n'
            'int f(int x) {\n    return x;\n}\n')
    assert csource.get(text, "f").startswith("int f(")


def test_a_cpp_method_defined_in_its_class_body_is_still_found():
    cls = "class C {\npublic:\n    int m(void) {\n        return 1;\n    }\n};\n"
    got = csource.get(cls, "m")
    assert "int m(void)" in got and "return 1;" in got
    replaced = csource.replace(cls, "m", "int m(void) {\n    return 2;\n}")
    assert "return 2;" in replaced and "class C" in replaced


def test_a_cpp_method_defined_outside_its_class_wins_over_a_call_in_a_body():
    text = ('int t(int x) {\n    if (x == 0) {\n        return 0;\n    } else if (m(x) == 0) {\n'
            '        return 1;\n    }\n    return 2;\n}\n\n'
            'int C::m(int x) {\n    return x;\n}\n')
    assert csource.get(text, "C::m").startswith("int C::m(")
    assert csource.get(text, "m").startswith("int C::m(")


def test_namespace_and_extern_c_blocks_hold_file_scope_definitions():
    text = ('namespace N {\nextern "C" {\nint g(int x) {\n    while (f(x) != 0) {\n        x--;\n    }\n'
            '    return x;\n}\nint f(int x) {\n    return x;\n}\n}\n}\n')
    assert csource.get(text, "f").startswith("int f(")


def test_stubs_kr_and_missing_definitions_still_work():
    src = ('s32 f(s32 a) {\n    return a; /* } */\n}\nINCLUDE_ASM("asm/nonmatchings/x", g);\n'
           'uLong h(a)\n    uLong a;\n{\n    return a;\n}\n')
    assert csource.get(src, "f").startswith("s32 f(") and csource.get(src, "f").endswith("}\n")
    assert "INCLUDE_ASM" in csource.get(src, "g")
    assert csource.get(src, "h").startswith("uLong h(a)")
    assert csource.get(src, "missing") is None
    assert "return 1" in csource.replace(src, "g", "int g(void) { return 1; }")


def test_many_functions_in_a_large_file_resolve_to_file_scope_definitions():
    parts = []
    for i in range(1200):
        parts.append(f"int g{i}(int x) {{\n    while (f{i}(x) != 0) {{\n        x--;\n    }}\n"
                     "    return x;\n}\n")
        parts.append(f"int f{i}(int x) {{\n    return x + {i};\n}}\n")
    text = "".join(parts)
    for i in (0, 1, 599, 1199):
        got = csource.get(text, f"f{i}")
        assert got.startswith(f"int f{i}(")
        assert f"return x + {i};" in got
    assert csource._scope_index.cache_info().hits > 0
