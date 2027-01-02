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
