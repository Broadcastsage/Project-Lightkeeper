"""Fights of quests that the step does not name (docs/quests.md). The step waits for a signal or a counter of the live server
(TaskWaitEtsSignal, TaskEtsVarCheck), and what gives it is not in the client. But the level script has the groups, in folders. Which of
them belong to a step is put together here from the place, the order of the steps and the names: ours, not known.

The name of a group often says who is in it ("3N": three normal ones, "1E": an elite)."""
import re

import combat

RANKS = {"N": "Normal", "E": "Elite", "H": "Head"}
WORDS = {  # what the names say -> who that is. The first that fits counts
    "Cabal": [("装甲", "Colossus_HeavySlugThrower"), ("百夫长", "Centurion_BFG"), ("狙|辅助|灵能", "Psion_SniperRifle"), ("角斗士|刀", "Gladiator_Cleaver"), ("炮台", "Scorpius_Default"),
              ("战兽|狗|近战", "WarBeast_Default"), ("盾|方阵", "Phalanx_SlugRifle"), ("火枪", "Incendior_MagmaThrower"),
              ("霰弹|喷子", "Legionary_ShotGun"), ("军团|步枪|防守|主体|填充", "Legionary_SlugRifle"),
              ("机制|精英|boss|头目", "Centurion_BFG")],  # 201003: a centurion has the key
    "Fallen": [("队长", "Captain_Blade"), ("魔眼", "Servitor_Default"), ("自爆", "Shank_Exploder"), ("重型机", "HeavyShank_Turret"), ("线融", "HeavyShank_Turret"), ("飞狙", "Shank_Sniper"),
               ("狙击", "Vandal_WireRifle"), ("飞机", "Shank_Pistol"), ("近战精英|隐身|劫匪", "Marauder_Blade"), ("长枪|长矛", "Wretch_Spear"), ("近战", "Wretch_Spear"),
               ("枪兵|暴徒", "Vandal_Rifle"), ("手枪", "Dreg_Pistol"),
               ("机制", "Captain_Blade")],
    "Hive": [("虫瘤", "Ogre_Default"), ("boomer", "Knight_Boomer"), ("狙击", "Acolyte_SoulfireRifle"), ("手枪|仆从", "Acolyte_Shredder"), ("女巫", "Wizard_Default"), ("爆炸", "Thrall_Cursed"),
             ("近战|小鬼|小怪", "Thrall_Default")],
    "Vex": [("米诺陶", "Minotaur_SlapRifle"), ("小怪", "Goblin_SlapRifle")]}
ALONE = "头目|机制|装甲|百夫长|队长|炮台|精英|boss|狙|刀|角斗士|虫瘤|boomer|火枪"  # one of them stands there, or else it is
SOME = 2
STRONG = "头目|机制|精英|百夫长|队长|装甲|boss|火枪|boomer|虫瘤"
NUMBERS = {sign: number for number, sign in enumerate("一二三四五", 1)}

