import json
import os
import re

import requests
import wikitextparser as wtp

from src.kcwiki.equip_data import normalize_equip_name, parse_wiki_equip_module
from src.kcwiki.helper import filter_text
from src.kcwiki.quest import Quest
from src.kcwiki.constants import (
    BEFORE_PARSE_FILTERS,
    URL_LIST,
    SLOT_ITEM_URL,
    WIKI_EQUIP_DATA_URL,
    HEADERS,
)


class Quests:
    output = os.path.dirname(os.path.dirname(__file__))
    files = {}
    quests = []
    slot_items = {}

    def __init__(self):
        self.quest_map = None
        self.equip_names = {}
        self.reward_equip_names = {}
        self.wiki_equip = {}
        self.session = requests.Session()
        self.session.headers = HEADERS

    def query_solt_items(self):
        result = self.session.get(SLOT_ITEM_URL)
        with open(os.path.join(self.output, 'equip.json'), 'w') as f:
            f.write(result.text)
        items = json.loads(result.text)
        for item in items:
            self.slot_items[item["id"]] = item["chinese_name"] if item["chinese_name"] is not None else item["name"]
        self.query_wiki_equip_names()
        self._build_equip_maps()

    def query_wiki_equip_names(self):
        result = self.session.get(WIKI_EQUIP_DATA_URL)
        entries = parse_wiki_equip_module(result.text)
        if not entries:
            print('Warning: failed to parse kcwiki equip module, keep existing equip-wiki.json')
            return
        with open(os.path.join(self.output, 'equip-wiki.json'), 'w', encoding='utf-8') as f:
            json.dump(entries, f, ensure_ascii=False, indent=1)
            f.write('\n')
        self.wiki_equip = {entry['id']: entry for entry in entries}

    def load_solt_items(self):
        with open(os.path.join(self.output, 'equip.json')) as f:
            result = f.read()
            items = json.loads(result)
            for item in items:
                self.slot_items[item["id"]] = item["chinese_name"] if item["chinese_name"] is not None else item["name"]
        wiki_path = os.path.join(self.output, 'equip-wiki.json')
        if os.path.exists(wiki_path):
            with open(wiki_path, encoding='utf-8') as f:
                wiki_entries = json.load(f)
            if isinstance(wiki_entries, dict):
                wiki_entries = wiki_entries.values()
            self.wiki_equip = {entry['id']: entry for entry in wiki_entries}
        self._build_equip_maps()

    def _build_equip_maps(self):
        equip_names = {}
        reward_names = {}

        def add_name(name, equip_id, overwrite):
            if not name:
                return
            for key in (name, normalize_equip_name(name)):
                if overwrite:
                    equip_names[key] = equip_id
                else:
                    equip_names.setdefault(key, equip_id)

        for equip_id, entry in self.wiki_equip.items():
            cn_name = entry.get('chinese_name')
            jp_name = entry.get('name')
            add_name(cn_name, equip_id, True)
            add_name(jp_name, equip_id, True)
            name = cn_name or jp_name
            if name:
                reward_names[equip_id] = name
        for equip_id, name in self.slot_items.items():
            if name and equip_id not in reward_names:
                reward_names[equip_id] = name
            add_name(name, equip_id, False)
        self.equip_names = equip_names
        self.reward_equip_names = reward_names

    def set_output(self, path):
        self.output = path

    def query_raw_text(self):
        for index, url in enumerate(URL_LIST):
            result = self.session.get(url)
            self.files[index] = []
            self.save_raw_files(result.text, index)

    def save_raw_files(self, text, index):
        # text = filter_text(text, FILTERS)
        pages = text.split('页首}}\n')
        for page_index, page in enumerate(pages[1:]):
            output_path = os.path.join(self.output, 'rs')
            if not os.path.exists(output_path):
                os.makedirs(output_path)
            with open(os.path.join(output_path, '{}-{}.txt'.format(index, page_index)), 'w',
                      encoding='utf-8') as f:
                content = page.split('{{页尾')[0]
                f.write(content)
                self.files[index].append(content)

    def json(self):
        return [item.to_json() for item in self.quests]

    def save_json_kcq(self):
        for key in self.quest_map.keys():
            d = {}
            if key == 0:
                for quest in self.quests:
                    d.update(quest.to_dict_without_id())
                filename = os.path.join(self.output, 'quests-scn.json')
            else:
                for quest in self.quest_map[key]:
                    d.update(quest.to_dict_without_id())
                filename = os.path.join(self.output, 'quests-scn-new.json')

            with open(filename, 'w', encoding='utf-8') as f:
                content = json.dumps(d, sort_keys=True, ensure_ascii=False, indent=2)
                f.write(content)

    def parse(self):
        self.quest_map = {}
        for key in self.files.keys():
            self.quest_map[key] = []
            _quests = []
            for index, item in enumerate(self.files[key]):
                item = filter_text(item, BEFORE_PARSE_FILTERS)
                parsed = wtp.parse(item)
                for template in parsed.templates:
                    if template.name.strip() == '任务表':
                        if not template.comments:
                            continue
                        if not template.comments[0]:
                            continue
                        if template.comments[0].contents.strip() == '':
                            continue

                        quest = Quest.from_wt_template(
                            template=template,
                            items=self.slot_items,
                            equip_names=self.equip_names,
                            reward_equip_names=self.reward_equip_names)
                        _quests.append(quest)
            self.quest_map[key] = _quests
            self.quests.extend(_quests)
        return self.quest_map

