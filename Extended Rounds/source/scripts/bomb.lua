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
