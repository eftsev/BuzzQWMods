-- Final Countdown with taller stacks. The 2-4 and 5-8 player scripts share
-- these function names, so one set of hooks covers both.
local BARS = 150
local SLOWER = 1.5
local PAUSE = 2 -- seconds to look at the new heights before the next question
local QUESTIONS = 60 -- the game stops at 30, packs built in Studio at 8

-- Runs once the starting heights are set. The minimum is a quarter of the cap,
-- 37.5 here, but the round only eliminates a player on exactly 0 bars.
Buzz.hook.before('CascadeInitialRisers', function()
    for _, player in ipairs(ContestantCountdown) do
        player.bars = math.min(math.ceil(player.bars), MaxTimeBars)
    end
end)

-- Seconds per bar. The 2-4 player script doubles its table of speeds at the end,
-- the 5-8 player script has the same table and does not.
Buzz.hook.modifyReturn('ControlFinalCountdownSpeedup', function(ctx)
    local seconds = ctx.results[1]
    if type(seconds) ~= 'number' then return end
    if AmDoing8PlayerGame() then seconds = seconds * 2 end
    if Buzz.setting('slower') then seconds = seconds * SLOWER end
    return {seconds}
end)

-- Podium height ------------------------------------------------------------
-- The game draws an empty stack at 0.2 of the podium animation and a full one
-- at 0.5, whatever the cap. Keep the original height per bar instead, so 100
-- bars stand where they always did and 150 ask for 0.65.
Buzz.hook.modifyReturn('PlayerRiser.ValidateRiserHeight', function(ctx)
    local height = ctx.results[1]
    if MaxTimeBars == BARS and type(height) == 'number' then
        return {0.2 + (height - 0.2) * BARS / 100}
    end
end)

-- The animation itself stops climbing at 0.5. Above that the podium is stood
-- on two copies of itself. A player's spot on a podium faces the other way
-- from the podium's own origin, so the second copy brings it back in place.
--   BASE   in the podium's place, never drawn
--   TURN   on BASE, never drawn, rises by the extra height
-- The podium takes the lining of its hole in the floor up with it, so that part
-- is hidden and a third copy shows it instead:
--   FLOOR  in the podium's place, all the way down, only the lining is drawn
-- The slab under the player shares its material with the rim of that hole, two
-- rods that would hang halfway up the column. More copies stand on the podium
-- and draw the slab with the rods inside it:
--   BACK   on the podium, never drawn, turned the other way like TURN
--   DECK   on BACK and so in line with the podium, only the slab and its top are
--          drawn. The top glows with the answer, so its colour has to follow
local RISER = 'MODEL_SET_STAGERISER_'
local SPOT = 'DUMMYNODE_CONTESTANT_POSITION'
local UP = 'ANIMATION_SET_STAGE_RISER_UP'
-- The game finds parts of a model by the checksum of their name. Most names are
-- not in its scripts, so these are texts with the same checksum.
local GLASS = 'LFC_AIKSIKXF' -- 0e5ed94b, lining of the hole in the floor
local SLAB = 'LFC_AFXPOBBJ'  -- a9d571e4, slab under the player and rim of the hole
local COLUMN = {             -- everything else
    'BZ9_SET_STAGE_RISERS_SH.RISER_DOTMATRIX_DEFAULT', 'BZ9_SET_STAGE_RISERS_SH.RISER_DOTMATRIX_UP',
    'BZ9_SET_STAGE_RISERS_SH.RISER_DOTMATRIX_DOWN', 'BZ9_SET_STAGE_RISERS_SH.RISER_DOTMATRIX_NOCHANGE',
    'BZ9_SET_STAGE_RISERS_SH.RISER_DOTMATRIX_OTE',
    'LFC_AJLLRWWJ', 'LFC_AAACLOWF', 'LFC_AFYTHNXD', 'LFC_AEWCQQNB', 'LFC_AULSNWYA',
    'LFC_ABCCNFEA', 'LFC_ACDQPFVL', 'LFC_AEAZJDJO', 'LFC_ADUTBZDN', 'LFC_AWAPHJRK', 'LFC_AEWCRUHB',
    'LFC_AMAOARQH', 'LFC_AKXLPVKI', 'LFC_ATZYRULM', 'LFC_AMAAHAKF', 'LFC_ALSCRKNE', 'LFC_ACMZZJHS',
    'LFC_ANDDTRSD', 'LFC_AABPURCU', 'LFC_ALKVGJTE', 'LFC_AIHQWQRS',
}
local TOP = 0.5      -- where the animation stops climbing
local LEVEL = 0.20315 -- where a deck is level with the podium's origin
local INSIDE = 0.013 -- half the thickness of the slab
local COVER = 0.0004 -- puts the top of DECK just over the podium's own; more opens a line below
local lifted = {}    -- seat -> animation position asked for, above TOP

