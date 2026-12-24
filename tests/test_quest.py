import unittest

import wikitextparser as wtp

from src.kcwiki.quest import Quest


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
