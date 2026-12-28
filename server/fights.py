"""Fights of quests that the step does not name (docs/quests.md). The step waits for a signal or a counter of the live server
(TaskWaitEtsSignal, TaskEtsVarCheck), and what gives it is not in the client. But the level script has the groups, in folders. Which of
them belong to a step is put together here from the place, the order of the steps and the names: ours, not known.

The name of a group often says who is in it ("3N": three normal ones, "1E": an elite)."""
import re

import combat

RANKS = {"N": "Normal", "E": "Elite", "H": "Head"}
WORDS = {  # what the names say -> who that is. The first that fits counts
    "Cabal": [("装甲", "Colossus_HeavySlugThrower"), ("百夫长", "Centurion_BFG"), ("狙击|辅助|灵能", "Psion_SniperRifle"), ("炮台", "Scorpius_Default"),
              ("战兽|狗|近战", "WarBeast_Default"), ("盾|方阵", "Phalanx_SlugRifle"), ("火枪", "Incendior_MagmaThrower"),
              ("霰弹|喷子", "Legionary_ShotGun"), ("军团|步枪|防守|主体|填充", "Legionary_SlugRifle"),
              ("机制|精英|boss", "Centurion_BFG")],  # 201003: a centurion has the key
    "Fallen": [("队长", "Captain_Blade"), ("魔眼", "Servitor_Default"), ("自爆", "Shank_Exploder"), ("线融", "HeavyShank_Turret"), ("飞狙", "Shank_Sniper"),
               ("狙击", "Vandal_WireRifle"), ("飞机", "Shank_Pistol"), ("近战精英", "Marauder_Blade"), ("长枪", "Wretch_Spear"), ("近战", "Wretch_Spear"),
               ("枪兵|暴徒", "Vandal_Rifle"), ("手枪", "Dreg_Pistol"),
               ("机制", "Captain_Blade")],
    "Hive": [("虫瘤", "Ogre_Default"), ("boomer", "Knight_Boomer"), ("手枪", "Acolyte_Shredder"), ("近战", "Thrall_Default")],
    "Vex": [("米诺陶", "Minotaur_SlapRifle"), ("小怪", "Goblin_SlapRifle")]}
ALONE = "机制|装甲|百夫长|队长|炮台|精英|boss|狙击|虫瘤|boomer|火枪"  # one of them stands there, or else it is
SOME = 2
STRONG = "机制|精英|百夫长|队长|装甲|boss|火枪|boomer|虫瘤"
NUMBERS = {sign: number for number, sign in enumerate("一二三四五", 1)}

# (quest, idx of the step) -> (level script, race, [what is fought at the same time: "folder/name" of the groups])
FIGHTS = {
    (10201, 16): ("PQ-D7-01", "Cabal", ["^基座战斗/", "^第一波机制/", "^第二波机制/", "^第三波机制/"]),
    (20106, 26): ("Tan-2_Quest02_JSC", "Fallen", ["战斗2.*第一波", "战斗2.*第二波", "战斗2.*第三波"]),
    (20106, 33): ("Tan-2_Quest02_JSC", "Fallen", ["战斗4"]),
    (20108, 28): ("Tan-2_Quest03_JSC", "Hive", ["/最终战前-表演用虫瘤"]),
    (20405, 27): ("TricksterSubQuest03B", "Fallen", ["^刷怪/", "/尤里克斯"]),
    (20405, 48): ("TricksterSubQuest03B", "Fallen", ["战斗A"]),
    (20405, 53): ("TricksterSubQuest03B", "Fallen", ["^波次1/", "^波次2/", "战斗C"]),
    (20416, 407): ("AttalQuest03", "Fallen", ["/4-1超级魔眼"]),
    (20702, 8): ("FinnalaQuest01", "Cabal", ["围攻刷怪-波1", "围攻刷怪-波3"]),
    (20702, 26): ("FinnalaQuest01", "Cabal", ["清理.*(入口|进房)", "清理.*波1", "清理.*波2"]),
    (20703, 2): ("FinnalaQuest02", "Cabal", ["^进入"]),
    (20703, 23): ("FinnalaQuest02", "Cabal", ["清理.*波1", "清理.*波2", "清理.*波3", "清理.*波4"]),
    (20712, 14): ("RossiQuest02", "Cabal", ["F刷怪-波1", "F刷怪-波2", "F原型"]),
    (20712, 19): ("RossiQuest02", "Cabal", ["D刷怪.*波1", "D刷怪-波2"]),
    (20712, 28): ("RossiQuest02", "Cabal", ["E.*波1", "E.*波2"]),
    (20713, 11): ("RossiQuest03", "Cabal", ["E.*通道", "E.*波1", "E.*波2", "E原型-装甲兵"]),
    (20822, 25): ("Efrideet_Quest01_RSR", "Vex", ["战斗2-波次1"]),
    (20822, 22): ("Efrideet_Quest01_RSR", "Vex", ["战斗2-波次2"]),
    (20822, 27): ("Efrideet_Quest01_RSR", "Vex", ["战斗2-波次3"]),
    (201003, 16): ("Quest1", "Cabal", ["^战斗B/B2"]),
    (201003, 19): ("Quest1", "Cabal", ["^战斗A/A(15|16)", "^战斗A/A2"]),
    (210301, 10): ("GwynnSubPreQuest", "Hive", ["^01刷怪笼/"]),
    (210304, 14): ("GwynnSubQuest02", "Fallen", ["^2nd/2-2", "^2nd/2-破坏", "^3rd/"]),
    (210404, 14): ("MaruQuest02", "Fallen", ["演唱会第一波", "演唱会第二+波", "演唱会第三波"]),
    (210406, 17): ("MaruQuest03", "Cabal", ["守点刷怪第一波", "守点刷怪第二波", "守点间奏", "守点刷怪第三波"]),
}
# (quest, idx of the step) -> (level script, what has to be destroyed, what must not be)
TARGETS = {
    (10201, 16): ("PQ-D7-01", "^格纳库装置", None),
    (10232, 30): ("PQ_C8-2", "^组件-正确", "^组件-错误"),
    (20106, 33): ("Tan-2_Quest02_JSC", "能量装置", None),
    (20434, 305): ("JarenQuest02_2", "升降台装置", None),
    (20434, 402): ("JarenQuest02_2", "^4-2_开门机关", None),
    (20436, 404): ("JarenQuest03_2", "^4-4_开门机关", None),
    (20436, 503): ("JarenQuest03_2", "^5-3_开门机关", None),
    (20801, 31): ("Ikora_Quest01_OldCity", "^强力摧毁", None),
    (20810, 28): ("Estela_Prequest_RSR", "符文1", None),
    (20810, 30): ("Estela_Prequest_RSR", "符文2", None),
    (20810, 34): ("Estela_Prequest_RSR", "符文3", None),
    (20810, 43): ("Estela_Prequest_RSR", "蛇脊骨", None),
    (20822, 25): ("Efrideet_Quest01_RSR", "^VEX透镜1-", None),
    (20822, 22): ("Efrideet_Quest01_RSR", "^VEX透镜2-", None),
    (20822, 27): ("Efrideet_Quest01_RSR", "^VEX透镜3-", None),
    (20902, 11): ("XuanweiQuest01", "^破坏目标1", None),
    (20902, 14): ("XuanweiQuest01", "^破坏目标2", None),
    (20902, 17): ("XuanweiQuest01", "^破坏目标3", None),
    (210404, 24): ("MaruQuest02", "^外部罐子", None),
}


