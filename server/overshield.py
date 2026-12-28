"""The Overshield (temporaryShield): the blue bar over the shield. It catches a hit before everything else, does not grow back, and is gone
after some seconds. The client shows it as soon as temporaryShield is more than 0 (MainBloodNewUI).

What a share of it means is not in the client. OURS: a share of health and shield together, and never more than the shield has."""
import time


class Overshield:
    def __init__(self, session):
        self.session, self.parts = session, []  # [until when, how much], the one that ends first in front

    @property
    def now(self):
        return sum(amount for _, amount in self.parts)

    @property
    def most(self):
        feats = self.session.feats
        return self.session.combat.full.get("shield", 0.0) * (1 + feats.number(1942, "ratio_1") + feats.number(2409, "ratio_1"))

    def share(self, share, seconds):
        """The player gets a share of it for some seconds."""
        self.add(share * sum(self.session.combat.full.values()), seconds)

    def add(self, amount, seconds):
        if amount <= 0 or self.session.combat.dead:
            return
        amount = min(amount, self.most - self.now)
        if amount > 0:
            self.parts = sorted([*self.parts, [time.monotonic() + seconds, amount]])
            self.show()
        self.session.feats.shielded()

    def catch(self, damage):
        """What of a hit gets through."""
        if not self.parts:
            return damage
        while self.parts and damage > 0:
            caught = min(self.parts[0][1], damage)
            damage -= caught
            self.parts[0][1] -= caught
            if self.parts[0][1] <= 0:
                del self.parts[0]
        self.show()
        return damage

    def tick(self, now):
        if self.parts and self.parts[0][0] <= now:
            self.parts = [part for part in self.parts if part[0] > now]
            self.show()

    def clear(self):
        if self.parts:
            self.parts = []
            self.show()

    def show(self):
        self.session.set_props(self.session.avatar_id, {"maxTemporaryShield": self.most, "temporaryShield": self.now})
