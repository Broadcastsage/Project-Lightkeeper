"""The better reward that some activities have a few times a week, or a day (docs/strikes.md).

Tables of the client: ActivityTierData (highRewardId of a kind of activity), GameRewardControlData (how often, by reward level, and for how
long), and GameplayRewardData (weekly: the reward, and how much of the number it takes). The rule is GameplayUtil._GetGameplayNormalRewardImp."""
import bounties
import combat
import gate
import rewards

PERIODS = {1: rewards.today, 2: bounties.week}  # UConst.HighRewardType


def control(gameplay):
    """Which number an activity shares with others of its kind."""
    kind = combat.table("ActivityRuleData").get(str(gameplay), {}).get("gameplayType")
    return combat.table("ActivityTierData").get(str(kind), {}).get("highRewardId")


class Highs:
    """That of a session's player. Saved in avatar["highs"]: {control: [how many he has had, in which week or day]}."""
    def __init__(self, session):
        self.session = session

    def left(self, number):
        data = combat.table("GameRewardControlData").get(str(number), {})
        if data.get("period") not in PERIODS:
            return 0
        most = [count for rank, count in sorted((int(k), n) for k, n in data.get("periodCountDict", {}).items()) if rank <= self.session.rewards.rank]
        had, when = self.session.avatar.get("highs", {}).get(str(number), (0, 0))
        return max(0, (most or [0])[-1] - had * (when == PERIODS[data["period"]]()))

    def all(self):
        """Gameplay_highRewardDict: how many there still are."""
        return {int(number): self.left(number) for number in combat.table("GameRewardControlData") if self.left(number)}

    def tell(self):
        self.session.set_props(self.session.avatar_id, {"Gameplay_highRewardDict": self.all()})

    def way(self, gameplay):
        """What an activity gives him now: its row in GameplayRewardData, and whether it is a better one."""
        ways = combat.table("GameplayRewardData").get(str(gameplay), {}).get("Normal", {})
        if "first_replace" in ways and not self.session.avatar.get("finished", {}).get(str(gameplay)):
            return ways["first_replace"], False
        if 0 < ways.get("weekly", {}).get("count", 0) <= self.left(control(gameplay)):
            return ways["weekly"], True
        return ways.get("default", {}), False

    def take(self, gameplay):
        """He has got a better one."""
        number = control(gameplay)
        when = PERIODS[combat.table("GameRewardControlData")[str(number)]["period"]]()
        highs = self.session.avatar.setdefault("highs", {})
        had, before = highs.get(str(number), (0, 0))
        highs[str(number)] = [had * (before == when) + combat.table("GameplayRewardData")[str(gameplay)]["Normal"]["weekly"]["count"], when]
        gate.DB.save()
        self.tell()
        self.session.log(f"better reward of {gameplay}: {self.left(number)} left")
