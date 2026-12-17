"""Optional Tree-sitter definition extraction for non-Python languages.

Returns None when tree-sitter-language-pack (or tree_sitter_languages) is not installed, in which
case the chunker falls back to line windows. Python is parsed with the stdlib `ast` instead (exact).
NOTE: this adapter has not been executed in the offline build environment."""
from __future__ import annotations

NODE_KINDS = {
    "javascript": {"function_declaration": "function", "generator_function_declaration": "function", "class_declaration": "class", "method_definition": "method"},
    "typescript": {"function_declaration": "function", "class_declaration": "class", "method_definition": "method", "interface_declaration": "class"},
    "tsx": {"function_declaration": "function", "class_declaration": "class", "method_definition": "method"},
    "java": {"class_declaration": "class", "interface_declaration": "class", "method_declaration": "method", "constructor_declaration": "method"},
    "go": {"function_declaration": "function", "method_declaration": "method"},
    "rust": {"function_item": "function", "struct_item": "class", "impl_item": "class"},
    "ruby": {"method": "method", "class": "class"},
    "c_sharp": {"class_declaration": "class", "method_declaration": "method"},
}
LANG_ALIASES = {"c#": "c_sharp"}


def _get_parser(language: str):
    for mod in ("tree_sitter_language_pack", "tree_sitter_languages"):
        try:
            return __import__(mod, fromlist=["get_parser"]).get_parser(language)
        except Exception:
            continue
    return None


def parse_definitions(language: str, source: str):
    """[(start_line, end_line, kind, name)] of OUTERMOST definitions, or None if unsupported/unavailable."""
    language = LANG_ALIASES.get(language, language)
    kinds = NODE_KINDS.get(language)
    parser = _get_parser(language) if kinds else None
    if parser is None:
        return None
    data = source.encode("utf-8")
    try:
        root = parser.parse(data).root_node
    except Exception:
        return None
    out, stack = [], [root]
    while stack:
        node = stack.pop()
        if node.type in kinds:
            name_node = node.child_by_field_name("name")
            name = data[name_node.start_byte:name_node.end_byte].decode("utf-8", "replace") if name_node is not None else ""
            out.append((node.start_point[0] + 1, node.end_point[0] + 1, kinds[node.type], name))
            continue                      # outermost definitions only
        stack.extend(reversed(node.children))
    return sorted(out)
