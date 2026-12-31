# gamedata.py [PID] [--dump DIR]: makes all the files that the emulator (server/) reads from your own copy of the game: its
# data tables, the level scripts of the places and the names of its calls. Without them Haven has no people, and there
# are no enemies, chests, shops, abilities or other characters. Read-only towards the game: it runs pydump.py, tables.py,
# livetable.py and rpcnames.py for the running drloader (PID is only needed when there are several).
#
# tools/prepare.py, which the launcher runs, does all of this by itself:
#
#   1. Start the emulator and the game, log in, and run this when you stand in Haven. It takes about four minutes.
#   2. The client loads the level scripts (where the enemies stand, what is in a strike, the football), the skills of the enemies,
#      the scripts of the quests and the names of their conversations only when it needs them. With the tables of step 1 the
#      emulator can make it load them all: start both again, the emulator with DRGATE_LEVELS=1, stand in Haven until it says that
#      the client has loaded everything (about three minutes), and run this once more (about eight minutes).
#
# It says at the end what is still missing. The files are the game's own data: they stay in runtime/ and are never
# committed.
import argparse, csv, glob, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)
import exploration_status  # noqa: E402
RUNTIME = os.path.join(HERE, '..', 'runtime')
SERVER = os.path.join(HERE, '..', 'server')
TABLES = {  # what the emulator has them for
    'places, people and chests': 'SpaceData DestinationMapData DungeonData BasePrefab/NpcPrefab Ets2Data/NpcEtsExportData '
                                 'Ets2Data/OfflineTreasureBoxData Ets2Data/OfflineAudioPrefabData Ets2Data/OfflineLandMineData '
                                 'Ets2Data/TroveMapIconData',
    'shops': 'VendorType VendorItem',
    'draws': 'GachaPoolData GachaRewardData GachaSSRWeightData NewbieNormalSSRWeight GachaRandomGridData GachaRandomGridWeight '
             'GachaTreasureCardData ScheduleData',
    'characters and abilities': 'RoleData ReliquaryData SkillLite/SkillInfo SkillLiteParamData SkillLiteTransformData BasePrefab/NPCLogicPrefab',
    'weapons': 'WeaponData WeaponLevelAttr FixPerkData BulletData PerkDropData',
    'enemies': 'BasePrefab/MonsterPrefab BaseModel CombatSceneData MonsterDifficultyConfigData MonsterLevelGrowthData MonsterWeakSpotData '
               'MonsterMultiEntityData GameChallengeInfoData DamageHPShieldData',
    'rewards': 'ItemData ItemTypeData ItemClassData RoleTeamLevelData RewardLevelCfg DestBoxRewardData RewardDetail RewardDrop RewardControlData '
               'RoleProficiencyData ArtifactModuleLaunchData ArtifactAttrPoolLaunchData ArtifactAttrIntervalRandomData ArtifactLevelExpLaunchData '
               'ArtifactAttrLaunchData WeaponModuleData WeaponModuleSkillData WeaponModuleAttrData',
    'guild treasure': 'GuildTreasurePointData',
    'event targets': 'EventActivityData GameEventTargetData GameEventTargetStageData',
    'hero blessing': 'HeroBlessingRewardData HeroBlessingTaskData',
    'weekly gift': 'ShopProductData',
    'mentor': 'MentorTargetData',
    'quests': 'TaskData TaskPassData TargetListenData Ets2Data/PyNeedEtsData HandBookChapterData RoleStoryCtrlData CommunicationData DialogData TrainingLevelData TrainingRewardData',
    'strikes and missions': 'DungeonNumericalData ActivityRuleData ActivityTierData GameplayRewardData GameRewardControlData DungeonMonstersData TimelineMovieData',
    'bounties': 'BountyTypeData BountyTaskData BountyCondStringData BountyWeekRewardData BountySeasonRewardData',
    'the season': 'SeasonData SeasonQuestDataS4 SeasonQuestRewardDataS4 SeasonPhaseDataS4 SeasonLevelDataS4 SeasonFeatureDataS4 SeasonCasualGamepalyData '
                  'SeasonCasualRewardData BattlePassSeasonData BattlePassRewardData BattlePassTaskData',
    'exploration': 'ExplorationEntryData ExplorationEntryTypeData BubbleExplorationData ' + ' '.join(exploration_status.TABLES),
    'the daily commissions': 'BasicDailyTaskData DailyTaskLibData',
    'the Front Lines and public events': 'FlashEventData FlashEventBubbleData PublicEventData',
    'the reputation': 'PrestigeData PrestigeLevelData',
    'the Triumphs': 'AchievementData BadgeTypeData CareerAchiNumReward',
    'Iron Commander': 'DeployActionData',
    'Operation Cordon': 'ScheduleMultipleData RealmStrikePeriodData RealmStrikeLevelData RealmStrikeDiffcultyData RealmStrikePassUnlockData '
                        'RealmStrikeStarRewardData RealmStrikeAffixGroupData PrestigeModifierData',
    'the Realm of the Nine': 'DungeonCrawlData DungeonCrawlGroupConfData DungeonCrawlLevelData DungeonCrawlPerkData DungeonCrawlPerkUpData '
                             'GameplayModifierData AbyssTowerData AbyssChallengeEnvData DCRoleTowerData',
    'fishing': 'ClanFishData ClanFishRodData ClanFishBaitData ClanFishSkillData ClanFishLevelData ClanFishProgressData '
               'UnlockConditionData',
    'Shadowshaper Duels': 'DestinyCardData DestinyCardLevelData DestinyCardNPCDiffData DestinyCardGroupData',
    'the Sparrow and the races': 'VehicleParams DressData SparrowRaceData',
    'upgrades': 'CostData RelicScoreData TalentScoreData TalentUnlockData RolePrimeLevelData RoleFragmentData WeaponStarAcquisitionData '
                'PerkItemData PerkProData ParamReviseData AttributeData ItemComposeData ComposeMaterialData PanelJumpLogic',
    'weapons that get better': 'WeaponStarData WeaponLevelData GunTypeData WeaponModuleRefiningCostData',
    'artifacts': 'ArtifactStarLevelUpData ArtifactS4LevelUpData ArtifactS4AttrLevelUpData ArtifactS4ClassLevelExpData ArtifactGildExpData '
                 'ArtifactS5SuitData ArtifactS4RandomGuaranteeData',
    "Morgran's Prey": 'MutatorDungeonConfData MutatorsData MutatorMonsterScoreData MutatorPlaySkillScoreData MonsterRank',
    'Bulwark Ops': 'TowerDefDungeonConfData TowerDefWaveConfigData TowerDefMonsterWaveData TowerDefMonsterConfigData TowerDefensePerkData '
                   'TowerDefensePerkGroupData TowerExternalData TowerInternalData TowerBulletData TowerShopData TowerAdvancePerkData '
                   'TowerDefUpgradeData TowerDefenseLevelData TowerDefenseCollectionData TowerDefProficiencyRewardData',
    'Mutated Shield': 'MutatedShieldGameplayData MutatedShieldTagData MutatedShieldSkillItemData',
    'Emanare': 'PeakBoardData PeakBoardCoreNodeData PeakBoardAttrNodeData PeakBoardRoleNodeData PeakBoardAssistRoleNodeData '
               'PeakBoardGemNodeData PeakBoardGemEffectData PeakBoardEffectData SeasonUpRoleData',
    'Relic Enchantment': 'ReliquaryEnchantModuleData',
    'Exotic weapons': 'WeaponExoticResonanceData WeaponExoticStarLevelData WeaponExoticFixStarValue WeaponExoticAffixPoolData WeaponCatalystData '
                      'WeaponCatalystNodeData',
    'Snowball': 'SnowBallBoxData',
    'Shifting Gates': 'TroveRankData TroveSeasonLevelData TroveTaskData TroveCardData',
    'rankings and rank titles': 'RankData RankTypeData RankTitleData',
    'the profile': 'EmblemData ImpressionData',
    'the fishing rankings': 'FishRankData',
    'recordings (tools/recording.py)': 'UPropertyPath',
}
LIVE = {'SkillLiteTransformData': 'Data.SkillLite.CustomLE.SkillLiteTransformData',  # only livetable.py finds these
        'MutatorChallengeConfData': 'Data.MutatorChallengeConfData', 'MutatorHardcoreConfData': 'Data.MutatorHardcoreConfData',
        'UPropertyPath': 'Universal.UPublic.UPropertyPath',
        'DialogData': 'Data.DialogFlowData.DialogData'}
