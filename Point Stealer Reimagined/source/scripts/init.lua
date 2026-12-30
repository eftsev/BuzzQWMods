-- Point Stealer where everybody answers in secret. The fastest right answer
-- steals 600 points from somebody who was wrong; the other right answers are
-- safe. No theft when everybody is right or when the fastest are tied: then the
-- fastest share a bonus.
local STEAL = 600
local BONUS = {300, 150, 100, 80, 60, 50, 50, 1000} -- points each, by number of fastest players
local CHOICE, HURRY, LIMIT = 1, 15, 30 -- 5-8 players: seconds per light, hurry line, last light is taken

local on = false -- this is a Point Stealer round and the mod is running it
local q          -- the current question, see judge()

local function count() return GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers() end
local function eight()
    local yes = AmDoing8PlayerGame()
    return yes == true or yes == 1
end
local function totals()
    local list = {}
    for c = 1, count() do list[c] = GetContestantTotalPointsForGame(c) end
    return list
end
-- Setting a score adds it to the total, so what the engine gave goes back this way.
local function restore(before)
    for c, points in ipairs(before) do
        local given = GetContestantTotalPointsForGame(c) - points
        if given ~= 0 then SetContestantIterationScore(c, -given) end
        SetContestantIterationScore(c, 0)
    end
end
local function victim(c)
    return c ~= q.thief and not q.right[c] and not HasContestantLeftGame(c)
end

-- The engine can mark the player who was robbed last as right on a wrong answer,
-- so look at the answer itself and correct the engine.
local function wasRight(c)
    if not ContestantGaveAnswer(c) then return false end
    local pick = GetContestantSelectedAnswerIndex(c)
    local right = type(pick) == 'number' and pick >= 1 and pick <= GetNumberOfAnswers() and IsAnswerCorrect(pick)
    right = right == true or right == 1
    local engine = ContestantAnswerWasCorrect(c)
    engine = engine == true or engine == 1
    if right ~= engine then Buzz.log('engine-wrong/' .. c .. '/' .. tostring(pick) .. '/' .. tostring(engine)) end
    if engine and not right then SetContestantAnswerAsIncorrect(c) end
    return right
end

