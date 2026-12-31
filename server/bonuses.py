"""Rewards that wait behind a button of their own: the bonus of the Download center, and the ranks of the Black Market (docs/bonuses.md).

Both can be had once (RewardControlData: refreshType 0), and Rewards counts that. The client has no answer for them besides the property."""
import characters
import gate
import rewards

DOWNLOAD, TAKEN = "Download_Reward", "downloadMapRewardTaken"
RANK, AFFECTION = "BlackMarketer_likability_{}", "BlackMarketer_affectionData"


class Bonuses:
    """Those of a session's player."""
    def __init__(self, session):
        self.session = session

    def had(self, reward):
        """How often the player has had a reward that one can have only once. None: this copy of the game does not have it."""
        control, _, refresh = rewards.limit(reward) or (None, 0, None)
        if rewards.COUNTS.get(refresh) != "lifeCounts":
            return None
        return self.session.avatar.get("rewardCounts", {}).get("lifeCounts", {}).get(str(control), (0,))[0]

    def affection(self):
        """The rank in the Black Market. Nothing here raises it, so it is that of the live game (tools/character.py), or the first one, as
        the client takes it (BlackMarketerComponent.GetRestockNum). levelReward: the ranks whose reward he has had, there or here."""
        kept = characters.unpack(self.session.avatar.get("kept", {}).get(AFFECTION)) or {}
        data = {"level": 1, "exp": 0, **kept}
        ranks = range(1, data["level"] + 1)
        data["levelReward"] = sorted({*(data.get("levelReward") or ()), *(rank for rank in ranks if self.had(RANK.format(rank)))})
        return data

    def props(self):
        """The properties for the login."""
        data = self.affection()
        return {TAKEN: bool(self.had(DOWNLOAD)), **({AFFECTION: data} if data["levelReward"] or data["level"] > 1 else {})}

    def download(self):
        if self.had(DOWNLOAD) == 0:
            with gate.DB.whole():
                self.session.rewards.give(DOWNLOAD)
                self.session.set_props(self.session.avatar_id, {TAKEN: True})

    def ranks(self, wanted):
        """wanted: the ranks that the player claims, one or all."""
        data = self.affection()
        fine = [rank for rank in range(1, data["level"] + 1) if isinstance(wanted, (list, tuple)) and rank in wanted
                and rank not in data["levelReward"] and self.had(RANK.format(rank)) == 0]
        if fine:
            with gate.DB.whole():
                self.session.rewards.give(*(RANK.format(rank) for rank in fine))
                self.session.set_props(self.session.avatar_id, {AFFECTION: self.affection()})
