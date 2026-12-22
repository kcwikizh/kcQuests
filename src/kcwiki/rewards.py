import re

from src.kcwiki.equip_data import normalize_equip_name

# Base quest resource reward fields in the 任务表 template.
RESOURCE_FIELDS = {
    '燃料': 'fuel',
    '弹药': 'ammo',
    '钢铁': 'steel',
    '铝': 'bauxite',
}

# Resource tokens that can appear inside the 奖励 choice groups.
RESOURCE_TEMPLATES = {'燃料', '弹药', '钢铁', '钢材', '铝', '铝土'}

COLOR_TEMPLATES = {'green', 'red', 'orange', 'blue'}
SKIPPED_TEMPLATES = {'装备获取途径/来源'}

CN_NUMBERS = {
    '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5, '六': 6,
}

GROUP_MARKER_RE = re.compile(r'以下奖励\s*([一二两三四五六\d]+)\s*选一\s*[：:]?')
IMPROVEMENT_RE = re.compile(r'★\s*(\+?\d+|max)')
COUNT_RE = re.compile(r'[×*xX]\s*(\d+)')
SUFFIX_RE = re.compile(r'\s*([×*xX]\s*\d+|★\s*(?:\+?\d+|max))')
BR_RE = re.compile(r'<br\s*/?>', re.I)
HTML_TAG_RE = re.compile(r'<[^>]+>')
QUOTES_RE = re.compile(r"'{2,}")
SPACE_RE = re.compile(r'\s+')


def _lookup_equip_id(name, equip_names):
    if not equip_names:
        return None
    if name in equip_names:
        return equip_names[name]
    normalized = normalize_equip_name(name)
    if normalized in equip_names:
        return equip_names[normalized]
    return None


def new_rewards():
    return {
        'resources': {
            'fuel': 0,
            'ammo': 0,
            'steel': 0,
            'bauxite': 0,
        },
        'items': [],
    }


def parse_resource_value(value):
    """Parse one 任务表 resource argument (燃料/弹药/钢铁/铝)."""
    if not value:
        return 0
    value = re.sub(r'<!--.*?-->', '', value, flags=re.S)
    match = re.search(r'\d+', value)
    return int(match.group(0)) if match else 0


def _split_top_level(text, sep='|'):
    """Split text on sep, ignoring separators inside {{...}} or [[...]]."""
    parts = []
    buf = []
    brace = 0
    link = 0
    i = 0
    n = len(text)
    while i < n:
        if text.startswith('{{', i):
            brace += 1
            buf.append('{{')
            i += 2
            continue
        if text.startswith('}}', i):
            brace = max(0, brace - 1)
            buf.append('}}')
            i += 2
            continue
        if text.startswith('[[', i):
            link += 1
            buf.append('[[')
            i += 2
            continue
        if text.startswith(']]', i):
            link = max(0, link - 1)
            buf.append(']]')
            i += 2
            continue
        if text[i] == sep and brace == 0 and link == 0:
            parts.append(''.join(buf))
            buf = []
            i += 1
            continue
        buf.append(text[i])
        i += 1
    parts.append(''.join(buf))
    return parts


def _tokenize(text):
    """Split reward wikitext into text/template/wikilink tokens.

    The third tuple element marks text that directly follows a template or
    wikilink without whitespace (e.g. [[link]]开启).
    """
    tokens = []
    buf = []
    i = 0
    n = len(text)

    def flush():
        if not buf:
            return
        raw = ''.join(buf)
        buf.clear()
        adjacent = bool(tokens) and tokens[-1][0] != 'text' and raw \
            and not raw[0].isspace() and not BR_RE.match(raw)
        tokens.append(('text', raw, adjacent))

    while i < n:
        if text.startswith('{{', i):
            depth = 0
            j = i
            closed = False
            while j < n:
                if text.startswith('{{', j):
                    depth += 1
                    j += 2
                elif text.startswith('}}', j):
                    depth -= 1
                    j += 2
                    if depth == 0:
                        closed = True
                        break
                else:
                    j += 1
            if closed:
                flush()
                tokens.append(('template', text[i + 2:j - 2], False))
                i = j
                continue
        if text.startswith('[[', i):
            j = text.find(']]', i + 2)
            if j != -1:
                flush()
                tokens.append(('wikilink', text[i + 2:j], False))
                i = j + 2
                continue
        buf.append(text[i])
        i += 1
    flush()
    return tokens


