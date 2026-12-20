-- 8-Player Rounds: Pass the Bomb, Pie Fight, Point Stealer and Eliminator with 5 to 8 players.
-- Buzz Mod Manager installs this as Global/SCRIPTS/buzzeightplayer.clu (Lua source; the game's
-- IncludeScript compiles source as well as bytecode). Needs RoundFix on: RoundFix makes a pack
-- play its own round list, which is how these rounds reach a 5-8 player game.
--
-- The game's own 5-8 player plans (gameplans.clu, gamesetup.clu) never use these four rounds. Their
-- scripts are partly ready for 8 players (8-player question screens, 8-player Eliminator cameras);
-- what is missing is fixed here, only while AmDoing8PlayerGame() is true:
--
-- 1. Question screen. QuestionTabSupport has 4-player and 8-player layouts. The rounds the game
--    plays with 8 players pick the _8UP one themselves; Point Stealer always asks for _4UP. While the
--    8-player screens are in use (more than 4 players, see eightScreens) SetInFullMode_4UP /
--    SetInClockMode_4UP use the _8UP layouts; a 5-8 game with 2-4 players keeps the _4UP ones.
--    (Hook: after questiontabsupport.clu, which builds QuestionTabSupport.)
-- 2. Point Stealer: the stealer picks a victim with the colour button of the victim's floor light
--    (AllowActiveContestantToSelectAnotherContestant), and there are only 4 colours (seats 1-3
--    blue, orange, green; every other seat yellow). With 5-8 players the choice works as in Buzz!
--    The Ultimate Music Quiz: the riser lights come on one at a time and the stealer buzzes. Also
--    the steal's points (300 at most, nobody below 0), the score-panel sequence and re-sort
--    (UI_AvatarInterface.DoStealingSequence: in an 8-player game its animation name has no base,
--    which ended the game), the riser colours (white; stealer green; victim's flash red; white lamps
--    toned down) and the 8-player stealing camera.
--    (Hooks: PointStealer.RunPointStealingJudgement / DoPointStealingInterface / MapSeatToFloorColour /
--    flashSpecificRiserFloor, UI_AvatarInterface.DoStealingSequence,
--    Mix_Studio_Lighting.AnimateContestantLights, eightPlayerCameras.AnimatePointStealerStealingingCameras.)
-- 3. Pass the Bomb: the bomb camera (CAMERA_PASSTHEBOMB) flies along animations made for seats
--    1-4 of the 4-player stage (ANIMATION_CAMERA_PASSTHEBOMB_P01..P04). With 8 players the camera
--    shows the seat holding the bomb with the game's own 8-player seat shot
--    (CAMERA_CONTESTANTS_COMMENTARY on that seat's riser, as CutToCommentReactionCamera does).
--    (Hooks: Studio.SetCamera and ModelAnimation.StartAnimation, for CAMERA_PASSTHEBOMB only.)
-- 4. Pie Fight: the host throws from DUMMY_PIE_FIGHT_01..04, one spot per 4-player seat. A victim
--    in seat 5-8 is thrown at from the spot of seat 1-4 on the same side ((seat - 1) % 4 + 1).
--    The pie itself lands on the victim, whatever the seat (it follows the contestant's model).
--    The throw shots (CAMERA_PIE_THROW_n) follow the pie towards the 4-player seat, so with 5-8
--    players the throw shows the victim instead.
--    (Hooks: Model.SetPosition for DUMMY_PIE_FIGHT_0n, Studio.SetCamera for CAMERA_PIE_THROW_n.)
-- 5. Eliminator: the host's spot, the goo reveal and the fall cameras (see installEliminator).
-- 6. Quiz Pack Game menu: each pack starts its 4-player game at once ({'GAMEPLAN_PACK_4P',
--    GetPackInfo4PlayerGameName(id), false} to Menu.Callbacks.SetGameLaunch), so a pack's 5-8
--    player game can't be started. The Classic game instead asks "2 to 4 players" / "5 to 8
--    players" (Menu.Home.SetGameLaunchParams + the Menu.Home.BuildMenu sub-menu, which greys out
--    5 to 8 with only one set of buzzers). Pack entries get that same sub-menu, with the pack's
--    p<N>PackGame8p game (every pack registers p<N>PackGame1p/4p/8p) and GAMEPLAN_PACK_8P;
--    RoundFix then plays the pack's own 5-8 player round list.
--    (Hook: Menu.Home.GetPackList, after NAVISLIDERMENU/MENUS/menubranch_home.clu.)
-- 7. Pie Fight points by finishing place, Over the Edge's tables by number of players (M.piePoints),
--    in every game with 2 or more players (M.pieAllPlayerCounts).
--    (Hooks: AllocatePies, DoPieFightInterface, TidyUpAtEndOfPieFight; after piefightround.clu.)
-- 8. Pass the Bomb: M.bombs bombs (3 since 0.15, as the game; was 5). (After passthebombround.clu.)
--
-- A Lua error ends the game, so every global is type-checked; when something is missing the
-- game is left unchanged. Nothing changes in 1-4 player games, except the Pie Fight points (7).
if type(BuzzEightPlayer) == 'table' then return end
local M = {}
BuzzEightPlayer = M

local function eight()
    if type(AmDoing8PlayerGame) ~= 'function' then return false end
    local on = AmDoing8PlayerGame()
    return on == true or on == 1
end
M.eight = eight
-- The 8-player screens (Use8PlayerSuite, the _8UP question tab) are in use only with more than 4
-- players: the game picks the screen suite by GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers
-- (QuizSupportCode, QuizSupportCode_RoundChoice), even in a 5-8 player game. A 5-8 game started
-- with 2-4 players uses the 4-player screens; the stage stays the 8-player one, so cameras, risers
-- and seats still go by eight().
local function eightScreens()
    if not eight() or type(GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers) ~= 'function' then return false end
    return (tonumber(GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers()) or 0) > 4
end
M.eightScreens = eightScreens

-- 1. Question screen layouts.
local function installQuestionTabs()
    local tabs = QuestionTabSupport
    if type(tabs) ~= 'table' or tabs.buzzEightPlayerHooked then return end
    for _, pair in ipairs({{'SetInFullMode_4UP', 'SetInFullMode_8UP'}, {'SetInClockMode_4UP', 'SetInClockMode_8UP'}}) do
        local four, wide = tabs[pair[1]], tabs[pair[2]]
        if type(four) == 'function' and type(wide) == 'function' then
            tabs[pair[1]] = function(...)
                if eightScreens() then return wide(...) end
                return four(...)
            end
        end
    end
    tabs.buzzEightPlayerHooked = true
end

-- Waits up to `seconds` for the active contestant's buzz (as PieFightWaitSecondsOrJudgementEnd).
local function buzzedWithin(seconds)
    if type(Wait) == 'table' and type(Wait.SecondsOrJudgementEnd) == 'function' then
        return Wait.SecondsOrJudgementEnd(seconds) == true
    end
    return false
end

-- 2. Point Stealer, as Buzz! The Ultimate Music Quiz plays it with 8 players
--    (its PointStealer.RunPointStealingJudgement): the other players' riser lights come on one
--    at a time, in seat order, and the stealer buzzes (red button) while the victim's light is on.
--    Music Quiz lets the stealer buzz with an engine judgement Quiz World lacks
--    (AllowPickingContestantToBuzz); here the stealer stays the active contestant and buzzes with
--    AllowActiveContestantToBuzz, as in Pie Fight. 1 s per light, hurry line after 15 s (both
--    Music Quiz's values); after 30 s the lit player is taken.
M.stealStep = 1.0
M.stealHurry = 15
M.stealLimit = 30
local function canPickVictim()
    return type(GetContestantsIndexFromSeatIndex) == 'function' and type(GetContestantSeatIndex) == 'function'
       and type(GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers) == 'function'
       and type(AllowActiveContestantToBuzz) == 'function' and type(SetActiveContestantIndex) == 'function'
       and type(PointStealer) == 'table' and type(PointStealer.turnOnSpecificRiserFloor) == 'function'
       and type(PointStealer.turnOffSpecificRiserFloor) == 'function'
       and type(Wait) == 'table' and type(Wait.SecondsOrJudgementEnd) == 'function'
end
-- A player with no points can't be stolen from: their light is skipped.
local function points(c)
    if type(GetContestantTotalPointsForGame) ~= 'function' then return 1 end
    return tonumber(GetContestantTotalPointsForGame(c)) or 0
end
local function victims(stealer)
    local list = {}
    for c = 1, GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers() do
        local left = type(HasContestantLeftGame) == 'function' and HasContestantLeftGame(c)
        if c ~= stealer and not left and points(c) > 0 then
            table.insert(list, {contestant = c, seat = GetContestantSeatIndex(c)})
        end
    end
    table.sort(list, function(a, b) return a.seat < b.seat end)
    return list
end
local function pickVictim(stealerSeat, speech)
    local sounds = type(BuzzerSounds) == 'table' and BuzzerSounds or {}
    if type(CheckIfForcedRoundEnd) == 'function' and CheckIfForcedRoundEnd() then return end
    local stealer = GetContestantsIndexFromSeatIndex(stealerSeat)
    local list = victims(stealer)
    if table.getn(list) == 0 then return end
    for _, v in ipairs(list) do PointStealer.turnOffSpecificRiserFloor(v.contestant) end
    if type(sounds.SetToBuzzerButtonOnly) == 'function' then sounds.SetToBuzzerButtonOnly() end
    AllowActiveContestantToBuzz(0)
    local at, waited, hurry, chosen = 1, 0, nil, nil
    while not chosen do
        local target = list[at].contestant
        PointStealer.turnOnSpecificRiserFloor(target)
        local buzzed = buzzedWithin(M.stealStep)
        waited = waited + M.stealStep
        if buzzed or waited >= M.stealLimit then
            chosen = target -- its light stays on; the round flashes it, then turns it off
        else
            PointStealer.turnOffSpecificRiserFloor(target)
            if not hurry and waited >= M.stealHurry and type(OpenFixedSpeech) == 'function' then
                hurry = OpenFixedSpeech('802350001', stealer)
                if hurry and type(StartSpeechWhenLoaded) == 'function' then StartSpeechWhenLoaded(hurry) end
            end
            at = at % table.getn(list) + 1
        end
    end
    if hurry and type(StopSpeech) == 'function' then StopSpeech(hurry) end
    SetActiveContestantIndex(chosen)
    M.stealPoints(stealer, chosen)
    if type(sounds.SetToNoButtons) == 'function' then sounds.SetToNoButtons() end
    if speech ~= nil and type(StopSpeech) == 'function' then StopSpeech(speech) end
end
M.pickVictim = pickVictim
M.victims = victims

-- With nobody to steal from (every other player on 0 points) the steal is left out: the round's
-- drum roll stops, as when the game's own choice ends without a victim.
local function installStealInterface()
    local stealer = PointStealer
    if type(stealer) ~= 'table' or type(stealer.DoPointStealingInterface) ~= 'function'
       or stealer.DoPointStealingInterface == M.stealInterface then return end
    local interface = stealer.DoPointStealingInterface
    M.stealInterface = function(speech, drumRoll, ...)
        if eight() and canPickVictim() and type(GetActiveContestantIndex) == 'function'
           and table.getn(victims(GetActiveContestantIndex())) == 0 then
            if speech ~= nil and type(StopSpeech) == 'function' then StopSpeech(speech) end
            if drumRoll and type(Audio) == 'table' and type(Audio.StopStream) == 'function' then
                Audio.StopStream(drumRoll)
                if type(AudioScript) == 'table' and type(AudioScript.PlayPreloaded) == 'function' then
                    AudioScript.PlayPreloaded('OTE_DrumRoll_Stop', 'SFXMonoDrumRollStop')
                end
            end
            M.stealLock = false
            return
        end
        if not eight() then return interface(speech, drumRoll, ...) end
        M.installStealLights() -- defined below; Mix_Studio_Lighting may load after this script
        M.stealing = true
        M.seatColour = {}
        local thief = type(GetActiveContestantIndex) == 'function' and GetActiveContestantIndex()
        local thiefSeat = thief and type(GetContestantSeatIndex) == 'function' and tonumber(GetContestantSeatIndex(thief))
        if thiefSeat then
            M.seatColour[thiefSeat] = 'GREEN' -- the stealer stands on green for the whole steal
            PointStealer.turnOnSpecificRiserFloor(thief)
        end
        M.withStealComment(interface, speech, drumRoll, ...)
        if thiefSeat and type(PointStealer) == 'table' and type(PointStealer.turnOffSpecificRiserFloor) == 'function' then
            PointStealer.turnOffSpecificRiserFloor(thief)
        end
        M.showSteal(false)
        M.stealing = false
        M.seatColour = {}
        M.stealLock = false
    end
    stealer.DoPointStealingInterface = M.stealInterface
end

-- Buzz's line after the steal. The round suggests lines (PointStealerCommentary.SuggestPostStealCommentary
-- -> SuggestComment(speech id, player) for every check that fits, e.g. 802400700 "stolen from")
-- and plays one with PlayCommentContextSpecifiedFreeContext('COMMENT_CONTEXT_FREE2'), which returns
-- false when the engine plays none. With 5-8 players it played none (in the engine a global switch
-- makes it refuse; what sets it after the mod's buzz choice wasn't found). So while the steal runs
-- the suggestions are noted, and if the game plays no line, the last one suggested (the checks go
-- from general to specific) is played the way the round plays its hurry line: OpenFixedSpeech(id,
-- player) + StartSpeechWhenLoaded. When the game does play one, nothing is added.
function M.withStealComment(fn, ...)
    local suggest, play = SuggestComment, PlayCommentContextSpecifiedFreeContext
    if type(suggest) ~= 'function' or type(play) ~= 'function' or type(OpenFixedSpeech) ~= 'function'
       or type(StartSpeechWhenLoaded) ~= 'function' then return fn(...) end
    local suggested = {}
    local mySuggest = function(id, c, ...)
        table.insert(suggested, {id = id, c = c})
        return suggest(id, c, ...)
    end
    local myPlay = function(context, ...)
        local played = play(context, ...)
        if not played and context == 'COMMENT_CONTEXT_FREE2' and table.getn(suggested) > 0 then
            local line = suggested[table.getn(suggested)]
            local who = line.c
            if who == nil and M.steal then who = M.steal.stealer end
            local speech = OpenFixedSpeech(tostring(line.id), who)
            if speech then StartSpeechWhenLoaded(speech); M.commentSpeech = speech end
        end
        return played
    end
    SuggestComment, PlayCommentContextSpecifiedFreeContext = mySuggest, myPlay
    fn(...)
    if SuggestComment == mySuggest then SuggestComment = suggest end
    if PlayCommentContextSpecifiedFreeContext == myPlay then PlayCommentContextSpecifiedFreeContext = play end
end

-- The riser lights: the game gives seats 1-3 blue, orange and green and every other seat yellow
-- (PointStealer.MapSeatToFloorColour, one colour per buzzer button). The 5-8 player choice is made
-- with the red button, so every light is white (SHADER_ANIM_POINTSTEALER_..._WHITE, in the stage),
-- except: the stealer's pad is green for the whole steal (as Music Quiz does), and the victim's
-- pad flashes red when picked (PointStealer.flashSpecificRiserFloor). M.seatColour: seat -> colour.
M.seatColour = {}
local function installFloorColour()
    local stealer = PointStealer
    if type(stealer) ~= 'table' then return end
    if type(stealer.MapSeatToFloorColour) == 'function' and stealer.MapSeatToFloorColour ~= M.floorColour then
        local colour = stealer.MapSeatToFloorColour
        M.floorColour = function(seat, ...)
            if eight() then return M.seatColour[tonumber(seat) or seat] or 'WHITE' end
            return colour(seat, ...)
        end
        stealer.MapSeatToFloorColour = M.floorColour
    end
    if type(stealer.flashSpecificRiserFloor) == 'function' and stealer.flashSpecificRiserFloor ~= M.flashFloor then
        local flash = stealer.flashSpecificRiserFloor
        M.flashFloor = function(c, ...)
            if eight() and M.stealing and type(GetContestantSeatIndex) == 'function' then
                local seat = tonumber(GetContestantSeatIndex(c))
                if seat then M.seatColour[seat] = 'RED' end -- also its turn-off afterwards (RED_TO_BLACK)
            end
            return flash(c, ...)
        end
        stealer.flashSpecificRiserFloor = M.flashFloor
    end
end

-- Before the choice the round lights every other player's pad in seat order
-- (PointStealer.DoPointStealingInterfaceFlashFloorLightInSeatOrder). With 5-8 players only the
-- players who can be stolen from are lit (the same list the selector circles through): players
-- on 0 points or who left stay dark.
function M.installSeatOrderFlash()
    local stealer = PointStealer
    if type(stealer) ~= 'table' or type(stealer.DoPointStealingInterfaceFlashFloorLightInSeatOrder) ~= 'function'
       or stealer.DoPointStealingInterfaceFlashFloorLightInSeatOrder == M.seatOrderFlash then return end
    local flashAll = stealer.DoPointStealingInterfaceFlashFloorLightInSeatOrder
    M.seatOrderFlash = function(thief, ...)
        if not (eight() and canPickVictim()) then return flashAll(thief, ...) end
        for _, v in ipairs(victims(thief)) do
            PointStealer.turnOnSpecificRiserFloor(v.contestant)
            if type(WaitSeconds) == 'function' then WaitSeconds(0.1) end
        end
    end
    stealer.DoPointStealingInterfaceFlashFloorLightInSeatOrder = M.seatOrderFlash
end

-- The white lamps. Each riser has 4 lamps (MODEL_SET_STAGERISER_LIGHT_1..4_PL<seat>), which
-- Mix_Studio_Lighting.AnimateContestantLights turns on with ANIMATION_SET_STAGERISER_WHITE_ON_1..4.
-- The pad's own white (the shader) has no dimmer in the game, so the white is toned down by
-- lighting M.whiteLamps of the 4 lamps, only for white, only during an 8-player steal.
M.whiteLamps = 3
function M.installStealLights()
    local lighting = Mix_Studio_Lighting
    if type(lighting) ~= 'table' or type(lighting.AnimateContestantLights) ~= 'function'
       or lighting.AnimateContestantLights == M.contestantLights then return end
    local animate = lighting.AnimateContestantLights
    M.contestantLights = function(seat, animation, loop, ...)
        local anim = ModelAnimation
        if M.stealing and eight() and (animation == 'ANIMATION_SET_STAGERISER_WHITE_ON'
               or animation == 'ANIMATION_SET_STAGERISER_WHITE_OFF')
           and type(anim) == 'table' and type(anim.StopAllAnimationsOnModel) == 'function'
           and type(anim.StartAnimation) == 'function' then
            for lamp = 1, M.whiteLamps do
                local model = 'MODEL_SET_STAGERISER_LIGHT_' .. lamp .. '_PL' .. seat
                anim.StopAllAnimationsOnModel(model)
                anim.StartAnimation(model, animation .. '_' .. lamp, loop or false)
            end
            return
        end
        return animate(seat, animation, loop, ...)
    end
    lighting.AnimateContestantLights = M.contestantLights
end

-- The steal's score-panel sequence (UI_AvatarInterface.DoStealingSequence, as in the 2-4 player
-- game): the victim's panel bounces and shows the new total, the victim's score tab
-- (_UI_ModelRef_ScorePanel) shows "-300", spins to "+300" and slides to the stealer's row
-- (_UI_ScorePanel_Base .. '_UP_' / '_DOWN_' .. rows), then the stealer's panel bounces and shows
-- the new total. Afterwards the round calls UI_AvatarInterface.UpdateRankings, which slides every
-- panel to its new row by points (8-player moves ANIMATION_GUI_AVATARINFO_UP_8_n / _DOWN_8_n, in the
-- game), highest on top.
-- In an 8-player game _UI_ScorePanel_Base isn't set (Use8PlayerSuite leaves it out: the name
-- couldn't be made and the game ended), and the tab's slides exist for the 4-player rows only
-- (ANIMATION_GUI_SCORE_PANEL_UP_1..3 / _DOWN_1..3; Music Quiz added _8P_ ones Quiz World lacks). So
-- with 5-8 players the base is set while the sequence runs and the slide is replaced by moving the
-- tab to the stealer's row (DUMMYNODE_GUI_SCORE_PANEL_8_0n, _UI_PositionalDummy_ScorePanelTab);
-- after the sequence the victim's tab goes back to its own row.
M.slidePattern = '^ANIMATION_GUI_SCORE_PANEL_[UPDOWN]+_%d+$'
local function panelRows()
    local ui, rows = UI_AvatarInterface, {}
    if type(ui) ~= 'table' or type(ui.GetTableInCurrentRankOrder) ~= 'function' then return rows end
    for row, entry in ipairs(ui.GetTableInCurrentRankOrder() or {}) do
        if type(entry) == 'table' and entry.contestantIndex ~= nil then rows[entry.contestantIndex] = row end
    end
    return rows
