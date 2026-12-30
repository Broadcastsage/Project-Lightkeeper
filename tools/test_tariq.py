"""Tariq's Solar energy and Weapon Mastery (server/cn_tarik.py): simulated fights, no game needed.

python -I tools/test_tariq.py [folder with the tables]

Written by criersjs7030-ux for the Lightkeeper CN Character Lab (AGPL-3.0),
https://github.com/criersjs7030-ux/Lightkeeper-CN-Character-Lab, and changed to run like the other tests here."""
import os
import sys
from types import SimpleNamespace
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import relics  # noqa: E402
import training  # noqa: E402
from abilities import KEY_PARENT, KEY_SPELL  # noqa: E402
from prologue import (CMD_EFFECT, CMD_HIT, CMD_SKILL, CMD_START, KEY_BLAST, KEY_BULLET, KEY_HIT_POS, KEY_ID,  # noqa: E402
                      KEY_SHOT, KEY_SKILL, KEY_TARGET_ID)

PISTOL, LAUNCHER = "aw07c01", "aw13b02"
TARIQ = "h311"


def session(rank=4, weapon=PISTOL, count=1):
    simfight.clock[0] = 1000.
    s = simfight.session(TARIQ)
    s.guids[s.avatar_id] = 1
    s.artifacts.places = lambda role: {}
    levels = {k: int(k in relics.AT_FIRST) for k in relics.FIELDS}
    levels.update(dict.fromkeys(list(relics.MASTERY)[:rank], 1))
    s.relics.levels[TARIQ] = levels
    s.avatar["roles"][TARIQ] = {"primeLevel": 0, "reliquaryData": {
        "levelData": {str(k): v for k, v in levels.items()}}}
    s.combat.props()
    s.landed = s.arrived = s.settled = True
    s.reads = 0
    s.abilities.first(TARIQ, weapon)
    s.weapons = {"W": {"weaponID": weapon, "level": 60, "enhanceLevel": 0}}
    s.slot = "energy" if weapon == LAUNCHER else "kinetic"
    s.ammo = {s.slot: ["W", weapon, 40, 100]}
    s.traits.reset()
    # The same kind of high-HP synthetic enemy as upstream tools/test_traits.py.
    targets = {}
    for i in range(count):
        eid = bytes([65 + i]) * 16
        pos = [10., 0., float(i)]
        targets[eid] = SimpleNamespace(eid=eid, prefab_id=training.SOFT, pos=pos, walker=None,
                                       immune=False, bursts=False, parts=[], session=s)
        s.monsters[eid] = s.full[eid] = 1e9
        s.places[eid] = pos
    s.enemies.find = targets.get
    return s, list(targets.values())


def rpc(s, command, data):
    s.cs_SkillLite__HandleTotalSkillLiteEventFromRPC(s.avatar_id, [[s.avatar_id.decode(), command, data]])


def hit(s, cid, *targets, splash=False):
    rpc(s, CMD_HIT, {KEY_ID: cid, KEY_BLAST: 2 if splash else 1, 16: [
        {KEY_TARGET_ID: t.eid.decode(), KEY_HIT_POS: t.pos} for t in targets]})


def round_trip(s, cid, *, direct=(), splash=(), ground=None):
    weapon = s.ammo[s.slot][1]
    bullet = simfight.combat.table("WeaponData")[weapon]["bulletID"]
    if ground is not None:
        s.cs_TargetProxy__BulletImpactInAreaWithWeaponInfo(s.avatar_id, ground, bullet, weapon)
    rpc(s, CMD_SKILL, {KEY_ID: cid - 1, KEY_SHOT: cid})
    rpc(s, CMD_EFFECT, {KEY_ID: cid, KEY_PARENT: cid - 1, KEY_BULLET: bullet})
    if direct:
        hit(s, cid, *direct)
    if splash:
        hit(s, cid, *splash, splash=True)
    rpc(s, 15, {KEY_ID: cid})


def blades(s, target=None, contacts=2):
    rpc(s, CMD_START, {KEY_ID: 100, KEY_SKILL: 1159})
    for cid in range(200, 200 + contacts):
        rpc(s, CMD_EFFECT, {KEY_ID: cid, KEY_PARENT: 100, KEY_SPELL: 661 if contacts == 2 else 662})
        if target:
            hit(s, cid, target)
    for cid in range(200, 200 + contacts):
        rpc(s, 11, {KEY_ID: cid, 7: list(s.position)})


def energy(s):
    return s.abilities.known["Slot_slotData"][90]["curEnergy"]


def advance(s, seconds):
    simfight.clock[0] += seconds
    s.abilities.tick(simfight.clock[0])
    s.feats.tick(simfight.clock[0])