def _clean_text(text):
    text = BR_RE.sub('\n', text)
    text = HTML_TAG_RE.sub(' ', text)
    text = QUOTES_RE.sub('', text)
    text = text.replace('\u00a0', ' ')
    return text


def _clean_line(text):
    return SPACE_RE.sub(' ', text).strip(' \t：:')


def _parse_improvement(token):
    token = token.strip()
    match = IMPROVEMENT_RE.search(token)
    if not match:
        return None
    value = match.group(1)
    if value == 'max':
        return 'max'
    return int(value.lstrip('+'))


def _set_improvement(item, token):
    if item is None:
        return
    improvement = _parse_improvement(token)
    if improvement is not None:
        item['improvement'] = improvement


def _set_count(item, token):
    if item is None:
        return
    match = COUNT_RE.search(token)
    if match:
        item['count'] = int(match.group(1))


def _prepare_item(item):
    item.setdefault('count', 1)
    return item


def _append_item(items, item, group, choose):
    """Append item, merging the wiki's File banner + [[ship]] duplicate."""
    item = _prepare_item(item)
    item['group'] = group
    item['choose'] = choose
    if items:
        prev = items[-1]
        same_name = prev.get('name') is not None and prev.get('name') == item.get('name')
        if same_name and prev['group'] == group:
            if prev['kind'] == 'ship' or item['kind'] == 'ship':
                prev['kind'] = 'ship'
                prev.pop('equip_id', None)
                prev['count'] = max(prev.get('count', 1), item.get('count', 1))
                if 'improvement' in item and 'improvement' not in prev:
                    prev['improvement'] = item['improvement']
                return prev
    items.append(item)
    return item


def _handle_plain_segment(seg, state, items, adjacent=False):
    seg = seg.strip()
    if not seg:
        return
    last = state['last']

    # Suffix-only segment: apply ×N / ★+N / ★max to previous item.
    remaining = seg
    applied = False
    while True:
        match = SUFFIX_RE.match(remaining)
        if not match:
            break
        token = match.group(1)
        if last is not None:
            if token.startswith(('×', '*', 'x', 'X')):
                _set_count(last, token)
            else:
                _set_improvement(last, token)
        remaining = remaining[match.end():]
        applied = True
    if applied:
        if not remaining.strip():
            return
        # A space/newline after the suffix separates the next reward from the
        # previous link/template, e.g. [[X]]×2 家具：….
        if remaining[:1].isspace():
            adjacent = False
        seg = remaining.strip()

    # Wiki sometimes renders {{燃料}}燃料×700 (name duplicated in text).
    match = re.match(r'^(.+?)\s*[×*xX]\s*(\d+)$', seg)
    if match and last is not None:
        duplicate_name = _clean_line(match.group(1))
        if duplicate_name == last['name']:
            last['count'] = int(match.group(2))
            return

    name = _clean_line(seg)
    if not name:
        return

    # Parenthetical note attached to the previous reward, e.g.（请务必选择65队）.
    if re.fullmatch(r'[（(].*[）)]', name) and last is not None:
        if last.get('note'):
            last['note'] = f"{last['note']} {name}"
        else:
            last['note'] = name
        return

    # Plain countable reward, e.g. 战果*480.
    if match:
        item = {'name': _clean_line(match.group(1)), 'kind': 'other', 'count': int(match.group(2))}
        state['last'] = _append_item(items, item, state['group'], state['choose'])
        return

    # Text glued to the previous link/template, e.g. [[大型舰建造]]开启.
    if adjacent and last is not None:
        if last.get('name'):
            last['name'] += name
        else:
            last['name'] = name
        if last['kind'] == 'equipment':
            last['kind'] = 'other'
            last.pop('equip_id', None)
        return

    kind = 'furniture' if name.startswith('家具') else 'other'
    item = {'name': name, 'kind': kind}
    state['last'] = _append_item(items, item, state['group'], state['choose'])