end
local function placeTab(c, row)
    local real, dummies = AvatarInteraction, _UI_PositionalDummy_ScorePanelTab
    if not row or type(dummies) ~= 'table' or dummies[row] == nil or _UI_ModelRef_ScorePanel == nil
       or real == nil or type(real.SetPosition) == 'string' or type(real.SetPosition) == 'number'
       or real.SetPosition == nil then return end
    real.SetPosition(c, _UI_ModelRef_ScorePanel, dummies[row])
end
local function withTabMove(thief, victim, fn, ...)
    local base = _UI_ScorePanel_Base
    if base == nil then _UI_ScorePanel_Base = 'ANIMATION_GUI_SCORE_PANEL' end
    local rows = panelRows()
    local real = AvatarInteraction
    local doAnimation = real ~= nil and real.DoAnimation
    if not doAnimation or type(doAnimation) == 'string' or type(doAnimation) == 'number' or type(doAnimation) == 'table' then
        fn(...)
    else
        local filtered = function(who, model, animation, ...)
            if type(animation) == 'string' and string.find(animation, M.slidePattern) then
                return placeTab(who, rows[thief])
            end
            return doAnimation(who, model, animation, ...)
        end
        if type(real) == 'table' then
            real.DoAnimation = filtered
            fn(...)
            if real.DoAnimation == filtered then real.DoAnimation = doAnimation end
        elseif type(setmetatable) == 'function' then -- an engine object: a stand-in while it runs
            AvatarInteraction = setmetatable({DoAnimation = filtered}, {__index = real})
            fn(...)
            AvatarInteraction = real
        else
            fn(...)
        end
    end
    placeTab(victim, rows[victim])
    if base == nil then _UI_ScorePanel_Base = nil end
