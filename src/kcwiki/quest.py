import json
import re

from src.kcwiki.constants import WT_FILTERS
from src.kcwiki.helper import filter_text
from src.kcwiki.rewards import (
    RESOURCE_FIELDS,
    new_rewards,
    parse_resource_value,
    parse_rewards,
)


class Quest:

    def __init__(self, name=None, id=None, code=None, memo="", memo2="", desc="", pre=None, rewards=None):
        if pre is None:
            pre = []
        if rewards is None:
            rewards = new_rewards()
        self.name = name
        self.id = id
        self.code = code
        self.memo = memo
        self.memo2 = memo2
        self.desc = desc
        self.pre = pre
        self.rewards = rewards

    def __repr__(self):
        return f"Quest(name={self.name}, id={self.id}, code={self.code}, memo={self.memo}, memo2={self.memo2}, desc={self.desc}, pre={self.pre})"

    def to_json(self):
        return json.dumps(self.__dict__, ensure_ascii=False)

    def to_dict(self):
        return {
            self.id: self.__dict__
        }

    def to_dict_without_id(self):
        return {
            self.id: {
                i: self.__dict__[i] if i != 'memo' else f'奖励:{self.__dict__[i]}' for i in self.__dict__.keys() if i != 'id'
            }
        }

    @classmethod
    def from_json(cls, json_data):
        data = json.loads(json_data)
        return cls(**data)

    @classmethod
    def from_wt_template(cls, template, items, equip_names=None, reward_equip_names=None):
        quest = cls()
        quest.rewards = new_rewards()
        quest.id = template.comments[0].contents.strip()
        for arg in template.arguments:
            name = arg.name.strip()
            value = arg.value.strip()
            if name in RESOURCE_FIELDS:
                quest.rewards['resources'][RESOURCE_FIELDS[name]] = parse_resource_value(arg.value)
            if name == '编号':
                quest.code = re.sub(r'<!--.*?-->', '', value).strip()
            if '前置' in name and value.encode().isalnum():
                quest.pre.append(value)
            if name == '中文任务名字':
                quest.name = filter_text(value, WT_FILTERS)
            if name == '中文任务说明':
                quest.desc = filter_text(value, WT_FILTERS)
            if name == '奖励':
                quest.rewards['items'] = parse_rewards(
                    arg.value,
                    reward_equip_names if reward_equip_names is not None else items,
                    equip_names or {})['items']
                for i in arg.templates:
                    if i.name.strip().startswith('装备奖励'):
                        for _ in i.arguments:
                            if _.name.strip().startswith('编号'):
                                value = value.replace(i.string, items[int(_.value.strip())])
                for link in arg.wikilinks:
                    if '|' in link:
                        link_items = link.text.split('|')
                        for link_item in link_items:
                            if 'link=' in link_item:
                                link_name = link_item.replace('link=', '')
                                value = value.replace(link.string, f'「{link_name}」')
                quest.memo = filter_text(value, WT_FILTERS)
            if name == '备注':
                quest.memo2 = filter_text(value, WT_FILTERS)
        return quest