class TariqTests(unittest.TestCase):
    def test_pistol(self):
        s, (t,) = session()
        round_trip(s, 301)
        self.assertEqual(energy(s), 0)
        for n in range(1, 11):
            round_trip(s, 301 + 2 * n, direct=[t])
            self.assertEqual(energy(s), 1.5 * n)
        self.assertLess(s.monsters[t.eid], s.full[t.eid])

    def test_only_the_direct_hit_counts(self):
        # Negative control for the observed CN sidearm behavior. An ordinary
        # direct hit earns 1.5. Waiting and completing a reload earn nothing.
        s, (t,) = session(weapon="aw07s02")
        s.ammo[s.slot][2] = 1
        round_trip(s, 301, direct=[t])
        self.assertEqual(energy(s), 1.5)
        advance(s, 1.)
        self.assertEqual(energy(s), 1.5)
        s.cs_Weapon__OnReloadEnd(s.avatar_id, s.slot)
        self.assertGreater(s.ammo[s.slot][2], 0)
        advance(s, 5.)
        self.assertEqual(energy(s), 1.5)

    def test_grenade_per_target(self):
        s, (a, b, c) = session(weapon=LAUNCHER, count=3)
        round_trip(s, 301, direct=[a])
        self.assertEqual(energy(s), 3)
        round_trip(s, 303, splash=[a])
        self.assertEqual(energy(s), 6)
        round_trip(s, 305, direct=[a], splash=[a])
        self.assertEqual(energy(s), 9)
        c.immune = True
        round_trip(s, 307, direct=[a], splash=[a, b, c])
        self.assertEqual(energy(s), 15)
        self.assertEqual(s.monsters[c.eid], s.full[c.eid])

    def test_mastery_splash_and_expiry(self):
        s, (t,) = session()
        blades(s)
        self.assertEqual(energy(s), 0)
        round_trip(s, 301, ground=t.pos)
        self.assertEqual(energy(s), 1.5)
        round_trip(s, 303, direct=[t])
        self.assertEqual(energy(s), 4.5)
        advance(s, 10.)
        round_trip(s, 305, direct=[t])
        self.assertEqual(energy(s), 6)

    def test_blades_and_howl(self):
        for rank, first, second in [(0, 1.5, 1.5), (3, 3., 3.), (4, 4.5, 3.)]:
            with self.subTest(rank=rank):
                s, (t,) = session(rank=rank)
                blades(s, t)
                self.assertEqual(energy(s), 3)
                round_trip(s, 301, direct=[t])
                self.assertEqual(energy(s), 3 + first)
                round_trip(s, 303, direct=[t])
                self.assertEqual(energy(s), 3 + first + second)
                advance(s, 1.)
                round_trip(s, 305, direct=[t])
                self.assertEqual(energy(s), 3 + 2 * first + second)

    def test_mastery_counts_each_victim(self):
        s, (a, b, c) = session(count=3)
        blades(s)
        round_trip(s, 301, direct=[a])
        self.assertEqual(energy(s), 6)  # one bullet, three mastery hits
        b.immune = True
        round_trip(s, 303, ground=a.pos)
        self.assertEqual(energy(s), 9)  # two mastery hits
        self.assertLess(s.monsters[c.eid], s.full[c.eid])

    def test_weapon_swap_and_death(self):
        s, (t,) = session()
        round_trip(s, 301, direct=[t])
        s.abilities.hold(LAUNCHER)
        self.assertEqual(energy(s), 1.5)
        s.combat.dead = True
        s.feats.died()
        self.assertEqual(energy(s), 0)
        s.combat.dead = False
        s.abilities.hold(PISTOL)
        round_trip(s, 303, direct=[t])
        self.assertEqual(energy(s), 1.5)

    def test_vortex(self):
        s, (t,) = session()
        rpc(s, CMD_START, {KEY_ID: 100, KEY_SKILL: 452})
        rpc(s, CMD_EFFECT, {KEY_ID: 200, KEY_PARENT: 100, KEY_SPELL: 401})
        hit(s, 200, t)
        self.assertEqual(energy(s), 1.5)
        # An effect carrying a split vortex has no damage of its own.
        rpc(s, CMD_EFFECT, {KEY_ID: 201, KEY_PARENT: 100, KEY_SPELL: 395})
        hit(s, 201, t)
        self.assertEqual(energy(s), 1.5)

    def test_full_meter_and_six_contacts(self):
        s, (t,) = session(weapon=LAUNCHER)
        for n in range(100):
            if not s.ammo[s.slot][2]:
                s.cs_Weapon__OnReloadEnd(s.avatar_id, s.slot)
            round_trip(s, 301 + 2 * n, splash=[t])
        self.assertEqual(energy(s), 300)
        blades(s, t, contacts=6)
        self.assertEqual(energy(s), 9)
        rpc(s, CMD_START, {KEY_ID: 700, KEY_SKILL: 452})
        for cid, spell in enumerate([401] + [874] * 6, 701):
            rpc(s, CMD_EFFECT, {KEY_ID: cid, KEY_PARENT: 700, KEY_SPELL: spell})
            hit(s, cid, t)
        self.assertEqual(energy(s), 19.5)

    def test_role_change(self):
        s, (t,) = session()
        blades(s, t)
        for role in ("h104", TARIQ):
            s.characters.role = role
            s.abilities.become(role, PISTOL)
            s.traits.reset()
        self.assertEqual(energy(s), 0)
        round_trip(s, 301, direct=[t])
        self.assertEqual(energy(s), 1.5)

    def test_range_split_is_settled_once(self):
        import cn_tarik
        for native in ("early", "late", "missing"):
            with self.subTest(native=native):
                s, (t,) = session()
                s.spaceno, s.training.scene = training.SPACE, "default"
                cn_tarik.gain(s.feats, 300.)
                rpc(s, CMD_START, {KEY_ID: 51, KEY_SKILL: 452})
                rpc(s, CMD_EFFECT, {KEY_ID: 53, KEY_PARENT: 51, KEY_SPELL: 402})
                rpc(s, CMD_EFFECT, {KEY_ID: 57, KEY_PARENT: 53, KEY_SPELL: 395,
                                    106: t.pos, 107: [1., 0., 0.]})
                hit(s, 57, t)
                rpc(s, 11, {KEY_ID: 57, 7: [t.pos[0] + 6., t.pos[1], t.pos[2]]})
                self.assertEqual(energy(s), 0)
                if native == "late":
                    advance(s, .1)
                if native != "missing":
                    rpc(s, CMD_EFFECT, {KEY_ID: 71, KEY_PARENT: 57, KEY_SPELL: 874})
                    hit(s, 71, t)
                advance(s, .2)
                self.assertEqual(energy(s), 1.5)
                self.assertEqual(s.feats.passive["solar_split_hits"], int(native != "early"))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