SKILLS = 'SunshineData/MonsterSkillData'
QUESTS, FEW = 'Universal.UData.TaskFlowData.*', 50  # a client that has not loaded them all has those of the player: a few
WALKER = 'MS_Walker_Default_13'  # one of the skills of the boss of the first mission. Who made the files before lacks them
SCRIPT = 'RedSea_Human_Battle'  # one of the level scripts; livetable.py finds the others next to it
LATER = 'JSS2', 'FootBall', 'Haven_collection', 'Haven_Fishing', 'race_02', 'M3', 'dc_end4', 'Mutator_JSC_lake', 'Mutator_HardCore_Total', 'Legacy_Sewer_mix', \
    'TowerDefense_solo_map1_1', 'S2_Trove_monster', 'S2_Trove_area_1', 'TrainingGround', 'Bootcamp08'
# of a strike, of Haven, a race, a mission, the Realm of the Nine, Morgran's Prey, Legacy, Bulwark Ops, Shifting Gates, the Training Ground, the lessons. Who made the files before lacks them


def path(*names): return os.path.normpath(os.path.join(RUNTIME, *names))
def table(name): return path('tables', name + '.json')


def tool(what, name, *args):
    print(f'{what} ({name}) ...', flush=True)
    return subprocess.run([sys.executable, '-I', os.path.join(HERE, name), *map(str, args)]).returncode == 0