# (quest, idx of the step) -> (level script, race, [what is fought at the same time: "folder/name" of the groups])
FIGHTS = {
    (10201, 16): ("PQ-D7-01", "Cabal", ["^基座战斗/", "^第一波机制/", "^第二波机制/", "^第三波机制/"]),
    (10213, 105): ("PQ-D9-03-jg", "Cabal", ["^1-5_刷怪笼&怪/"]),  # Zaul and eleven tentacles
    (20106, 26): ("Tan-2_Quest02_JSC", "Fallen", ["战斗2.*第一波", "战斗2.*第二波", "战斗2.*第三波"]),
    (20106, 33): ("Tan-2_Quest02_JSC", "Fallen", ["战斗4"]),
    (20108, 28): ("Tan-2_Quest03_JSC", "Hive", ["/最终战前-表演用虫瘤"]),
    (20401, 6): ("TricksterPreQuest", "Fallen", ["^怪物/(02|05|25)", "^怪物/飞船(01|10)-飞机", "^怪物/飞船(00|05)-"]),
    (20401, 22): ("TricksterPreQuest", "Fallen", ["^怪物/(飞船01-41|飞船02-45|48)", "^怪物/55", "^怪物/(58|99)"]),
    (20403, 10): ("TristerSubQuest01B", "Fallen", ["^控制室.*-W1", "^控制室.*-W2", "^控制室.*-W3"]),
    (20404, 2): ("TricksterSubQuest02", "Fallen", ["^Part1刷怪/"]),
    (20404, 5): ("TricksterSubQuest02", "Fallen", ["^Part2刷怪/(01|03|04|尤里克斯)"]),
    (20405, 27): ("TricksterSubQuest03B", "Fallen", ["^刷怪/", "/尤里克斯"]),
    (20405, 48): ("TricksterSubQuest03B", "Fallen", ["战斗A"]),
    # the number of a group seems to be how far the defence has got (01 to 76)
    (20403, 17): ("TristerSubQuest01B", "Fallen", ["^中枢刷怪集合/0", "^中枢刷怪集合/1", "^中枢刷怪集合/3", "^中枢刷怪集合/5", "^中枢刷怪集合/[67]"]),
    (20405, 53): ("TricksterSubQuest03B", "Fallen", ["^波次1/", "^波次2/", "战斗C"]),
    (20416, 407): ("AttalQuest03", "Fallen", ["/4-1超级魔眼"]),
    (20701, 3): ("FinnalaPreQuest", "Cabal", ["^进门.*(原型|过渡|战兽)", "^进门.*(高台|狙击|百夫长)"]),
    (20701, 16): ("FinnalaPreQuest", "Cabal", ["^深入.*房间3初始", "^深入.*房间3(火枪|后方|补充)"]),
    (20702, 8): ("FinnalaQuest01", "Cabal", ["围攻刷怪-波1", "围攻刷怪-波3"]),
    (20702, 26): ("FinnalaQuest01", "Cabal", ["清理.*(入口|进房)", "清理.*波1", "清理.*波2"]),
    (20703, 2): ("FinnalaQuest02", "Cabal", ["^进入"]),
    (20703, 23): ("FinnalaQuest02", "Cabal", ["清理.*波1", "清理.*波2", "清理.*波3", "清理.*波4"]),
    (20704, 3): ("FinnalaQuest03", "Cabal", ["^生存.*波0", "^生存.*波2", "^生存.*波3"]),
    (20704, 9): ("FinnalaQuest03", "Cabal", ["^防守.*波1", "^防守.*波2", "^防守.*波3", "^防守.*波4", "^防守.*波5"]),
    (20710, 12): ("RossiPreQuest", "Cabal", ["^B战斗.*(初始|跳下[12])", "^B战斗.*跳下[34]", "^B战斗.*(百夫长|狙击)"]),
    (20710, 13): ("RossiPreQuest", "Cabal", ["^D战斗集合/.*初始", "^D战斗集合/.*波2", "^D战斗集合/.*波3"]),
    (20712, 14): ("RossiQuest02", "Cabal", ["F刷怪-波1", "F刷怪-波2", "F原型"]),
    (20712, 19): ("RossiQuest02", "Cabal", ["D刷怪.*波1", "D刷怪-波2"]),
    (20712, 28): ("RossiQuest02", "Cabal", ["E.*波1", "E.*波2"]),
    (20713, 11): ("RossiQuest03", "Cabal", ["E.*通道", "E.*波1", "E.*波2", "E原型-装甲兵"]),
    (20812, 6): ("Estela_Quest01_RSR", "Cabal", ["战斗1.*波1", "战斗1.*波2", "战斗1.*波3"]),
    (20814, 22): ("Estela_Quest02_RSR", "Cabal", ["战斗4刷怪-.*主体", "战斗4.*(波2|boss)"]),
    (20816, 12): ("Estela_Quest03_RSR", "Cabal", ["战斗2.*(走廊|波1)", "战斗2.*波2"]),
    # the way to the place where he and Saladin shoot, and the two rounds of their contest there: the enemies are about 90 m away
    (20822, 47): ("Efrideet_Quest01_RSR", "Cabal", ["战斗4刷怪-波2主体", "战斗4刷怪-波2(霰弹|头目)"]),
    (20822, 37): ("Efrideet_Quest01_RSR", "Cabal", ["战斗3刷怪-波次1", "战斗3刷怪-波次2"]),
    (20822, 44): ("Efrideet_Quest01_RSR", "Cabal", ["战斗3刷怪-波次3", "战斗3刷怪-波次4"]),
    (20822, 25): ("Efrideet_Quest01_RSR", "Vex", ["战斗2-波次1"]),
    (20822, 22): ("Efrideet_Quest01_RSR", "Vex", ["战斗2-波次2"]),
    (20822, 27): ("Efrideet_Quest01_RSR", "Vex", ["战斗2-波次3"]),
    (201003, 16): ("Quest1", "Cabal", ["^战斗B/B2"]),
    (201003, 19): ("Quest1", "Cabal", ["^战斗A/A(15|16)", "^战斗A/A2"]),
    (201005, 15): ("AfterQuest2", "Fallen", ["/爆炸蜘蛛_1[0-2]"]),  # there are six, and the step counts to 3
    (210301, 10): ("GwynnSubPreQuest", "Hive", ["^01刷怪笼/"]),
    (210304, 14): ("GwynnSubQuest02", "Fallen", ["^2nd/2-2", "^2nd/2-破坏", "^3rd/"]),
    (210404, 14): ("MaruQuest02", "Fallen", ["演唱会第一波", "演唱会第二+波", "演唱会第三波"]),
    (210406, 17): ("MaruQuest03", "Cabal", ["守点刷怪第一波", "守点刷怪第二波", "守点间奏", "守点刷怪第三波"]),
    (210406, 22): ("MaruQuest03", "Fallen", ["^仓库Boss战/埃皮斯克斯小队"]),  # the squads of the baron
    # camps: the daily commissions. Their boss belongs to the TaskKillMonster beside it
    (630000, 1): ("Camp_Controlling_1", "Fallen", ["^中间刷怪/(前|中)", "^中间刷怪/(04a|后)"]),
    (630000, 3): ("Camp_Controlling_1", "Fallen", ["/boss-敌人1", "/boss-敌人2|^中间刷怪/boss-魔眼"]),
    (630001, 1): ("Camp_TaiKongDianTi_1", "Fallen", ["/堕落者枪兵", "/圆盘(魔眼|2-4)"]),
    (630002, 1): ("Camp_Liegu_1", "Hive", ["^S刷怪/0", "^S刷怪/(21|45|62)a"]),
    (630002, 2): ("Camp_Liegu_1", "Hive", ["^S刷怪/(11|22|47|61)a"]),
    (630003, 2): ("Camp_lanyue_1", None, ["第一波", "第二波", "第三波", "第四波"]),
    (630004, 2): ("Camp_houjie_1", None, ["第一波", "第二波", "第三波"]),
    (630005, 2): ("Camp_Feixu_1", "Fallen", ["^G怪物/0", "^G怪物/[123]"]),
    (630012, 5): ("Camp_CabalM10_Common", "Cabal", ["^第一波/", "^第二波/"]),
    (630014, 4): ("Camp_Bluff_Common", "Cabal", ["^A-洞窟/", "^A-机制相关/"]),  # the centurion has the core
    (630014, 11): ("Camp_Bluff_Common", "Cabal", ["^D-刷怪笼/D-(警戒|战兽|火枪)", "^D-刷怪笼/D-(狙|刀)"]),
    (630015, 1): ("Camp_Desert_Common", "Cabal", ["^A-怪物/", "^B-怪物/B-战兽"]),
    (630015, 4): ("Camp_Desert_Common", "Cabal", ["^B-怪物/B-S1$", "^B-怪物/B-S2$", "^B-怪物/B-S3$"]),
    (630015, 5): ("Camp_Desert_Common", "Cabal", ["^C-机制相关/C-炮台"]),
}
# Quests whose steps name the wrong race (all the camps say Fallen)
RACES = {630002: "Hive", 630012: "Cabal", 630014: "Cabal", 630015: "Cabal"}
CAGE = "笼子"  # a "cage" is where somebody appears who has the same name without this
# (quest, idx of the step) -> (level script, what has to be destroyed, what must not be). With a "/" it is the name of the group and its own
TARGETS = {
    (10201, 16): ("PQ-D7-01", "^格纳库装置", None),
    (10211, 203): ("PQ-D9-01-bb3", "^破坏物_火炬", None),  # braziers.py
    (10232, 30): ("PQ_C8-2", "^组件-正确", "^组件-错误"),
    (20106, 33): ("Tan-2_Quest02_JSC", "能量装置", None),
    (20405, 6): ("TricksterSubQuest03F", "^可破坏物3-", None),  # the three rifts
    (20434, 305): ("JarenQuest02_2", "升降台装置", None),
    (20434, 402): ("JarenQuest02_2", "^4-2_开门机关", None),
    (20436, 404): ("JarenQuest03_2", "^4-4_开门机关", None),
    (20436, 503): ("JarenQuest03_2", "^5-3_开门机关", None),
    (20710, 13): ("RossiPreQuest", "^D战斗集合/D组件-可破坏物$", None),
    (20801, 31): ("Ikora_Quest01_OldCity", "^强力摧毁", None),
    (20810, 28): ("Estela_Prequest_RSR", "符文1", None),
    (20810, 30): ("Estela_Prequest_RSR", "符文2", None),
    (20810, 34): ("Estela_Prequest_RSR", "符文3", None),
    (20810, 43): ("Estela_Prequest_RSR", "蛇脊骨", None),
    (20814, 13): ("Estela_Quest02_RSR", "考验1.*/符文-正确", "考验1.*/符文-错误"),  # the answers to the three trials
    (20814, 19): ("Estela_Quest02_RSR", "考验2.*/符文-正确", "考验2.*/符文-错误"),
    (20814, 21): ("Estela_Quest02_RSR", "考验3.*/符文-正确", "考验3.*/符文-错误"),
    (20812, 8): ("Estela_Quest01_RSR", "符文-幻影[35]", None),  # those where the next steps are
    (20814, 33): ("Estela_Quest02_RSR", "蛇牙", None),
    (20822, 25): ("Efrideet_Quest01_RSR", "^VEX透镜1-", None),
    (20822, 22): ("Efrideet_Quest01_RSR", "^VEX透镜2-", None),
    (20822, 27): ("Efrideet_Quest01_RSR", "^VEX透镜3-", None),
    (20902, 11): ("XuanweiQuest01", "^破坏目标1", None),
    (20902, 14): ("XuanweiQuest01", "^破坏目标2", None),
    (20902, 17): ("XuanweiQuest01", "^破坏目标3", None),
    (210404, 24): ("MaruQuest02", "^外部罐子", None),
    (630002, 3): ("Camp_Liegu_1", "^可破坏物", None),
    (630011, 3): ("Camp_KarstCave_Common", "^门口教学透镜", None),  # the live game wants the laser prism for these two
    (630011, 19): ("Camp_KarstCave_Common", "^透镜", None),
    (630012, 6): ("Camp_CabalM10_Common", "^战斗可破坏物$", None),  # generators of shields; the live game wants an overcharged battery thrown at them
    (630012, 13): ("Camp_CabalM10_Common", "^战斗可破坏物1", None),
    (630012, 11): ("Camp_CabalM10_Common", "^战斗可破坏物2", None),
    # "crack the data matrix": three things to hit. The live game wants the laser prism of the minotaur for it (their effectSkillList)
    **{(202450 + number, 2): (f"RSR_Human_Vex{number}", "^可破坏物", None) for number in range(2, 8)},
    **{(202500 + number, 2): (f"RSR_BB3_Vex{number}", "^可破坏物", None) for number in range(1, 4)},
}


