import re

_ENTRY_SPLIT_RE = re.compile(r'(?m)^\t\["(\d+)"\]\s*=\s*\{\s*$')
_ID_RE = re.compile(r'\["ID"\]\s*=\s*(\d+)')
_SPACE_RE = re.compile(r'\s+')


def normalize_equip_name(name):
    """Normalize equipment names for tolerant matching across wiki variants."""
    if not name:
        return ''
    name = name.replace('（', '(').replace('）', ')').replace('　', ' ')
    name = name.replace('枪', '铳')
    return _SPACE_RE.sub('', name).lower()


def _lua_string_field(body, name):
    match = re.search(r'\["' + re.escape(name) + r'"\]\s*=\s*"((?:[^"\\]|\\.)*)"', body)
    if not match:
        return None
    return match.group(1).replace('\\"', '"').replace('\\\\', '\\')


def parse_wiki_equip_module(text):
    """Parse kcwiki 模块:舰娘装备数据改 raw wikitext into equipment entries.

    Returns a list of {"id", "name", "chinese_name"} sorted by id.
    """
    chunks = _ENTRY_SPLIT_RE.split(text)
    entries = {}
    for index in range(1, len(chunks), 2):
        body = chunks[index + 1]
        id_match = _ID_RE.search(body)
        if not id_match:
            continue
        equip_id = int(id_match.group(1))
        jp_name = _lua_string_field(body, '日文名')
        cn_name = _lua_string_field(body, '中文名')
        if not jp_name and not cn_name:
            continue
        entries[equip_id] = {
            'id': equip_id,
            'name': jp_name,
            'chinese_name': cn_name,
        }
    return [entries[key] for key in sorted(entries)]