# What these look like. The client's level scripts leave the model of a Destructible out, and without one it reports an error and shows nothing.
# (level script, name) -> model: the one of BaseModel whose name says that it is this. The others are an effect, or have a model that nothing names:
# they are there and can be hit, and only a marker shows where
NOTHING = "s3127"  # a model without anything to see
LOOKS = {
    ("XuanweiQuest01", "^破坏目标"): "s5179",  # their prefab is the overload stabilizer of the Cabal, and so is the model
    ("JarenQuest0[23]_2", "升降台装置|开门机关"): "s5328",  # "JarenQuest - steam valve of the Cabal (destructible)"
    ("Estela_Prequest_RSR", "蛇脊骨"): "s4893",  # "Ahamkara - spine of a snake"
    ("MaruQuest02", "^外部罐子"): "s5266",  # "Maru, canister of ether"
}
SHOWS = ("shapeType", "shapeArgs", "shapeOffset", "scaleVec3", "configureRBData", "materialIDOnCreate", "canReportIdleEffectID", "customDestroyEffect",
         "destroyWhenBroken", "ignoredByMonster", "canBeExplode")


def looks(script, thing):
    """What the client has to know to show something that can be destroyed."""
    model = next((model for (where, what), model in LOOKS.items() if re.fullmatch(where, script) and re.search(what, name(thing))), NOTHING)
    return {"charid": model, **{key: thing["Property"][key] for key in SHOWS if thing["Property"].get(key) not in (None, "")}}


def targets(quest, node):
    """What has to be destroyed in a step: (level script, names, names of what must not be), or nothing."""
    return TARGETS.get((int(quest), (node.get("Param") or {}).get("idx")), ("",))


def of(quest, node):
    """The fight of a step, or None."""
    return FIGHTS.get((int(quest), (node.get("Param") or {}).get("idx")))


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def known(prefab):
    return prefab in combat.table("BasePrefab/MonsterPrefab")


def kind(race, words, rank):
    """The prefab for a name, or None. Not everybody has every rank."""
    for word, who in WORDS[race]:
        if re.search(word, words):
            return next((prefab for prefab in (f"Common_{race}_{who}_{each}" for each in (rank, "Normal", "Elite")) if known(prefab)), None)


def crew(race, words):
    """Who is in a group, as its name says it: [prefabs], or None."""
    if race not in WORDS:
        return None
    counted = [(kind(race, who, RANKS[rank.upper()]), int(number)) for who, number, rank in re.findall(r"([^\dNEHneh]+)(\d)([NEHneh])", words)]
    found = [prefab for prefab, number in counted if prefab for _ in range(number)]
    if found:
        return found
    one = kind(race, words, "Elite" if re.search(STRONG, words) else "Normal")
    return [one] * (1 if re.search(ALONE, words) else SOME) if one else None


def groups(script, stages):
    """[(stage, key, entity)] of a level script."""
    found = []
    for key, thing in script.items():
        if thing["Type"] in ("Monster", "BatchSpawn"):
            path = f"{name(script.get((thing.get('Edit') or {}).get('parent'), {}))}/{name(thing)}"
            stage = next((number for number, pattern in enumerate(stages) if re.search(pattern, path)), None)
            if stage is not None:
                found.append((stage, key, thing))
    return sorted(found, key=lambda each: each[:2])


def place(thing):
    inside = thing["Property"]
    return list(inside.get("position") or inside.get("translation"))


def prefabs(race, thing):
    """Who comes from one entity of a level script, or None."""
    return [thing["PrefabID"]] if thing["Type"] == "Monster" and known(thing.get("PrefabID")) else crew(race, name(thing))