# What these look like. The client's level scripts leave the model of a Destructible out, and without one it reports an error and shows nothing.
# (level script, name) -> model: the one of BaseModel whose name says that it is this. The others are an effect, or have a model that nothing names:
# they are there and can be hit, and only a marker shows where. A few have an effect for certain states instead (states)
NOTHING = "s3127"  # a model without anything to see
LOOKS = {
    ("RossiPreQuest", "^D组件-可破坏物$"): "s4070",  # destination destructible as a visible stand-in
    ("XuanweiQuest01", "^破坏目标"): "s5179",  # their prefab is the overload stabilizer of the Cabal, and so is the model
    ("JarenQuest0[23]_2", "升降台装置|开门机关"): "s5328",  # "JarenQuest - steam valve of the Cabal (destructible)"
    ("Estela_Prequest_RSR", "蛇脊骨"): "s4893",  # "Ahamkara - spine of a snake"
    ("MaruQuest02", "^外部罐子"): "s5266",  # "Maru, canister of ether"
}
SHOWS = ("shapeType", "shapeArgs", "shapeOffset", "scaleVec3", "configureRBData", "materialIDOnCreate", "canReportIdleEffectID", "customShowEffect",
         "customShowEffectForbidOnBroken", "customDestroyEffect",
         "destroyWhenBroken", "ignoredByMonster", "canBeExplode")

