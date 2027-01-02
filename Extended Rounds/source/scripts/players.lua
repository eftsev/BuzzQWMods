-- Adapted from BuzzQWMods by eftsev. Native menu and independent pie.scoring provider.
local M = {}
local function eight()
    if type(AmDoing8PlayerGame) ~= 'function' then return false end
    local on = AmDoing8PlayerGame()
    return on == true or on == 1
end
M.eight = eight

-- BuzzQWMods 0.17 (eftsev): the screen suite follows the starting
-- roster, while the seat and camera layout follows the selected plan.
local function eightScreens()
    local count = GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers
    return eight() and type(count) == 'function' and (tonumber(count()) or 0) > 4
end
