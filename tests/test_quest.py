import unittest

import wikitextparser as wtp

from src.kcwiki.quest import Quest
from src.kcwiki.quests import Quests


class QuestRewardTest(unittest.TestCase):
    def test_source_template_on_next_line(self):
        template = wtp.parse(
            "{{任务表|编号=A10|<!--120-->|奖励='''{{应急修理要员}}×1'''\n"
            "{{装备获取途径/来源|装备=042|途经=[[任务#A10|第六驱逐队]]|备注=A10}}\n"
            "|备注=只配置任务要求的舰娘}}"
        ).templates[0]

        quest = Quest.from_wt_template(template, {})

        self.assertEqual(quest.memo, "应急修理要员×1")
        self.assertEqual(quest.memo2, "只配置任务要求的舰娘")

    def test_multiple_sources_with_nested_templates(self):
        template = wtp.parse(
            "{{任务表|<!--101-->|奖励={{装备奖励|编号=205}}×1"
            "{{装备获取途径/来源|装备=205|说明={{F6F-3|25px}}×1}}"
            "{{装备获取途径/来源|装备=233}}、{{开发资材}}×2}}"
        ).templates[0]

        quest = Quest.from_wt_template(template, {205: "F6F-3"})

        self.assertEqual(quest.memo, "F6F-3×1、开发资材×2")

    def test_equipment_inside_source_is_not_a_reward(self):
        template = wtp.parse(
            "{{任务表|<!--102-->|奖励={{开发资材}}×1"
            "{{装备获取途径/来源|说明={{装备奖励|编号=999}}}}}}"
        ).templates[0]

        quest = Quest.from_wt_template(template, {})

        self.assertEqual(quest.memo, "开发资材×1")


class QuestDescriptionTest(unittest.TestCase):
    def parse_quest(self, text):
        quests = Quests()
        quests.files = {1: [text]}
        quests.quests = []
        return quests.parse()[1][0]

    def test_pre_maintenance_requirements_are_omitted(self):
        history = (
            '<div class="mw-collapsible mw-collapsed" style="margin-top:6px;">'
            "'''▼ 2026/11/24维护前 ▼'''<div>以第四号海防舰、Ranger等参加演习</div></div>"
        )
        quest = self.parse_quest(
            "{{任务表|编号=2611Cw2|<!--386-->前置=Bd5"
            "|中文任务说明=以岛根丸、熊野丸等参加演习" + history +
            "|备注=期间限定{{Red|周常}}任务<br />取得3次演习S胜。" + history + "}}"
        )

        self.assertEqual(quest.desc, "以岛根丸、熊野丸等参加演习")
        self.assertEqual(quest.memo2, "期间限定周常任务 取得3次演习S胜。")

    def test_other_collapsed_notes_and_following_text_are_preserved(self):
        quest = self.parse_quest(
            "{{任务表|<!--386-->|备注=现行条件"
            "<div class='mw-collapsed extra mw-collapsible'>▼ 维护前 ▼"
            "<div>{{Red|旧条件}}</div></div>"
            "<div class='mw-collapsible mw-collapsed'>▼ 攻略 ▼<div>旗舰要求</div></div>"
            "<div>▼ 维护前 ▼</div>补充说明}}"
        )

        self.assertEqual(
            " ".join(quest.memo2.split()),
            "现行条件 ▼ 攻略 ▼ 旗舰要求 ▼ 维护前 ▼ 补充说明",
        )
