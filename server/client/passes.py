"""Three buttons on the page of the battle pass: the pass before, the one of these weeks, the next one (server/battlepass.py, BattlePass.turn). This runs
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
    SCALE, WIDE, GAP, LEFT, DOWN = 0.68, 1.5, 12, 24, 142  # of the buttons; the middle one, for its text; from one to the next; from the edges of the page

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
        for way in (-1, 0, 1):
            node = model.clone()
            size = node.getContentSize()
            wide = size.width * (1 if way else WIDE)
            node.setContentSize(cc.Size(wide, size.height))
            self.addChild(node)
            node.setVisible(True)
            node.setAnchorPoint(cc.Vec2(0.5, 0.5))
            node.setScale(SCALE)
            node.setLocalZOrder(50)
            edges = node.getComponent("__ui_layout")
            if edges:  # it has the rules of the button that it was copied from
                edges.setPositionPercentXEnabled(False)
                edges.setPositionPercentYEnabled(False)
            node.setPosition(cc.Vec2(x + wide * SCALE / 2, whole.height - DOWN - size.height * SCALE / 2))
            if edges:  # it stays at the top left, whatever size the page gets
                edges.setHorizontalEdge(1)
                edges.setVerticalEdge(2)
            x += wide * SCALE + GAP
            ccui.Helper.doLayout(node)
            wrapped = WrapperNode(self, node, CUIWidget)
            wrapped._uiFile = model._uiFile  # its look goes by the name of the file that it is from (ComUIButtonBase)
            found.append(self.CreateCommonWidget(Module.ComUIWidgetEnum.NewButton, wrapped, cb=lambda *more, way=way: say({"turn": way})))
        label(found[0], "<")
        label(found[2], ">")
        self.lightkeeperPasses = found

    def named(number):
        """SEASON 5 - PASS 1: the season, and which of its passes."""
        rows = Module.BattlePassSeasonData.Data
        season = rows[number]["seasonID"]
        return "SEASON " + str(season) + " - PASS " + str(len([key for key, row in rows.items() if row["seasonID"] == season and key <= number]))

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
                self.Timer.CancelTimer("addExpNum")
                self._InitExpAndLevel()  # its XP is there at once. The page would count from that of the pass before, also below 0
                self._UpdateExpAndLevel()
            self.lightkeeperPass = number
            if getattr(self, "lightkeeperPasses", None):
                label(self.lightkeeperPasses[1], named(number))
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