end
M.withTabMove = withTabMove

-- The 5-8 player steal sequence: two tabs, one beside each of the two players, both on screen
-- together: "Lose 300" beside the victim, "Win 300" beside the stealer (the game's texts
-- AvatarLosePoints / AvatarWinPoints, in the game's language). The tabs then leave as in every
-- other round (UI_AvatarInterface's scoring sequence): each flips into its player's box
-- (_UI_ScorePanel_Off), its texts go 0.15 s later, and 0.2 s after that the box bounces with the
-- new total (_UI_ScorePanel_ShaderOff on the tab); the stealer's row follows the victim's by 0.2 s.
-- All before the panels slide to their new places.
-- Returns false (nothing done) if something it needs is missing; then withTabMove runs instead.
M.tabFlipSeconds = 0.33 -- if the game can't tell the flip's length
local function field(o, k)
    if o == nil then return nil end
    local ok, v = pcall(function() return o[k] end)
    if ok then return v end
end
local function fn(o, k)
    local f = field(o, k)
    if type(f) == 'function' or (f ~= nil and type(f) ~= 'string' and type(f) ~= 'number' and type(f) ~= 'boolean') then return f end
end
function M.twoTabSequence(thief, victim)
    local av, ui, text = AvatarInteraction, UI_AvatarInterface, Text
    local need = {'DoAnimation', 'Update_AvatarFaceText', 'SetTextTransitionColourMorph', 'Show_AvatarBody',
                  'Show_AvatarFace', 'Hide_AvatarFace', 'Hide_AvatarBody', 'SetPosition'}
    for _, k in ipairs(need) do if not fn(av, k) then return false end end
    if not fn(text, 'GetTextFromNamedString') or type(WaitSeconds) ~= 'function'
       or type(GetContestantTotalPointsForGame_AsAString) ~= 'function' or _UI_ModelRef_ScorePanel == nil
       or _UI_ModelRef_AvatarInfo == nil or type(_UI_PositionalDummy_ScorePanelTab) ~= 'table' then return false end
    local rows = panelRows()
    if not rows[thief] or not rows[victim] then return false end
    local amount = M.steal and M.steal.take or M.stealAmount
    local function call(o, k, ...) local f = fn(o, k); if f then return f(...) end end
    local function score(c, colour)
        av.DoAnimation(c, _UI_ModelRef_AvatarInfo, _UI_AvatarInfo_Bounce)
        av.Update_AvatarFaceText(c, _UI_Panel2D_CurrentScore, GetContestantTotalPointsForGame_AsAString(c))
        av.SetTextTransitionColourMorph(c, _UI_Panel2D_CurrentScore, colour, 'White', 1.0)
    end
    local function tab(c, named)
        placeTab(c, rows[c])
        av.Show_AvatarBody(c, _UI_ModelRef_ScorePanel, _UI_ScorePanel_Model)
        av.DoAnimation(c, _UI_ModelRef_ScorePanel, _UI_ScorePanel_On)
        av.Show_AvatarFace(c, _UI_Panel2D_PosOrNeg)
        av.Show_AvatarFace(c, _UI_Panel2D_PointDiff)
        av.Update_AvatarFaceText(c, _UI_Panel2D_PosOrNeg, text.GetTextFromNamedString(named))
        av.Update_AvatarFaceText(c, _UI_Panel2D_PointDiff, tostring(amount))
    end
    local function absorb(c) -- the tab flips into the player's box
        if _UI_ScorePanel_Off ~= nil then av.DoAnimation(c, _UI_ModelRef_ScorePanel, _UI_ScorePanel_Off) end
    end
    local function clear(c)
        av.Hide_AvatarFace(c, _UI_Panel2D_PosOrNeg)
        av.Hide_AvatarFace(c, _UI_Panel2D_PointDiff)
    end
    local function settle(c, colour)
        score(c, colour)
        if _UI_ScorePanel_ShaderOff ~= nil then call(av, 'DoShaderAnimation', c, _UI_ModelRef_ScorePanel, _UI_ScorePanel_ShaderOff) end
    end
    call(ui, 'HideTicksAndCrosses')
    -- "Lose 300" beside the victim
    if type(ActivateContestantAnsweredIncorrectlyBehaviour) == 'function' then ActivateContestantAnsweredIncorrectlyBehaviour(victim) end
    tab(victim, 'AvatarLosePoints')
    call(UI_QuestionScreen, 'PlayAudio_PointsLost')
    WaitSeconds(1.25)
    -- "Win 300" beside the stealer
    call(UI_QuestionScreen, 'PlayAudio_AvatarSpin')
    tab(thief, 'AvatarWinPoints')
    WaitSeconds(0.5)
    if type(ActivateContestantPointsGainedBehaviour) == 'function' then ActivateContestantPointsGainedBehaviour(thief) end
    WaitSeconds(1.25)
    -- both tabs absorbed into the boxes, the game's way and timing; each tab is hidden the moment
    -- its flip ends (Animation.GetDuration of _UI_ScorePanel_Off), so it isn't left beside the box
    -- while the panels slide to their new places
    local flip = tonumber(_UI_ScorePanel_Off ~= nil and call(Animation, 'GetDuration', _UI_ScorePanel_Off))
    if not flip or flip <= 0 then flip = M.tabFlipSeconds end
    local function hide(c) av.Hide_AvatarBody(c, _UI_ModelRef_ScorePanel, _UI_ScorePanel_Model) end
    local steps = {
        {0, function() absorb(victim) end},
        {0.15, function() clear(victim) end},
        {0.2, function() absorb(thief) end},
        {0.35, function() settle(victim, 'Red'); clear(thief) end},
        {0.55, function() call(UI_QuestionScreen, 'PlayAudio_PointsGained'); settle(thief, 'Green') end},
        {flip, function() hide(victim) end},
        {0.2 + flip, function() hide(thief) end},
    }
    table.sort(steps, function(a, b) return a[1] < b[1] end) -- stable enough: equal times keep no order
    local now = 0
    for _, step in ipairs(steps) do
        if step[1] > now then WaitSeconds(step[1] - now); now = step[1] end
        step[2]()
    end
    if now < 1.55 then WaitSeconds(1.55 - now) end
    return true
end

local function installStealSequence()
    local ui = UI_AvatarInterface
    if type(ui) ~= 'table' or type(ui.DoStealingSequence) ~= 'function' or ui.DoStealingSequence == M.stealSequence then return end
    local sequence = ui.DoStealingSequence
    M.stealSequence = function(thief, victim, ...)
        if not eightScreens() then return sequence(thief, victim, ...) end
        if M.twoTabSequence(thief, victim) then return end
        withTabMove(thief, victim, sequence, thief, victim, ...)
    end
    ui.DoStealingSequence = M.stealSequence
end

-- The stealing camera: the 8-player one is an empty stub in Quiz World ("Eight Player -
-- PointStealer Not In SP"). With 5-8 players the steal is filmed like the round's questions: the
-- next of its 8-player question shots (CameraAngles.AnimateNonAssetCamerasForRoundThatHasAssets,
-- CAMERA_QUESTION_NONASSET_ASSETPOSITION_01..03_8P), which show all 8 players on their risers.
-- From the stealing camera to the end of the steal only these shots are allowed: other cuts
-- (commentary reactions and the like) are left out, so the steal stays on all 8 players.
M.stealShotPattern = '^CAMERA_QUESTION_NONASSET_ASSETPOSITION_0%d_PARENT_8P$'
function M.stealCamera()
    M.stealLock = eight()
    local angles, cams = CameraAngles, eightPlayerCameras
    if type(angles) == 'table' and type(angles.AnimateNonAssetCamerasForRoundThatHasAssets) == 'function' then
        return angles.AnimateNonAssetCamerasForRoundThatHasAssets()
    end
    if type(cams) == 'table' and type(cams.AnimateNonAssetCamerasForAssetRound) == 'function' then
        return cams.AnimateNonAssetCamerasForAssetRound(1)
    end
end

-- The points. The game's choice is an engine judgement (AllowActiveContestantToSelectAnotherContestant
-- = 'SingleContestantSelectingAContestant'); when it ends, the engine's Point Stealer scoring takes
-- the points from the victim and gives them to the stealer. The buzz used here picks no victim for
-- the engine, so the script does the same with SetContestantIterationScore.
-- What that function does (read in the game's EBOOT, contestant method at 0x420f8): it ADDS the
-- value to the player's total at once (field 0xd4; the total, GetContestantTotalPointsForGame and
-- _AsAString, is 0xd4 + 0xd8), never below 0 (a loss is cut to what the player has), and stores the
-- value as the question's score (GetContestantIterationScore, only if that question has a record).
-- So it is called exactly once per player: the victim -300, the stealer +300. 0.5-0.10 assumed it
-- set a value kept until CloseIteration: they read back, set again and adjusted the shown totals,
-- which added the steal more than once and sorted the panels by wrong totals.
-- A victim with less than 300 loses what they have (the engine does that too) and the stealer
-- gains the same; players on 0 points can't be picked.
M.stealAmount = 300
local function num(v) return tonumber(v) or 0 end
function M.stealPoints(stealer, victim)
    local total, set = GetContestantTotalPointsForGame, SetContestantIterationScore
    if type(total) ~= 'function' or type(set) ~= 'function' then return end
    M.showSteal(false)
    local take = M.stealAmount
    local has = num(total(victim))
    if has < take then take = has end
    if take < 0 then take = 0 end
    if take > 0 then
        set(victim, -take)
        set(stealer, take)
        if type(CalculatePositions) == 'function' then CalculatePositions() end
    end
    M.steal = {stealer = stealer, victim = victim, take = take}
    M.showSteal(true)
end

-- The steal's question scores, for the game's own steal sequence (the fallback below reads them
-- for its "-300" / "+300"): GetContestantIterationScore gives 0 when the question has no score
-- record, so while the steal runs it gives -300 / +300 for the two players. Totals are not touched:
-- the engine's are already right.
function M.showSteal(on)
    if not on then
        if M.realQuestion and GetContestantIterationScore == M.fakeQuestion then GetContestantIterationScore = M.realQuestion end
        M.realQuestion, M.steal = nil, nil
        return
    end
    local s = M.steal
    if M.realQuestion or not s or type(GetContestantIterationScore) ~= 'function' then return end
    local real = GetContestantIterationScore
    M.realQuestion = real
    M.fakeQuestion = function(c, ...)
        if c == s.stealer then return s.take end
        if c == s.victim then return -s.take end
        return real(c, ...)
    end
    GetContestantIterationScore = M.fakeQuestion
end

local function installStealCamera()
    local cams = eightPlayerCameras
    if type(cams) ~= 'table' or cams.buzzEightPlayerStealHooked then return end
    cams.AnimatePointStealerStealingingCameras = function() return M.stealCamera() end
    cams.buzzEightPlayerStealHooked = true
end

local function installPointStealer()
    installStealSequence()
    installStealCamera()
    installStealInterface()
    installFloorColour()
    M.installSeatOrderFlash()
    local stealer = PointStealer
    if type(stealer) ~= 'table' or stealer.buzzEightPlayerHooked then return end
    local judge = stealer.RunPointStealingJudgement
    if type(judge) ~= 'function' then return end
    stealer.RunPointStealingJudgement = function(stealerSeat, speech, ...)
        if eight() then installStealSequence() end -- UI_AvatarInterface may load after this script
        if eight() and canPickVictim() then return pickVictim(stealerSeat, speech) end
        return judge(stealerSeat, speech, ...)
    end
    stealer.buzzEightPlayerHooked = true
end

-- 5. Eliminator.
--    The host stands at DUM_SET_HOST_POS_OTE, next to the 4-player stage's last seat, among the
--    8-player risers; with 5-8 players he takes his usual spot (Host.RoundDummyNodes 'Default').
--    The goo reveal (eightPlayerCameras.OverTheEdgeAnimateIntroCamera) uses CAM_BZ9_OTE_INTRO_CAM_8PL,
--    which isn't in Quiz World's stage (Mix_Round_Cameras): the shot before it (the audience) stayed
--    on screen. With 5-8 players the reveal is the 4-player boom over the goo (fourPlayerCameras,
--    CAM_OTE_INTRO), which is.
--    Each fall is filmed by the falling character's own camera (CAMERA_OVERTHEEDGE_ELIMINATION_<CHAR>,
--    placed for the 4-player seats). With 5-8 players each fall gets one of three shots that suit
--    the 8-player stage, never the shot on screen just before (two falls in a row on the same shot
--    look like a jump back):
--      the two wide shots of the 8-player stage (CAMERA_OVERTHEEDGE_THROW1_8P / _THROW2_8P),
--      Eliminator's 8-player contestants shot (CAMERA_OVERTHEEDGE_QUESTION1_8P).
--    (0.4 also used Eliminator's riser shot, CameraAngles.OverTheEdgeAnimateReactionCamera: too close.)
local function oteShot(name, fov)
    return function()
        local studio, anim = Studio, ModelAnimation
        if type(studio) ~= 'table' or type(studio.SetCamera) ~= 'function' or type(anim) ~= 'table'
           or type(anim.StartAnimation) ~= 'function' then return false end
        studio.SetCamera(name)
        anim.StartAnimation(name, 'ANIMATION_' .. name)
        anim.StartAnimation(name .. '_CAMERA', fov)
        return true
    end
end
M.fallShots = {
    {camera = 'CAMERA_OVERTHEEDGE_THROW1_8P',
     show = oteShot('CAMERA_OVERTHEEDGE_THROW1_8P', 'ANIMATION_CAMERA_OVERTHEEDGE_THROW1_FOV_8P')},
    {camera = 'CAMERA_OVERTHEEDGE_THROW2_8P',
     show = oteShot('CAMERA_OVERTHEEDGE_THROW2_8P', 'ANIMATION_CAMERA_OVERTHEEDGE_THROW2_FOV_8P')},
    {camera = 'CAMERA_OVERTHEEDGE_QUESTION1_8P', show = function()
        local cams = eightPlayerCameras
        if type(cams) ~= 'table' or type(cams.OverTheEdgeAnimateQuestionCamera) ~= 'function' then return false end
        cams.OverTheEdgeAnimateQuestionCamera()
        return true
    end},
}
-- The fall shot for a contestant: random, but not the camera on screen now (M.lastCamera, kept by
-- the Studio.SetCamera hook) nor the last fall shot.
function M.fallCamera(contestant)
    local choices = {}
    for _, shot in ipairs(M.fallShots) do
        if shot.camera ~= M.lastCamera and shot.camera ~= M.lastFallShot then table.insert(choices, shot) end
    end
    local random = type(math) == 'table' and math.random
    while table.getn(choices) > 0 do
        local i = random and random(1, table.getn(choices)) or 1
        local shot = table.remove(choices, i)
        if shot.show(contestant) then
            M.lastFallShot = shot.camera
            M.lastCamera = shot.camera
            return true
        end
    end
    return false
end
local function installEliminator()
    local host = Host
    if type(host) == 'table' and not host.buzzEightPlayerHooked and type(host.SetToRoundPosition) == 'function' then
        local setToRoundPosition = host.SetToRoundPosition
        host.SetToRoundPosition = function(round, ...)
            if (round == 'Eliminator' or round == 'Eliminator_Single') and eight() then round = 'Default' end
            return setToRoundPosition(round, ...)
        end
        host.buzzEightPlayerHooked = true
    end
    local cams = eightPlayerCameras
    if type(cams) == 'table' and not cams.buzzEightPlayerIntroHooked
       and type(cams.OverTheEdgeAnimateIntroCamera) == 'function' then
        local intro = cams.OverTheEdgeAnimateIntroCamera
        cams.OverTheEdgeAnimateIntroCamera = function(...)
            local four = fourPlayerCameras
            if type(four) == 'table' and type(four.OverTheEdgeAnimateIntroCamera) == 'function' then
                return four.OverTheEdgeAnimateIntroCamera(...)
            end
            return intro(...)
        end
        cams.buzzEightPlayerIntroHooked = true
    end
    local angles = CameraAngles
    if type(angles) == 'table' and not angles.buzzEightPlayerHooked
       and type(angles.SetOverTheEdgeCustomThrowCamera) == 'function' and type(angles.OverTheEdgeCustomThrowCamera) == 'function' then
        local set, play = angles.SetOverTheEdgeCustomThrowCamera, angles.OverTheEdgeCustomThrowCamera
        angles.SetOverTheEdgeCustomThrowCamera = function(contestant, ...)
            M.fallShown = eight() and M.fallCamera(contestant)
            if M.fallShown then return end
            return set(contestant, ...)
        end
        angles.OverTheEdgeCustomThrowCamera = function(...)
            if eight() and M.fallShown then return end -- the shot chosen above keeps running
            return play(...)
        end
        angles.buzzEightPlayerHooked = true
    end
end

-- 3. Pass the Bomb camera: the game's 8-player seat shot.
local function seatShot(seat, startAnimation)
    seat = tonumber(seat)
    if not seat or type(Model) ~= 'table' or type(Model.SetPositionUsingTrackingNode) ~= 'function' then return false end
    if type(ModelAnimation) == 'table' and type(ModelAnimation.StartAnimationInterpolated) == 'function' then
        ModelAnimation.StartAnimationInterpolated('CAMERA_CONTESTANTS_COMMENTARY', 'ANIMATION_CAMERA_CONTESTANTS_COMMENTARY', 0)
    elseif startAnimation then
        startAnimation('CAMERA_CONTESTANTS_COMMENTARY', 'ANIMATION_CAMERA_CONTESTANTS_COMMENTARY')
    end
    Model.SetPositionUsingTrackingNode('CAMERA_CONTESTANTS_COMMENTARY', 'MODEL_SET_STAGERISER_' .. seat,
                                       'DUMMYNODE_CONTESTANT_POSITION')
    M.lastCamera = 'CAMERA_CONTESTANTS_COMMENTARY'
    M.setCamera('CAMERA_CONTESTANTS_COMMENTARY')
    return true
end
M.seatShot = seatShot
local function bombSeat()
    if type(PassTheBomb) == 'table' and type(PassTheBomb.currentBombSeatIndex) == 'number' then
        return PassTheBomb.currentBombSeatIndex
    end
    return M.lastBombSeat
end
-- Pass the Bomb answer moods. After each answer the round calls UI_AvatarInterface.ShowTicksOrCrosses
-- (true, false), whose ShowTickOrCross plays ActivateContestantAnsweredCorrectlyBehaviour /
-- ActivateContestantAnsweredIncorrectlyBehaviour on the player who answered: the bomb holder. In a
-- 4-player game the holder doesn't play it; with 5-8 players the body left its bomb animation for
-- the mood while the bomb (MODEL_BOMB, <CHARACTER>_PTB_BOMB_*_ANIMATION) went on with its own, so when
-- the body came back to the bomb animation the two were out of step: gaps, clipping, wrong timing
-- (found in play test, 2026-12-16). With 5-8 players, while the bomb is on stage
-- (PassTheBomb.bombModelAdded), the holder's answer mood is left out. Everything else (tick or
-- cross, audience, sounds, points) is unchanged.
local function bombHolder()
    local ptb = PassTheBomb
    if type(ptb) ~= 'table' or ptb.bombModelAdded ~= true or type(ptb.currentBombSeatIndex) ~= 'number'
       or type(GetContestantsIndexFromSeatIndex) ~= 'function' then return nil end
    return GetContestantsIndexFromSeatIndex(ptb.currentBombSeatIndex)
end
M.bombHolder = bombHolder
local function withoutHolderMood(real)
    return function(c, ...)
        if eight() then
            local holder = bombHolder()
            if holder ~= nil and holder == c then return end
        end
        return real(c, ...)
    end
end
local function installBombMoods()
    local right, wrong = ActivateContestantAnsweredCorrectlyBehaviour, ActivateContestantAnsweredIncorrectlyBehaviour
    if type(right) == 'function' and right ~= M.rightMood then
        M.rightMood = withoutHolderMood(right)
        ActivateContestantAnsweredCorrectlyBehaviour = M.rightMood
    end
    if type(wrong) == 'function' and wrong ~= M.wrongMood then
        M.wrongMood = withoutHolderMood(wrong)
        ActivateContestantAnsweredIncorrectlyBehaviour = M.wrongMood
    end
end
M.installBombMoods = installBombMoods

local function installCameras()
    if type(Studio) == 'table' and type(Studio.SetCamera) == 'function' and Studio.SetCamera ~= M.studioSetCamera then
        M.setCamera = Studio.SetCamera
        M.studioSetCamera = function(camera, ...)
            if M.stealLock and eight() and not (type(camera) == 'string' and string.find(camera, M.stealShotPattern)) then
                return
            end
            M.lastCamera = camera
            if camera == 'CAMERA_PASSTHEBOMB' and eight() and bombSeat() and seatShot(bombSeat(), M.startAnimation) then
                return
            end
            -- Pie Fight's throw shots follow the pie from the host's 4-player throwing spot; with 5-8
            -- players the shot is the victim instead (the seat the host was just sent to).
            if type(camera) == 'string' and string.find(camera, '^CAMERA_PIE_THROW_%d$') and eight()
               and M.pieSeat and seatShot(M.pieSeat, M.startAnimation) then
                return
            end
            return M.setCamera(camera, ...)
        end
        Studio.SetCamera = M.studioSetCamera
    end
    if type(ModelAnimation) == 'table' and type(ModelAnimation.StartAnimation) == 'function'
       and ModelAnimation.StartAnimation ~= M.modelStartAnimation and M.setCamera then
        M.startAnimation = ModelAnimation.StartAnimation
        M.modelStartAnimation = function(model, animation, ...)
            if model == 'CAMERA_PASSTHEBOMB' and eight() and type(animation) == 'string' then
                -- ..._P01 (the seat) or ..._P01_P05 (from, to): show the last seat.
                local seat
                for digits in (string.gmatch or string.gfind)(animation, '_P(%d%d)') do
                    seat = tonumber(digits)
                end
                if seat then
                    M.lastBombSeat = seat
                    if seatShot(seat, M.startAnimation) then return end
                elseif string.find(animation, 'PASSTHEBOMB', 1, true) then
                    return -- the camera shake belongs to the 4-player camera rig
                end
            end
            return M.startAnimation(model, animation, ...)
        end
        ModelAnimation.StartAnimation = M.modelStartAnimation
    end
    -- 4. Pie Fight throw spots for seats 5-8.
    if type(Model) == 'table' and type(Model.SetPosition) == 'function' and Model.SetPosition ~= M.modelSetPosition then
        local setPosition = Model.SetPosition
        M.modelSetPosition = function(model, target, ...)
            if type(target) == 'string' and eight() then
                local _, _, digit = string.find(target, '^DUMMY_PIE_FIGHT_0(%d)$')
                local seat = tonumber(digit)
                if seat and model == 'MODEL_HOST' then M.pieSeat = seat end
                if seat and seat > 4 then target = 'DUMMY_PIE_FIGHT_0' .. (seat - 4) end
            end
            return setPosition(model, target, ...)
        end
        Model.SetPosition = M.modelSetPosition
    end
end

-- 7. Pie Fight points by finishing place, as Over the Edge scores (since 0.16):
--    M.piePoints[number of players][place]. These are the engine's own Over the Edge tables
--    (EBOOT 0x195664-0x195778, chosen by the number of players; the last player standing gets
--    1000, at 0x1952e0). With M.pieAllPlayerCounts (on) this is done in 2-4 player games too;
--    off, only with 5-8 players, as 0.14-0.15.
--    The game's own award (scoring strategy PieFightPointsBased, in the engine) is given in the
--    round's last question; the round then shows it in TidyUpAtEndOfPieFight
--    (UI_AvatarInterface.ShowScoresGainedSequential) and keeps it at CloseIteration. With 5-8
--    players the award is replaced just before it is shown:
--      places: the players still in (most lives first), then the players knocked out, the last one
--      out first. Players knocked out by the same pie (or with the same lives left when the
--      questions run out) share the better place.
--      points: SetContestantIterationScore adds its value to the player's total at once and keeps
--      it as the question's score (EBOOT 0x420f8, see M.stealPoints). So the game's award for the
--      whole round (total now minus total when the round started, AllocatePies) is taken back
--      with one call and the new award given with a second: the total is then the start total
--      plus the new award, and the question's score (what the panels show) is the new award.
--    Knock-outs are noted after each throw (DoPieFightInterface): a player with no lives left
--    (or who left the game) is out at that throw.
M.piePoints = {
    [2] = {1000, 0},
    [3] = {1000, 500, 0},
    [4] = {1000, 500, 250, 0},
    [5] = {1000, 750, 500, 250, 0},
    [6] = {1000, 800, 600, 400, 200, 0},
    [7] = {1000, 830, 660, 490, 330, 160, 0},
    [8] = {1000, 840, 720, 580, 440, 300, 160, 0},
}
M.pieAllPlayerCounts = true
local function lives(c)
    if type(GetContestantNumberOfLives) ~= 'function' then return 0 end
    return tonumber(GetContestantNumberOfLives(c)) or 0
end
local function players()
    if type(GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers) ~= 'function' then return 0 end
    return tonumber(GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers()) or 0
end
local function hasLeft(c)
    return type(HasContestantLeftGame) == 'function' and HasContestantLeftGame(c) and true or false
end
function M.pieStart()
    local start = {}
    if type(GetContestantTotalPointsForGame) == 'function' then
        for c = 1, players() do start[c] = num(GetContestantTotalPointsForGame(c)) end
    end
    M.pie = {start = start, out = {}, throws = 0}
end
function M.pieTrack()
    local pie = M.pie
    if not pie then return end
    pie.throws = pie.throws + 1
    for c = 1, players() do
        if not pie.out[c] and (lives(c) <= 0 or hasLeft(c)) then pie.out[c] = pie.throws end
    end
end
-- Finishing places: contestant -> place (1 = winner).
function M.piePlaces()
    local pie = M.pie or {out = {}}
    local n, key = players(), {}
    for c = 1, n do
        if pie.out[c] or lives(c) <= 0 or hasLeft(c) then
            key[c] = pie.out[c] or (pie.throws + 1) -- out at the end: after everyone knocked out before
        else
            key[c] = 1000 + lives(c)
        end
    end
    local places = {}
    for c = 1, n do
        local place = 1
        for d = 1, n do
            if key[d] > key[c] then place = place + 1 end
        end
        places[c] = place
    end
    return places
end
function M.pieAward()
    local set, total = SetContestantIterationScore, GetContestantTotalPointsForGame
    if type(set) ~= 'function' or type(total) ~= 'function' then return end
    M.pieTrack()
    local places, start = M.piePlaces(), (M.pie and M.pie.start) or {}
    local n = players()
    local points = M.piePoints[n] or M.piePoints[8]
    for c = 1, n do
        local want = points[places[c]] or 0
        local given
        if start[c] ~= nil then
            given = num(total(c)) - start[c]
        elseif type(GetContestantIterationScore) == 'function' then
            given = num(GetContestantIterationScore(c))
        else
            given = 0
        end
        if given ~= 0 or want ~= 0 then
            set(c, -given)
            set(c, want)
        end
        if want ~= 0 and type(SetContestantAnswered) == 'function' then
            SetContestantAnswered(c)
        elseif want == 0 and type(ClearContestantAnsweredState) == 'function' then
            ClearContestantAnsweredState(c)
        end
    end
    if type(CalculatePositions) == 'function' then CalculatePositions() end
end
local function installPieFight()
    if type(AllocatePies) == 'function' and AllocatePies ~= M.allocatePies then
        local allocate = AllocatePies
        M.allocatePies = function(...)
            M.pieStart() -- called once, at the start of the round (piefightroundstart.clu)
            return allocate(...)
        end
        AllocatePies = M.allocatePies
    end
    if type(DoPieFightInterface) == 'function' and DoPieFightInterface ~= M.pieInterface then
        local interface = DoPieFightInterface
        M.pieInterface = function(...)
            local a, b, c = interface(...)
            M.pieTrack()
            return a, b, c
        end
        DoPieFightInterface = M.pieInterface
    end
    if type(TidyUpAtEndOfPieFight) == 'function' and TidyUpAtEndOfPieFight ~= M.pieTidyUp then
        local tidyUp = TidyUpAtEndOfPieFight
        M.pieTidyUp = function(...)
            local ui = UI_AvatarInterface
            if not (eight() or M.pieAllPlayerCounts) or type(ui) ~= 'table'
               or type(ui.ShowScoresGainedSequential) ~= 'function' then
                M.pie = nil
                return tidyUp(...)
            end
            local show = ui.ShowScoresGainedSequential
            local awarded = false
            local myShow = function(...)
                if not awarded then awarded = true; M.pieAward() end
                return show(...)
            end
            ui.ShowScoresGainedSequential = myShow
            tidyUp(...)
            if ui.ShowScoresGainedSequential == myShow then ui.ShowScoresGainedSequential = show end
            M.pie = nil
        end
        TidyUpAtEndOfPieFight = M.pieTidyUp
    end
end

-- 8. Pass the Bomb with 5-8 players: M.bombs bombs instead of the game's 3. The round's start
--    (passthebombroundstart.clu) sets NumberOfBombsInRound = 3 and BombsPlayed = 0 just before the
--    round's own script (passthebombround.clu) is loaded; that script's wrapper then calls
--    install(), which raises it. The round ends after NumberOfBombsInRound explosions (or when the
--    round's questions run out), and Buzz's "last bomb" line plays before the last one.
M.bombs = 3
local function installBombCount()
    if not eight() or NumberOfBombsInRound ~= 3 or BombsPlayed ~= 0 then return end
    if type(GetCurrentRoundName) == 'function' then
        local round = GetCurrentRoundName()
        if type(round) == 'string' and string.lower(round) ~= 'passthebomb' then return end
    end
    NumberOfBombsInRound = M.bombs
end

-- 6. Pack entries ask for 2-4 or 5-8 players.
function M.packItem(item)
    local home = type(Menu) == 'table' and Menu.Home
    if type(item) ~= 'table' or type(home) ~= 'table' or type(home.SetGameLaunchParams) ~= 'function'
       or type(home.BuildMenu) ~= 'function' or item._DynamicSubMenu ~= nil then return item end
    local param = item._ActivationParam
    if type(param) ~= 'table' or param[1] ~= 'GAMEPLAN_PACK_4P' or type(param[2]) ~= 'string'
       or not string.find(param[2], '^p%d+PackGame4p$') then return item end
    local eightName = string.gsub(param[2], '4p$', '8p')
    item._ActivationCallback = home.SetGameLaunchParams
    item._ActivationParam = {'GAMEPLAN_PACK_4P', param[2], 'GAMEPLAN_PACK_8P', eightName}
    item._DynamicSubMenu = home.BuildMenu
    return item
end
local function installPackMenu()
    local home = type(Menu) == 'table' and Menu.Home
    if type(home) ~= 'table' or type(home.GetPackList) ~= 'function' or home.GetPackList == M.packList then return end
    local packList = home.GetPackList
    M.packList = function(...)
        local class = Menu_Instance
        local add = type(class) == 'table' and class.AddMenuItem
        if type(add) ~= 'function' then return packList(...) end
        class.AddMenuItem = function(self, item, ...) return add(self, M.packItem(item), ...) end
        local a, b, c = packList(...)
        class.AddMenuItem = add
        return a, b, c
    end
    home.GetPackList = M.packList
end

function M.install()
    installPackMenu()
    installCameras()
    installBombMoods()
    installEliminator()
    installQuestionTabs()
    installPointStealer()
    installPieFight()
    installBombCount()
end
