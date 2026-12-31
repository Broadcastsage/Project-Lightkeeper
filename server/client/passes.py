"""Three buttons on the page of the battle pass: the pass before, the one of these weeks, the next one (server/battlepass.py, BattlePass.turn). This runs
inside the client; the server sends it as passes.json, which tools/clientmods.py makes from this file. Nothing of the game is changed on the disk."""


def _install():
    import json
    import traceback

    import cc
    import Game.Game as G
    import NewGUI.GUIView.BattlePassUI.BattlePassHomepageUI as Module
    page = Module.BattlePassHomepageUI
    olds = page.__dict__.get("lightkeeper") or {name: getattr(page, name) for name in ("Init", "_InitBackground", "_UpdateBattlePassInfo")}
    SCALE, LEFT, WIDE, DOWN = 0.68, 0.075, 0.12, 0.16  # of the button, and where they are, in parts of the screen

    def say(what):
        """To the server, with a call that it knows (battlepass.cs_Recharge__CheckRechargeValid)."""
        G.Player.server.CallServer("Recharge.CheckRechargeValid", "lightkeeper passes", json.dumps(what), 0)

    def label(button, text):
        for name in ("normalTxt", "disableTxt"):
            widget = getattr(button, name, None)
            if widget:
                widget.setStringEx(text)

    def add(self):
        model = self.levelAreaWidget["*NodeBtn"]
        parent, screen, found = model.getParent(), cc.Director.getInstance().getVisibleSize(), []
        for n, way in enumerate((-1, 0, 1)):
            node = model.clone()
            parent.addChild(node)
            node.setScale(SCALE)
            node.setAnchorPoint(cc.Vec2(0.5, 0.5))
            node.setPosition(parent.convertToNodeSpace(cc.Vec2(screen.width * (LEFT + n * WIDE), screen.height * (1 - DOWN))))
            node.setLocalZOrder(50)
            found.append(self.CreateCommonWidget(Module.ComUIWidgetEnum.NewButton, node, cb=lambda *more, way=way: say({"turn": way})))
        label(found[0], "<")
        label(found[2], ">")
        self.lightkeeperPasses = found

    def Init(self, *more, **others):
        result = olds["Init"](self, *more, **others)
        try:
            add(self)
        except BaseException:  # noqa: BLE001  the page has to open all the same
            say({"error": traceback.format_exc()[-1500:]})
        return result

    def _InitBackground(self):
        for name in ("PanelDecS3", "PanelDecS3B", "PanelDecS4A"):  # the game only puts away those of the pass before when it has none of its own
            self[name].setVisible(False)
        return olds["_InitBackground"](self)

    def _UpdateBattlePassInfo(self, *more, **others):
        try:
            number = G.Player.Seasonpass.seasonID
            if getattr(self, "lightkeeperPass", number) != number:  # another pass while the page is open
                self._InitBackground()
                self.curLevelIndex = self.curLevelProgress = 0
            self.lightkeeperPass = number
            if getattr(self, "lightkeeperPasses", None):
                label(self.lightkeeperPasses[1], "PASS " + str(number))
        except BaseException:  # noqa: BLE001
            say({"error": traceback.format_exc()[-1500:]})
        return olds["_UpdateBattlePassInfo"](self, *more, **others)

    page.lightkeeper = olds
    page.Init, page._InitBackground, page._UpdateBattlePassInfo = Init, _InitBackground, _UpdateBattlePassInfo


def _begin():
    """The client says nothing about an error in what the server sends (PlayerAvatar.DoHotfix), and there may be no player yet who could."""
    try:
        _install()
    except BaseException:  # noqa: BLE001
        import traceback
        f = open("/sdcard/lightkeeper_passes.log", "w")
        f.write(traceback.format_exc())
        f.close()


_begin()