BREAKS = "Destructible", "LegacyDestructibleCrystal", "CombatDestructible"  # what can be destroyed
CRYSTAL = {"configureRBData": True, "shapeType": 1, "shapeArgs": [0.64, 0.0, 0.0], "shapeOffset": [0.0, 0.1, 0.0], "playDestroyEffectOnBroken": True}


def fits(script, thing, pattern):
    """Whether this thing of a level script is meant."""
    group = name(script.get((thing.get("Edit") or {}).get("parent"), {}))
    return bool(pattern) and thing["Type"] in BREAKS and bool(re.search(pattern, f"{group}/{name(thing)}" if "/" in pattern else name(thing)))


WHOLE, BROKEN = 2, 3  # Status_state of something that can be destroyed (UConst.SceneEntityStatus)


def states(thing):
    """The effects that the level script gives to something for certain states, and the state in which it is whole. The client plays them only
    if its state is that number exactly (StatusComponent.DoStateChangeLogic). It knows the list from its own level script; sending it does no harm."""
    shows = [state["Property"] for state in (thing.get("Status") or {}).get("stateToLogicList") or () if state["Property"].get("effectID")]
    if not shows:
        return {"Status_state": WHOLE}
    known = {show["logicStateID"] for show in shows}
    return {"Status_stateToLogicList": shows, "Status_state": WHOLE if WHOLE in known else min(known)}