def find_pid():
    rows = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq drloader.exe', '/FO', 'CSV', '/NH'], capture_output=True, text=True).stdout
    pids = [row[1] for row in csv.reader(rows.splitlines()) if len(row) > 1]
    if len(pids) != 1: sys.exit('Start the game first and stand in Haven.' if not pids else f'Which one? PID: {" ".join(pids)}')
    return pids[0]


def unwritten():
    """The level scripts of the quests (quests.scripts) that are not there yet. Their names are in the scripts of the quests, so they come
    one round after those. A few do not load."""
    sys.path.append(SERVER)
    import gate  # noqa: F401 (first: the modules of the server need each other in this order)
    import quests
    return [name for name in quests.scripts() if not os.path.exists(path('levels', name + '.json'))]


def main():
    global RUNTIME, SERVER
    ap = argparse.ArgumentParser()
    ap.add_argument('pid', nargs='?')
    ap.add_argument('--dump', default=path('..', 'dump'))
    ap.add_argument('--out', help='another folder for the files, instead of runtime/ (tools/prepare.py)')
    ap.add_argument('--server', default=SERVER, help='the server whose tables name the level scripts of the quests')
    args = ap.parse_args()
    by_hand, RUNTIME, SERVER = not args.out, args.out or RUNTIME, args.server
    game, pid = args.dump, args.pid or find_pid()
    names = [name for group in TABLES.values() for name in group.split()]
    os.makedirs(path('tables'), exist_ok=True)
    dump = path('gamedata_dump.json')
    if not tool('The scripts of the game, about two minutes', 'pydump.py', pid, dump):
        sys.exit('The scripts of the game could not be read. Does the player stand in Haven?')
    tool('Its tables', 'tables.py', dump, *(n for n in names if n not in LIVE), '--out', path('tables'))
    tool('The names of its calls', 'rpcnames.py', dump, path('rpc_names.json'))
    tool('The numbers of its instructions, for mods and corrected texts', 'opmap.py', dump, os.path.join(game, 'apk', 'lib', 'x86_64', 'libGame.so'),
         path('opmap.json'))
    os.remove(dump)
    for name, module in LIVE.items(): tool(name, 'livetable.py', pid, module, '--out', table(name))
    tool('The scripts of the quests', 'livetable.py', pid, QUESTS, '--out', path('tables'))
    tool('The skills of the enemies', 'livetable.py', pid, f'Data.{SKILLS.replace("/", ".")}.*', '--out', path('tables', *SKILLS.split('/')))
    tool('The level scripts', 'livetable.py', pid, SCRIPT, '--levels', path('levels'))

    print()
    if not os.path.exists(table('DestinyCardGroupData')):
        print('The decks of the characters (DestinyCardGroupData) come when you have looked at one of them: challenge somebody in Haven to a duel, tap\n'
              'LINEUP, and run this again.')
    if not os.path.exists(table('MutatedShieldSkillItemData')):
        print('The Light Ability Cards (MutatedShieldSkillItemData) come when you have looked at Mutated Shield (Activities > Season): open its page, and\n'
              'run this again.')
    for what, group in TABLES.items():
        missing = [name for name in group.split() if not os.path.exists(table(name))]
        print(f'{what}: ' + (f'still missing: {" ".join(missing)}' if missing else 'complete'))

    levels, skills, quests = (len(glob.glob(path(*p))) for p in (
        ['levels', '*.json'], ['tables', *SKILLS.split('/'), '*.json'], ['tables', 'taskData_*.json']))
    lost = exploration_status.report(RUNTIME)
    if lost:
        print(f'missing or incomplete exploration scripts: {len(lost)}, such as {", ".join(lost[:3])}')
    if later := unwritten():
        print(f'level scripts of the quests still missing: {len(later)}, such as {", ".join(later[:3])}. Another round with DRGATE_LEVELS=1 brings\n'
              'them; the game works without them, too, but some steps of quests go on by themselves.')
    print(f'level scripts: {levels}, skills of the enemies: {skills}, scripts of quests: {quests}')
    if lost or not skills or not os.path.exists(path('tables', *SKILLS.split('/'), WALKER + '.json')) or quests < FEW or not all(os.path.exists(path('levels', name + '.json')) for name in LATER):
        print('Next: close the game and the emulator. Start the emulator with DRGATE_LEVELS=1 ($env:DRGATE_LEVELS = "1") and the\n'
              'game, stand in Haven until the emulator says that the client has loaded everything, and run this again.')
    if by_hand:
        import generation
        generation.refresh(RUNTIME, game)


if __name__ == '__main__': main()