local colours = {}   -- seat -> last change of the glow and of the neon

local function pose(model, position)
    ModelAnimation.StartAnimationInterpolated(model, UP, position)
end

local function stand(seat)
    if AmDoing8PlayerGame() then return 'DU.BZ9_FCRISER_8PLAYER_0'..seat end
    return 'DU.BZ9_FCRISER_4PLAYER_0'..seat
end

-- The copies live as long as the studio, whose table is made anew with it.
local function prepareCopies()
    lifted, colours = {}, {}
    if Mix_Studio.LongerCountdownCopies then return end
    Mix_Studio.LongerCountdownCopies = true
    for seat = 1, 8 do
        for _, copy in ipairs({'LFC_BASE_', 'LFC_TURN_', 'LFC_FLOOR_', 'LFC_BACK_', 'LFC_DECK_'}) do
            Model.DeepCloneEdgeModel(RISER..'1', RISER..copy..seat)
        end
        for _, copy in ipairs({'LFC_FLOOR_', 'LFC_DECK_'}) do
            PlayerRiser.HideSpecificRiserPodium(copy..seat)
            for _, part in ipairs(COLUMN) do
                EdgeModel.DisableSegmentsByMaterial(RISER..copy..seat, part)
            end
        end
        EdgeModel.DisableSegmentsByMaterial(RISER..'LFC_FLOOR_'..seat, SLAB)
        EdgeModel.DisableSegmentsByMaterial(RISER..'LFC_DECK_'..seat, GLASS)
    end
end

local function lift(seat, position)
    local base, turn, floor = RISER..'LFC_BASE_'..seat, RISER..'LFC_TURN_'..seat, RISER..'LFC_FLOOR_'..seat
    local back, deck = RISER..'LFC_BACK_'..seat, RISER..'LFC_DECK_'..seat
    pose(turn, LEVEL + position - TOP)
    if not lifted[seat] then
        pose(base, LEVEL)
        pose(floor, 0)
        pose(back, LEVEL - INSIDE)
        pose(deck, LEVEL + INSIDE + COVER)
        Model.SetPositionUsingTrackingNode(floor, stand(seat), stand(seat))
        Model.SetPositionUsingTrackingNode(base, stand(seat), stand(seat))
        Model.SetPositionUsingTrackingNode(turn, base, SPOT)
        Model.SetPositionUsingTrackingNode(RISER..seat, turn, SPOT)
        Model.SetPositionUsingTrackingNode(back, RISER..seat, SPOT)
        Model.SetPositionUsingTrackingNode(deck, back, SPOT)
        Mix_Studio.AddStudioModelToReflectiveGroup(floor)
        Mix_Studio.AddStudioModelToReflectiveGroup(deck)
        EdgeModel.DisableSegmentsByMaterial(RISER..seat, GLASS)
        EdgeModel.DisableSegmentsByMaterial(RISER..seat, SLAB)
        PlayerRiser.SetSpecificRiserToNeutralFromSpecificColour('LFC_DECK_'..seat, 'GREEN')
        for _, c in pairs(colours[seat] or {}) do
            ModelAnimation[c.call](deck, c.animation, c.value)
        end
    end
    lifted[seat] = position
end

local function lower(seat)
    lifted[seat] = nil
    if not Mix_Studio.LongerCountdownCopies then return end -- left mid-round
    Model.SetPositionUsingTrackingNode(RISER..seat, stand(seat), stand(seat))
    EdgeModel.EnableSegmentsByMaterial(RISER..seat, GLASS)
    EdgeModel.EnableSegmentsByMaterial(RISER..seat, SLAB)
    Mix_Studio.RemoveStudioModelToReflectiveGroup(RISER..'LFC_FLOOR_'..seat)
    Mix_Studio.RemoveStudioModelToReflectiveGroup(RISER..'LFC_DECK_'..seat)
