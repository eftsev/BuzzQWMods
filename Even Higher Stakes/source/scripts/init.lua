-- High Stakes with bigger bets. 2-4 and 5-8 players share one round script.
-- The engine has its own fixed list of bets and pays from it, so the mod shows
-- the new amounts and corrects the score once the engine has paid.
local BETS = {[500] = 800, [250] = 600, [100] = 400, [50] = 200}
local ORDER = {500, 250, 100, 50} -- the engine's list, top answer first

local question -- the High Stakes question being played

-- RunIteration belongs to the round script. If it changed, that round is over.
local function playing()
    return question and question.round == RunIteration
end

Buzz.include("scripts/allin.lua")

-- Builds the four answers of the betting phase, before anyone can bet. On the
-- Spot has a function of the same name, but other amounts.
Buzz.hook.modifyReturn('CreatePossibleScoresTable', function(ctx)
    question = nil
    hideOffer()
    undress(true)
    offer = nil
    local shown = ctx.results[1]
    if type(shown) ~= 'table' then return end
    for i, bet in ipairs(ORDER) do
        if tonumber(shown[i]) ~= bet then return end
    end
    -- Online the other console may not have the mod: keep the game's own bets.
    if AmDoingSofaVsSofaGame() then return end

    local totals = {}
    for c = 1, GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers() do
        totals[c] = GetContestantTotalPointsForGame(c)
    end
    question = {round = RunIteration, totals = totals}
    local bets = {}
    for i, bet in ipairs(ORDER) do bets[i] = tostring(BETS[bet]) end
    return {bets}
end)

-- The amount on the tab beside each player.
local function tab(ctx)
    local bet = BETS[ctx.args[2]]
    if bet and playing() then return {ctx.args[1], bet, ctx.args[3]} end
end
Buzz.hook.modifyArgs('UI_AvatarInterface.DoBettingFlipOn', tab)
Buzz.hook.modifyArgs('UI_AvatarInterface.DoBettingFlipOver', tab)

-- The game waits a moment after the last answer, then calls this. The engine has
-- paid by then, and neither Buzz's comments nor the scores have been worked out.
-- Setting a score adds it to the total, so take back what the engine gave first.
-- That is less than the bet when a player had fewer points to lose.
Buzz.hook.before('AnalyseCommentaryIteration', function()
    if not playing() then return end
    local totals = question.totals
    question = nil
    for c, before in ipairs(totals) do
        local paid = GetContestantIterationScore(c)
        local bet = BETS[math.abs(paid)]
        if bet and allIn(c) then bet = offer.stake end
        if bet then
            local given = GetContestantTotalPointsForGame(c) - before
            if given ~= 0 then SetContestantIterationScore(c, -given) end
            SetContestantIterationScore(c, paid < 0 and -bet or bet)
        end
    end
    CalculateGamePositions()
    Buzz.log('paid')
end)
