"""Enemies along the way of a quest (docs/quests.md). Level scripts have groups whose names say "on the way", "corridor", "patrol" or "guard
at the gate", and that no step names. Nobody has to defeat them. From which step on they are there is put together here from the place, the
order of the steps and the names: ours, not known. The same goes for how near the player has to be."""
import math
import random

import enemies
import fights
import seen
import steps

NEAR = 60.0  # metres from the player where a group appears
MOST = 9  # so many of them at the same time
SQUAD = 3  # in a group whose name does not say who is in it, as in the fights (steps.Fight.soldiers)
SOLDIERS = {**enemies.SOLDIERS, "Vex": ["Goblin_SlapRifle"]}
# (quest, idx of the first step) -> (level script, race, "folder/name" of the groups). They wait until the next entry of the quest begins
WAYS = {
    (10201, 14): ("PQ-D7-01", "Cabal", "^大门第一场战斗/中近巡逻"),
    (10201, 11): ("PQ-D7-01", "Cabal", "^逃生段/门口拦截"),  # the way back
    (10212, 103): ("PQ-D9-02-lwt", "Cabal", "沿途怪.*守门"),  # aboard the Leviathan
    (10232, 1): ("PQ_C8-2", "Cabal", "/路边小队"),
    (10232, 18): ("PQ_C8-2", "Cabal", "^沿途战斗/波1"),
    (20103, 3): ("Tayn-2_JSC", "Fallen", "^路途刷怪/.*门前"),
    (20416, 202): ("AttalQuest03", "Fallen", "/2-2沿途小怪2"),
    (20416, 302): ("AttalQuest03", "Fallen", "/2-4沿途小怪"),
    (20416, 305): ("AttalQuest03", "Fallen", "/3-4沿途小怪2"),
    (20416, 402): ("AttalQuest03", "Fallen", "/4-1路途小怪"),
    (20422, 203): ("UmekoQuest01", "Fallen", "/2-2_悄悄话_指引小怪"),
    (20422, 301): ("UmekoQuest01", "Fallen", "/3-1_吊机_沿途小怪"),
    (20424, 402): ("UmekoQuest02", "Fallen", "^沿途/进入工厂_自爆飞机"),
    (20434, 102): ("JarenQuest02_1", "Cabal", "/沿途2_刷怪笼2"),
    (20436, 204): ("JarenQuest03_2", "Cabal", "^战斗1（沿途）/战斗1_刷怪笼2"),
    (20436, 301): ("JarenQuest03_2", "Cabal", "^战斗1（沿途）/战斗1_刷怪笼1"),
    (20701, 20): ("FinnalaPreQuest", "Cabal", "房间1过渡"),
    (20704, 15): ("FinnalaQuest03", "Cabal", "^过渡刷怪集合/.*房1"),
    (20704, 16): ("FinnalaQuest03", "Cabal", "^过渡刷怪集合/.*房2平台[13]"),
    (20704, 8): ("FinnalaQuest03", "Cabal", "^过渡刷怪集合/.*房2平台6"),
    (20801, 12): ("Ikora_Quest01_OldCity", "Fallen", "战斗2-通道怪[12]$"),
    (20801, 28): ("Ikora_Quest01_OldCity", "Fallen", "战斗4-(拦路狙击1|近战怪)"),
    (20814, 23): ("Estela_Quest02_RSR", "Cabal", "推进沿途.*(区域1右侧|区域2)$"),
    (20814, 28): ("Estela_Quest02_RSR", "Cabal", "推进沿途.*区域[34]"),
    (20824, 12): ("Efrideet_Quest02_GP", "Fallen", "战斗0-通道布怪"),
    (20902, 6): ("XuanweiQuest01", "Cabal", "/基地门口-小队"),
    (20904, 19): ("XuanweiQuest02", "Cabal", "/隧道-"),
    (20906, 16): ("XuanweiQuest03", "Cabal", "/回防阻挡怪"),
    (210406, 21): ("MaruQuest03", "Fallen", "^男爵战斗/男爵(前|中|后)"),
    (630001, 4): ("Camp_TaiKongDianTi_1", "Fallen", "^/走廊"),
    (630011, 4): ("Camp_KarstCave_Common", "Vex", "/门口VEX"),
    (630013, 9): ("Camp_CabalStrike4_Common", "Cabal", "^过度房间"),
    (640023, 4): ("Redsea_Daily_Redsea_sp04", "Cabal", "^B_山路/"),
}


def entry(quest, done, idx):
    """The entry that the player is at: the last one that has begun, or None."""
    return next(((quest, each) for each in [idx, *reversed(done)] if (quest, each) in WAYS), None)


def groups(where):
    """[(key, prefabs, position)] of an entry."""
    script, race, names = WAYS[where]
    found = []
    for _, key, thing in fights.groups(steps.level(script), [names]):
        prefabs = seen.crew(key) or fights.prefabs(race, thing)
        if not prefabs:
            prefabs = [f"Common_{race}_{kind}_Normal" for kind in random.Random(key).choices(SOLDIERS[race], k=SQUAD)]
        if prefabs:
            found.append((key, prefabs, fights.place(thing)))
    return found


class Wayside:
    def __init__(self, session):
        self.session = session
        self.at = {}  # quest -> (its entry, the place where that is, the groups that have not come yet)
        self.crowds = []  # [(quest, its group that is there)]

    def begin(self, quest, done, idx, places):
        """A step begins that the player follows. places: {idx of a step: where it is, 0 anywhere}."""
        where = entry(quest, done, idx)
        if where and self.at.get(quest, (None,))[0] != where:
            self.at[quest] = where, places.get(where[1]) or self.session.quests.here(), groups(where)

    def over(self, quest):
        """The quest has ended: nobody comes any more. Who is there stays."""
        self.at.pop(quest, None)

    def leave(self, quest):
        """The player follows another quest. When he comes back to this one, they come again."""
        self.over(quest)
        self.drop(lambda whose, group: whose == quest)

    def drop(self, which):
        for each in [each for each in self.crowds if which(*each)]:
            self.crowds.remove(each)
            if each[1] in self.session.enemies.groups:
                self.session.enemies.remove(each[1])
                self.session.enemies.groups.remove(each[1])

    def tick(self, region):
        """Who comes, and who is far behind the player. region: quests.region, a phase belongs to its map."""
        if not self.at and not self.crowds:
            return
        player, all_groups = self.session.position, self.session.enemies.groups
        self.drop(lambda _, group: group not in all_groups or math.dist(group.points[0], player) > enemies.FAR)
        if self.session.quests.over or self.session.quests.away() or self.session.quests.loading():
            return  # whoever comes while the client still loads the place is an error for it: his weapon has no body
        there = sum(self.session.monsters.get(enemy.eid, 0) > 0 for _, group in self.crowds for enemy in group.members)
        for quest, (_, place, waiting) in self.at.items():
            for each in sorted(waiting, key=lambda each: math.dist(each[2], player)) if region(place) == region(self.session.quests.here()) else ():
                if math.dist(each[2], player) > NEAR or there and there + len(each[1]) > MOST:
                    break
                waiting.remove(each)
                there += len(each[1])
                self.crowds.append((quest, self.session.enemies.come(None, each[1], each[2], random.uniform(-math.pi, math.pi), None, {})))
