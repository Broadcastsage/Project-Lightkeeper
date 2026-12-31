"""Buttons on the page of the battle pass: the pass before, which one is open, the next one, that of these weeks (server/battlepass.py, BattlePass.turn). This runs
inside the client; the server sends it as passes.json, which tools/clientmods.py makes from this file. Nothing of the game is changed on the disk."""


def _install():
    import json
    import traceback

    import cc
    import ccui
    import Game.Game as G
    import NewGUI.GUIView.BattlePassUI.BattlePassHomepageUI as Module
    from Core.UI.CUIWidget import CUIWidget
    from Core.UI.CustomLayout.LayoutTools import WrapperNode
    page = Module.BattlePassHomepageUI
    olds = page.__dict__.get("lightkeeper") or {name: getattr(page, name) for name in ("Init", "_InitBackground", "_UpdateBattlePassInfo")}
    SCALE, GAP, LEFT, DOWN = 0.68, 12, 24, 142  # of the buttons; from one to the next; and from the edges of the page
    NOW = "@"  # the pass of these weeks: the server puts it in (battlepass.buttons)

    def say(what):
        """To the server, with a call that it knows (battlepass.cs_Recharge__CheckRechargeValid)."""
        G.Player.server.CallServer("Recharge.CheckRechargeValid", "lightkeeper passes", json.dumps(what), 0)

    def label(button, text):
        for name in ("normalTxt", "disableTxt"):
            widget = getattr(button, name, None)
            if widget:
                widget.setStringEx(text)

    def add(self):
        model, whole, x, found = self.levelAreaWidget["*NodeBtn"], self.getContentSize(), LEFT, []
        for way, wide in ((-1, 0.4), (None, 1.5), (1, 0.4), (0, 1.0)):  # None: what is open, nothing to tap
            node = model.clone()
            size = node.getContentSize()
            self.addChild(node)
            node.setVisible(True)
            node.setContentSize(cc.Size(size.width * wide, size.height))
            node.setAnchorPoint(cc.Vec2(0.5, 0.5))
            node.setScale(SCALE)
            node.setLocalZOrder(50)
            edges = node.getComponent("__ui_layout")
            if edges:  # it has the rules of the button that it was copied from
                edges.setPositionPercentXEnabled(False)
                edges.setPositionPercentYEnabled(False)
            node.setPosition(cc.Vec2(x + size.width * wide * SCALE / 2, whole.height - DOWN - size.height * SCALE / 2))
            x += size.width * wide * SCALE + GAP
            if edges:  # it stays at the top left, whatever size the page gets
                edges.setHorizontalEdge(1)
                edges.setVerticalEdge(2)
            ccui.Helper.doLayout(node)
            wrapped = WrapperNode(self, node, CUIWidget)
            wrapped._uiFile = model._uiFile  # its look goes by the name of the file that it is from (ComUIButtonBase)
            button = self.CreateCommonWidget(Module.ComUIWidgetEnum.NewButton, wrapped, cb=lambda *more, way=way: None if way is None else say({"turn": way}))
            found.append((node, button))
        label(found[0][1], "<")
        label(found[2][1], ">")
        label(found[3][1], "CURRENT PASS")
        self.lightkeeperPasses = found

    def show(self, number):
        """What is open: the season, and which of its passes. The way back is there only when it is another one than that of these weeks."""
        season = Module.BattlePassSeasonData.Data[number]["seasonID"]
        before = [key for key, row in Module.BattlePassSeasonData.Data.items() if row["seasonID"] == season and key <= number]
        label(self.lightkeeperPasses[1][1], "SEASON " + str(season) + " - PASS " + str(len(before)))
        self.lightkeeperPasses[3][0].setVisible(number != NOW)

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
                show(self, number)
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