end

-- Every height change goes through this call.
Buzz.hook.before('ModelAnimation.StartAnimationInterpolated', function(ctx)
    local model, animation, position = ctx.args[1], ctx.args[2], ctx.args[3]
    if type(model) ~= 'string' or type(position) ~= 'number' then return end
    local _, _, seat = string.find(model, '^MODEL_SET_STAGERISER_(%d)$')
    if not seat then return end
    if MaxTimeBars == BARS and animation == UP and position > TOP then
        lift(seat, position)
    elseif lifted[seat] then
        lower(seat)
    end
end)

-- Green for a correct answer, red for a wrong one, black otherwise.
local function follow(call, args)
    local model, animation, value = args[1], args[2], args[3]
    if type(model) ~= 'string' or type(animation) ~= 'string' then return end
    local _, _, seat = string.find(model, '^MODEL_SET_STAGERISER_(%d)$')
    if not seat then return end
    local kind
    if string.find(animation, '^SHADER_ANIM_POINTSTEALER_') then kind = 'GLOW' end
    if string.find(animation, '^SHADER_ANIM_RISER_RN_') then kind = 'NEON' end
    if not kind then return end
    colours[seat] = colours[seat] or {}
    colours[seat][kind] = {call = call, animation = animation, value = value}
    if lifted[seat] then ModelAnimation[call](RISER..'LFC_DECK_'..seat, animation, value) end
end
Buzz.hook.after('ModelAnimation.StartShaderAnimation', function(ctx)
    follow('StartShaderAnimation', ctx.args)
end)
Buzz.hook.after('ModelAnimation.StartShaderAnimationInterpolated', function(ctx)
    follow('StartShaderAnimationInterpolated', ctx.args)
end)

-- The winner's drop is the game's own and only knows the animation: bring the
-- podium down to TOP first. It also passes a 0-100 height with the cap as its
-- scale. The caller is a script that may wait, a hook may not, so wrap it.
local gameDescend
local function descend(seat, height, speed, scale)
    if scale ~= BARS then return gameDescend(seat, height, speed, scale) end
    local from = lifted[tostring(seat)]
    if from then
        local start, seconds = GetTimeNow(), (from - TOP) * 5
        local passed = 0
        while passed < seconds do
            pose(RISER..seat, from - (from - TOP) * passed / seconds)
            coroutine.yield()
            passed = GetTimeDifferenceSecondsNow(start)
        end
        pose(RISER..seat, TOP)
    end
    return gameDescend(seat, math.min(height, TOP * 100), speed, 100)
end

-- After the podiums have moved the round goes on as soon as nobody speaks, often
-- at once. Only the 2-4 player script asks for a longer wait after an elimination.
-- Online both sides keep the game's own pace.
local gameAdjust
local function countOut()
    local out = 0
    for _, player in ipairs(ContestantCountdown) do
        if player.bars == -3 then out = out + 1 end
    end
    return out
end
local function adjust()
    local out = countOut()
    gameAdjust()
    if AmDoingSofaVsSofaGame() then return end
    if countOut() > out then ejectedContesantThisIteration = true end
    if not GoToTieBreak and GetNumberOfContestantsWithAtLeastOneLife() > 1 then WaitSeconds(PAUSE) end
end

-- The round script sets the cap to 100 when it loads. Every starting height,
-- reward limit and podium position is worked out from this value. The opening
-- rise happens inside this call too, so everything has to be ready before it.
Buzz.hook.before('PrepareFinalCountdownBars', function()
    MaxTimeBars = BARS
    -- Online the other side counts its own questions, so leave the number alone.
    if not AmDoingSofaVsSofaGame() then SetNumberOfRoundIterations(QUESTIONS) end
    prepareCopies()
    if DescendARiser ~= descend then
        gameDescend = DescendARiser
        DescendARiser = descend
    end
    if MakeFinalCountdownAdjustments ~= adjust then
        gameAdjust = MakeFinalCountdownAdjustments
        MakeFinalCountdownAdjustments = adjust
    end
    Buzz.log('cap/'..BARS)
end)