-- Everybody has answered or the time is up: who was right, and who was first?
local function judge(before)
    q = {right = {}, first = {}, before = before}
    local best, rights, players = nil, 0, 0
    for c = 1, count() do
        if not HasContestantLeftGame(c) then
            players = players + 1
            if wasRight(c) then
                rights = rights + 1
                q.right[c] = true
                local ms = math.floor((tonumber(GetContestantLastAnswerInputTime(c)) or 9999) * 1000 + 0.5)
                Buzz.log('right/' .. c .. '/' .. ms)
                if not best or ms < best then best, q.first = ms, {} end
                if ms == best then table.insert(q.first, c) end
            end
        end
    end
    if rights == 0 then return end
    q.thief = q.first[1]
    SetActiveContestantIndex(q.thief)
    if #q.first > 1 or rights == players then
        q.bonus = BONUS[#q.first] or 50
        q.noSteal = true
        Buzz.log('bonus/' .. #q.first .. '/' .. q.bonus)
        return
    end
    -- With 5-8 players nobody can pick a player without points.
    if eight() then
        q.noSteal = true
        for c = 1, count() do
            if victim(c) and GetContestantTotalPointsForGame(c) > 0 then q.noSteal = false end
        end
    end
    Buzz.log((q.noSteal and 'nobody-to-rob/' or 'thief/') .. q.thief)
end

-- Full tick for the fastest, outline tick for the other right answers. Only the
-- icons are told that those were slow: the statistics and Buzz's lines still
-- count them as right.
local function showTicks()
    local first, slow = {}, function(c) return q.right[c] end
    for _, c in ipairs(q.first) do first[c] = true end
    local correct, late = ContestantAnswerWasCorrect, ContestantAnswerWasCorrectButTooSlow
    local sad, cheer = ActivateContestantAnsweredIncorrectlyBehaviour, LoadAndPlayAudienceReactionSound
    local red = FloorLights.ManualyFlashIncorrectAnswer
    ContestantAnswerWasCorrect = function(c, ...)
        if q.right[c] then return first[c] == true end
        return correct(c, ...)
    end
    ContestantAnswerWasCorrectButTooSlow = function(c, ...)
        if q.right[c] then return not first[c] end
        return late(c, ...)
    end
    ActivateContestantAnsweredIncorrectlyBehaviour = function(c, ...)
        if slow(c) then return ActivateContestantAnsweredCorrectlyBehaviour(c, ...) end
        return sad(c, ...)
    end
    FloorLights.ManualyFlashIncorrectAnswer = function(c, ...)
        if slow(c) then return FloorLights.ManualyFlashCorrectAnswer(c, ...) end
        return red(c, ...)
    end
    LoadAndPlayAudienceReactionSound = function() end -- one reaction for all, below
    UI_AvatarInterface.ShowTicksOrCrosses(true, true, false, true, true)
    ContestantAnswerWasCorrect, ContestantAnswerWasCorrectButTooSlow = correct, late
    ActivateContestantAnsweredIncorrectlyBehaviour, LoadAndPlayAudienceReactionSound = sad, cheer
    FloorLights.ManualyFlashIncorrectAnswer = red
end

-- 5-8 players: one light at a time, the thief buzzes on the one to rob.
local function pickByLight(seat, speech)
    if CheckIfForcedRoundEnd() then return end
    local list = {}
    for c = 1, count() do
        if victim(c) and GetContestantTotalPointsForGame(c) > 0 then table.insert(list, c) end
    end
    if #list == 0 then return end
    table.sort(list, function(a, b) return GetContestantSeatIndex(a) < GetContestantSeatIndex(b) end)
    for _, c in ipairs(list) do PointStealer.turnOffSpecificRiserFloor(c) end
    BuzzerSounds.SetToBuzzerButtonOnly()
    AllowActiveContestantToBuzz()
    local at, waited, hurry, chosen = 1, 0, nil, nil
    while not chosen do
        local c = list[at]
        PointStealer.turnOnSpecificRiserFloor(c)
        local buzzed = Wait.SecondsOrJudgementEnd(CHOICE) == true
        waited = waited + CHOICE
        if buzzed or waited >= LIMIT or CheckIfForcedRoundEnd() then
            chosen = c
        else
            PointStealer.turnOffSpecificRiserFloor(c)
            if not hurry and waited >= HURRY then
                hurry = OpenFixedSpeech('802350001', q.thief)
                if hurry then StartSpeechWhenLoaded(hurry) end
            end
            at = at % #list + 1
        end
    end
    if hurry then StopSpeech(hurry) end
    SetActiveContestantIndex(chosen)
    BuzzerSounds.SetToNoButtons()
    if speech ~= nil then StopSpeech(speech) end
end

-- Wrapping --------------------------------------------------------------------
-- Most of these functions wait inside, which Buzz.hook does not allow, so they
-- are wrapped directly. `inside` keeps a function that got wrapped twice (other
-- mods wrap some of them too) from doing its work twice.
local mine, inside = {}, {}
local function wrap(owner, key, fn)
    if type(owner) ~= 'table' or type(owner[key]) ~= 'function' then
        return Buzz.log('missing/' .. key)
    end
    local original = owner[key]
    if mine[original] then return end
    local function wrapper(...)
        if not on or inside[key] then return original(...) end
        inside[key] = true
        local a, b, c = fn(original, ...)
        inside[key] = false
        return a, b, c
    end
    mine[wrapper] = true
    owner[key] = wrapper
end

local function install()
    wrap(_G, 'AllowAllContestantsStillAliveToAnswerButOnlyOneIsRight', function(_, seconds)
        q = nil
        -- Boiling Point's judge. The plain one for everybody marks nobody right in this round.
        AllowAllContestantsAnsweringWithFastestCorrectInLastIteration(seconds)
    end)
    -- The original shows each tick or cross at once.
    wrap(Wait, 'ForJudgementEnd_DisplayingTicksAndCrossesAndChangingFloorColours', function()
        local before = totals()
        Wait.FOR_JUDGEMENT_END()
        judge(before)
    end)

    wrap(_G, 'AnyContestantAnswerWasCorrect', function(any)
        if q then return q.thief ~= nil end
        return any()
    end)
    wrap(AnswerBarSupport, 'ShowIncorrectAnswers', function(show, ...)
        if not q then return show(...) end
        restore(q.before)
        SetStandardAudienceReactionByCorrectness()
        UI_AvatarInterface.ShowAllContestantAnswers()
        WaitSeconds(1)
        show(...)
        WaitForAudienceReactionSoundLoad()
        PlayAudienceReactionSound()
        WaitSeconds(0.5)
        showTicks()
        WaitSeconds(1)
    end)
    -- The bonus is shown on the tabs before they fold away, as in Point Builder.
    wrap(UI_AvatarInterface, 'FlipOffUIElements', function(flip, ...)
        if q and q.bonus and not q.paid then
            q.paid = true
            for _, c in ipairs(q.first) do SetContestantIterationScore(c, q.bonus) end
            WaitSeconds(UI_AvatarInterface.DoScoringSequence() + 0.5)
        end
        return flip(...)
    end)

    -- No theft: the round goes through its theft anyway, so leave out each part.
    wrap(AudioScript, 'PlayPreloaded', function(play, sound, ...)
        if q and q.noSteal and sound == 'PF_DrumRoll' then return nil end
        return play(sound, ...)
    end)
    wrap(CameraAngles, 'AnimatePointStealerStealingingCameras', function(cameras, ...)
        if not (q and q.noSteal) then return cameras(...) end
    end)
    wrap(PointStealerCommentary, 'SuggestPreStealCommentary', function(suggest, ...)
        if not (q and q.noSteal) then return suggest(...) end
    end)
    wrap(_G, 'PlayCommentContextSpecifiedFreeContext', function(play, ...)
        if q and q.noSteal then return false end
        return play(...)
    end)

    wrap(PointStealer, 'DoPointStealingInterface', function(steal, ...)
        if not q then return steal(...) end
        if q.noSteal then
            if IsLastRoundIteration() then ResultsScreen.DoEndOfRoundTheme() end
            CalculatePositions()
            UI_AvatarInterface.UpdateRankings()
            return
        end
        SetActiveContestantIndex(q.thief)
        q.before = totals()
        q.stealing = true
        steal(...)
        q.stealing = false
    end)
    -- The floor stays dark under the players who are safe.
    for _, key in ipairs({'turnOnSpecificRiserFloor', 'turnOffSpecificRiserFloor'}) do
        wrap(PointStealer, key, function(light, c, ...)
            if q and q.stealing and q.right[c] and c ~= q.thief then return end
            return light(c, ...)
        end)
    end
    wrap(PointStealer, 'RunPointStealingJudgement', function(choose, seat, speech, ...)
        if not (q and q.stealing) then return choose(seat, speech, ...) end
        if eight() then
            pickByLight(seat, speech)
        else
            q.choosing = true
            choose(seat, speech, ...)
            q.choosing = false
        end
        local c = GetActiveContestantIndex()
        if CheckIfForcedRoundEnd() or not q.before[c] or not victim(c) then return end
        restore(q.before)
        q.take = math.max(0, math.min(STEAL, q.before[c]))
        SetContestantIterationScore(c, -q.take)
        SetContestantIterationScore(q.thief, q.take)
        CalculatePositions()
        Buzz.log('steal/' .. q.thief .. '/' .. c .. '/' .. q.take)
    end)
    -- 2-4 players: the engine lets the thief press any colour. If that player is
    -- safe, take the engine's theft back and let the thief choose again.
    wrap(_G, 'AmWaitingForJudgement', function(waiting, ...)
        local still = waiting(...)
        if still or not (q and q.choosing) or CheckIfForcedRoundEnd() then return still end
        local c = GetActiveContestantIndex()
        if c == q.thief or not q.right[c] then return still end
        restore(q.before)
        SetActiveContestantIndex(q.thief)
        ClearContestantLastButtonPresses()
        AllowActiveContestantToSelectAnotherContestant()
        Buzz.log('safe/' .. c)
        return true
    end)
    -- The tabs would say 300.
    wrap(AvatarInteraction, 'Update_AvatarFaceText', function(write, c, part, text, ...)
        if q and q.stealing and q.take and part == _UI_Panel2D_PointDiff then text = tostring(q.take) end
        return write(c, part, text, ...)
    end)
end

Buzz.hook.before('RunIteration', function()
    q, inside = nil, {}
    -- Online the other console may not have the mod.
    on = type(PointStealer) == 'table' and not AmDoingSofaVsSofaGame()
         and string.find(string.lower(tostring(GetCurrentRoundName())), 'steal') ~= nil
    -- Once a round: another mod that wraps the same functions would pile up with this one.
    if on and GetRoundIterationNumber() == 1 then install() end
    -- This round loads the camera script again, which goes back to the 4-player cameras, and
    -- unlike the other rounds never picks the right set. The 5-8 player mod's camera rules for
    -- the theft (only shots with everybody in view) are in the 8-player set.
    if on and eight() and CameraAngles.currentGameMode ~= eightPlayerCameras then
        CameraAngles.InitCameraAngles()
        Buzz.log('cameras/8')
    end
end)