def _handle_text(text, state, items, adjacent=False):
    for line_index, line in enumerate(_clean_text(text).split('\n')):
        if not line.strip():
            continue
        parts = GROUP_MARKER_RE.split(line)
        for index, part in enumerate(parts):
            if index % 2 == 1:
                state['group'] += 1
                state['choose'] = _parse_group_number(part)
                continue
            _handle_plain_segment(
                part, state, items,
                adjacent=adjacent and line_index == 0 and index == 0)


def _parse_group_number(raw):
    if raw in CN_NUMBERS:
        return CN_NUMBERS[raw]
    return int(raw)


def _handle_template(content, state, items, slot_items, equip_names):
    parts = _split_top_level(content)
    name = parts[0].strip()
    name_lower = name.lower()
    if name in SKIPPED_TEMPLATES:
        return

    if name_lower in COLOR_TEMPLATES:
        if len(parts) < 2 or state['last'] is None:
            return
        inner = _clean_line(parts[1])
        if name_lower in ('green',):
            _set_improvement(state['last'], inner)
        else:
            if inner:
                state['last']['bonus'] = inner
        return

    if name == '装备奖励':
        equip_id = None
        for part in parts[1:]:
            key, _, val = part.partition('=')
            if key.strip() == '编号':
                match = re.search(r'\d+', val)
                if match:
                    equip_id = int(match.group(0))
                break
        if equip_id is None:
            return
        item = {
            'name': slot_items.get(equip_id),
            'kind': 'equipment',
            'equip_id': equip_id,
        }
        state['last'] = _append_item(items, item, state['group'], state['choose'])
        return

    equip_id = _lookup_equip_id(name, equip_names)
    if name in RESOURCE_TEMPLATES:
        item = {'name': name, 'kind': 'resource'}
    elif equip_id is not None:
        item = {
            'name': name,
            'kind': 'equipment',
            'equip_id': equip_id,
        }
    else:
        item = {'name': name, 'kind': 'item'}
    state['last'] = _append_item(items, item, state['group'], state['choose'])


def _handle_wikilink(content, state, items, equip_names):
    parts = _split_top_level(content)
    target = parts[0].strip()
    if target.startswith(('File:', '文件:', 'Image:')):
        link = None
        for part in parts[1:]:
            part = part.strip()
            if part.startswith('link='):
                link = part[5:].strip()
                if link:
                    break
        if not link:
            return
        item = {'name': link, 'kind': 'ship'}
        state['last'] = _append_item(items, item, state['group'], state['choose'])
        return

    name = target
    for part in reversed(parts[1:]):
        part = part.strip()
        if part:
            name = part
            break
    if name.startswith('link='):
        name = name[5:].strip()
    name = _clean_line(name)
    if not name:
        return
    equip_id = _lookup_equip_id(name, equip_names)
    if equip_id is not None:
        item = {
            'name': name,
            'kind': 'equipment',
            'equip_id': equip_id,
        }
    else:
        item = {'name': name, 'kind': 'equipment'}
    state['last'] = _append_item(items, item, state['group'], state['choose'])


def parse_rewards(value, slot_items=None, equip_names=None):
    """Parse a 任务表 奖励 value into structured rewards.

    Returns {"resources": {...}, "items": [...]}.  Each item has:
    name, kind, count, group, choose, plus optional equip_id, improvement, bonus.
    """
    rewards = new_rewards()
    if not value:
        return rewards
    slot_items = slot_items or {}
    equip_names = equip_names or {}
    items = rewards['items']
    state = {'group': 0, 'choose': 1, 'last': None}
    for kind, content, adjacent in _tokenize(value):
        if kind == 'text':
            _handle_text(content, state, items, adjacent)
        elif kind == 'template':
            _handle_template(content, state, items, slot_items, equip_names)
        else:
            _handle_wikilink(content, state, items, equip_names)
    return rewards