def looks(script, thing):
    """What the client has to know to show something that can be destroyed."""
    model = next((model for (where, what), model in LOOKS.items() if re.fullmatch(where, script) and re.search(what, name(thing))), NOTHING)
    return {"charid": model, **states(thing), **(CRYSTAL if thing["Type"] == BREAKS[1] else {}), **{key: thing["Property"][key] for key in SHOWS if thing["Property"].get(key) not in (None, "")}}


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
    words = words.replace("重型Shank", "重型机")  # its letters are not ranks
    counted = [(kind(race, who, RANKS[rank.upper()]), int(number)) for who, number, rank in re.findall(r"([^\dNEHneh]+)(\d)([NEHneh])", words)]
    found = [prefab for prefab, number in counted if prefab for _ in range(number)]
    if found:
        return found
    if "*" in words:  # "百夫长+方阵*2-1": a centurion and two with shields, and it is the first group of that kind
        each = [(kind(race, who, "Elite" if re.search(STRONG, who) else "Normal"), int(number or 1)) for who, number in
                re.findall(r"([^+*\d-]+)(?:\*(\d))?", words)]
        return [prefab for prefab, number in each if prefab for _ in range(number)] or None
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


def caged(script, thing):
    """Who appears from a "cage" that has the name of somebody: [prefab], or None."""
    who = name(thing)
    return next(([each["PrefabID"]] for each in script.values() if who.endswith(CAGE) and each["Type"] == "Monster" and
                 name(each) == who.removesuffix(CAGE) and known(each.get("PrefabID"))), None)


def prefabs(race, thing):
    """Who comes from one entity of a level script, or None."""
    return [thing["PrefabID"]] if thing["Type"] == "Monster" and known(thing.get("PrefabID")) else crew(race, name(thing))
