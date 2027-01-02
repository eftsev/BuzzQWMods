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
