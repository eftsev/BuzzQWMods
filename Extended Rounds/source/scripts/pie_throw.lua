-- With 5-8 players cameras.lua shows the victim instead of the game's throw
-- cameras. Show the game's second throw, as with 2-4 players:
-- Buzz throws, then the camera follows the pie into the victim's face.
--
-- That shot is made for the places of the 2-4 player studio, so Buzz, the pie
-- and the camera are placed relative to the real victim's stand. The flight is
-- at the height where this pie lands on this character: the first one on the
-- chest, the last one on the face.
local VICTIM = 'CAMERA_CONTESTANTS_COMMENTARY'
local THROW = 'CAMERA_PIE_THROW_2'
-- Part of the riser's way up while Buzz throws. A player who was hit before
-- stands lower.
local FIRST_HIT, LAST_HIT = 0.142, 0.131
-- The flight: how far up, so that the spot at height z where the pie lands is
-- in the middle of the picture, right above the pie. Measured with the landed
-- pie in view; the game has one shot for the chest and another for the face.
local function chest(z) return 0.1388 + (z - 246.5) * 0.00062 end
local function face(z) return 0.1400 + (z - 261) / 2390 end
-- Trixie and Rockelle: the chest flight would show their hips and thighs. (The
-- game pins Rockelle's pie to the lowest bone of her back.) 0.001 is about 2% of
-- the picture's height.
local CHEST_LIFT = {MODEL_ACTIONGIRL = 0.0075, MODEL_CAVEGIRL = 0.012}
local TURNS = 1.27       -- seconds until the camera turns to the pie
local FOLLOW = 0.12      -- how quickly the flight follows a victim who moves
local NEIGHBOURS = 1.05  -- seconds until they are back, before the camera turns
local RISER, SPOT = 'MODEL_SET_STAGERISER_', 'DUMMYNODE_CONTESTANT_POSITION'
local BASE, TURN, MARK = RISER..'PTC_BASE', RISER..'PTC_TURN', RISER..'PTC_MARK'
local victim, victimSeat, last, lift, moved, hidden, back

local function eight()
    if type(AmDoing8PlayerGame) ~= 'function' then return false end
    local on = AmDoing8PlayerGame()
    return on == true or on == 1
end
local function setHeight(height)
    for _, copy in ipairs({BASE, TURN}) do
        ModelAnimation.StartAnimationInterpolated(copy, 'ANIMATION_SET_STAGE_RISER_UP', height)
    end
end
local function showNeighbours()
    for _, model in ipairs(hidden or {}) do Model.Show(model) end
    hidden, back = nil, nil
end

-- cameras.lua puts its camera at the victim's stand first. (Do not
-- hook UpdatePied for this: a later round loads that script again, and the hook
-- is gone.)
Buzz.hook.before('Model.SetPositionUsingTrackingNode', function(ctx)
    if ctx.args[1] ~= VICTIM then return end
    local _, _, digits = string.find(tostring(ctx.args[2]), '^'..RISER..'(%d+)$')
    victimSeat = tonumber(digits)
end)

-- The round starts the camera's animation right after choosing the camera.
Buzz.hook.before('ModelAnimation.StartAnimation', function(ctx)
    if ctx.args[1] ~= THROW or not victimSeat or not eight() or Mix_Studio.CurrentCamera ~= VICTIM then return end
    local seat = victimSeat
    victim = GetContestantsIndexFromSeatIndex(seat)
    -- This hit is already taken off.
    last = GetContestantNumberOfLives(victim) <= 0
    lift = CHEST_LIFT[string.upper(tostring(GetContestantModelName(victim)))] or 0
    -- Two invisible copies of a riser give the height and the direction, and one
    -- marks the spot on the victim. They go away with the studio, and so does this.
    if not Mix_Studio.PieThrowStand then
        Mix_Studio.PieThrowStand = true
        for _, copy in ipairs({BASE, TURN, MARK}) do Model.DeepCloneEdgeModel(RISER..'1', copy) end
    end
    setHeight(last and LAST_HIT or FIRST_HIT)
    Model.SetPositionUsingTrackingNode(MARK, GetContestantModelName(victim), GetPieFightBoneName(victim, last and 2 or 1))
    local stand = 'DU.BZ9_FCRISER_8PLAYER_0'..seat
    Model.SetPositionUsingTrackingNode(BASE, stand, stand)
    Model.SetPositionUsingTrackingNode(TURN, BASE, SPOT)
    for _, model in ipairs({'MODEL_HOST', 'MODEL_ORIGINAL_PIE', THROW}) do
        Model.SetPositionUsingTrackingNode(model, TURN, SPOT)
    end
    moved = true
    -- Their own name sign would be in the way of a low flight.
    PlayerRiser.HideSpecificRiserPodium(seat)
    -- The players next to the victim would stand in front of the camera.
    showNeighbours()
    hidden, back = {}, NEIGHBOURS
    for c = 1, GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers() do
        if math.abs(GetContestantSeatIndex(c) - seat) == 1 then
            local model = GetContestantModelName(c)
            Model.Hide(model)
            hidden[#hidden + 1] = model
        end
    end
    Viewport3d.SetCamera(Mix_Studio.ViewportName, THROW)
    Mix_Studio.CurrentCamera = THROW
end)
-- When the pie has landed. Not with a hook on the round's own reset: that is
-- gone in later rounds too.
local function settle()
    showNeighbours()
    if not moved then return end
    moved = false
    PlayerRiser.ShowSpecificRiserPodium(GetContestantSeatIndex(victim))
    for _, model in ipairs({'MODEL_HOST', THROW}) do Model.StopTrackingPosition(model) end
end

-- Then it waits once, until the pie lands. A hook may not wait, so wrap it.
local gameWait
local function wait(seconds, ...)
    local at = back
    back = nil
    if not at then return gameWait(seconds, ...) end
    if type(seconds) ~= 'number' or seconds <= at then gameWait(seconds, ...); return settle() end
    local start, height = GetTimeNow(), nil
    gameWait(at)
    showNeighbours()
    local now = GetTimeDifferenceSecondsNow(start)
    if now < TURNS then gameWait(TURNS - now) end
    repeat
        local _, _, z = Model.GetPosition(MARK)
        if type(z) == 'number' then
            local spot = last and face(z) or chest(z) + lift
            height = height and height + (spot - height) * FOLLOW or spot
            setHeight(height)
        end
        gameWait(0.01)
        now = GetTimeDifferenceSecondsNow(start)
    until now >= seconds - 0.03
    if now < seconds then gameWait(seconds - now, ...) end
    settle()
end
Buzz.hook.before('RunIteration', function()
    settle()
    -- The round takes turns between its two throws: always the second.
    if eight() and Global_SplatCamIndex then Global_SplatCamIndex = 2 end
    if WaitSeconds ~= wait then
        gameWait = WaitSeconds
        WaitSeconds = wait
    end
end)
